"""Plans, orders and entitlement application."""
from __future__ import annotations

import json
import time
from typing import Any

import db
import payments
import services


def _json_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(x) for x in value]
    try:
        parsed = json.loads(value or "[]")
        return [str(x) for x in parsed] if isinstance(parsed, list) else []
    except (TypeError, ValueError):
        return []


def plan_json(row, admin: bool = False) -> dict[str, Any]:
    item = {
        "id": row["id"],
        "name": row["name"],
        "subtitle": row["subtitle"],
        "price_cents": int(row["price_cents"] or 0),
        "price": payments.money(row["price_cents"]),
        "duration_days": int(row["duration_days"] or 0),
        "quota_bytes": int(row["quota_bytes"] or 0),
        "quota_days": int(row["quota_days"] or 0),
        "egress_bytes": int(row["egress_bytes"] or 0),
        "egress_days": int(row["egress_days"] or 0),
        "quota_label": services.human_size(row["quota_bytes"]) if row["quota_bytes"] else "不限",
        "speed_kbps": int(row["speed_kbps"] or 0),
        "speed_label": f"{row['speed_kbps']} KB/s" if row["speed_kbps"] else "不限速",
        "max_tasks": int(row["max_tasks"] or 0),
        "retention_days": int(row["retention_days"] or 0),
        "allowed_providers": _json_list(row["allowed_providers"]),
        "features": _json_list(row["features"]),
        "badge": row["badge"],
        "category": row["category"] if "category" in row.keys() else "",
        "enabled": bool(row["enabled"]),
        "sort": int(row["sort"] or 0),
    }
    if admin:
        item["created_at"] = row["created_at"]
    return item


def list_plans(enabled_only: bool = False) -> list[dict[str, Any]]:
    with db.db() as conn:
        sql = "SELECT * FROM plans"
        if enabled_only:
            sql += " WHERE enabled=1"
        sql += " ORDER BY sort ASC, price_cents ASC, id ASC"
        rows = conn.execute(sql).fetchall()
    return [dict(r) for r in rows]


def get_plan(plan_id: int):
    with db.db() as conn:
        return db.row_to_dict(conn.execute("SELECT * FROM plans WHERE id=?", (plan_id,)).fetchone())


# --------------------------------------------------------------------------
# entitlements
# --------------------------------------------------------------------------
ENTITLEMENT_FIELDS = ("quota_bytes", "quota_days", "speed_kbps", "max_tasks",
                      "retention_days", "allowed_providers")


def plan_active(user: dict) -> bool:
    expires = int(user.get("plan_expires_at") or 0)
    return bool(user.get("plan_id")) and (expires == 0 or expires > int(time.time()))


def plan_status(user: dict) -> dict[str, Any]:
    plan_id = int(user.get("plan_id") or 0)
    expires = int(user.get("plan_expires_at") or 0)
    active = plan_active(user)
    days_left = 0
    if expires:
        days_left = max(0, (expires - int(time.time()) + 86399) // 86400)
    quota = int(user.get("plan_quota_bytes") or 0)
    egress = int(user.get("plan_egress_bytes") or 0)
    return {
        "active": active,
        "plan_id": plan_id,
        "name": user.get("plan_name") or "",
        "started_at": int(user.get("plan_started_at") or 0),
        "expires_at": expires,
        "days_left": days_left,
        "permanent": bool(plan_id and expires == 0),
        "quota_bytes": quota if active else 0,
        "egress_bytes": egress if active else 0,
    }


def apply_plan(user_id: int, plan: dict, order_no: str = "",
               quantity: int = 1) -> dict[str, Any]:
    """Grant ``plan`` additively: base limits stay, plan adds quota + validity.

    - validity extends from the current expiry (renewal stacks)
    - quota grant takes the larger of the active grant and the new plan so a
      renewal never lowers what the user already paid for
    - speed / concurrency / retention / providers are resolved at runtime by
      ``services.effective_limits`` using "the more permissive side wins"
    """
    quantity = max(1, min(99, int(quantity or 1)))
    now = int(time.time())
    with db.db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if not row:
            raise ValueError("用户不存在")
        user = dict(row)
        days = int(plan["duration_days"] or 0) * quantity
        quota_days = int(plan["quota_days"] or 0)
        egress_days = int(plan["egress_days"] or 0)
        active = plan_active(user)
        current_expiry = int(user.get("plan_expires_at") or 0)
        base = current_expiry if (active and current_expiry) else now
        expires = base + days * 86400 if days > 0 else 0
        grant = int(plan["quota_bytes"] or 0)
        previous_grant = int(user.get("plan_quota_bytes") or 0) if active else 0
        if quota_days == -1 and grant > 0:
            # 一次性套餐（用完为止）：购买 N 份 = 额度叠加 N 份
            grant = (previous_grant or 0) + grant * quantity
        elif previous_grant > 0:
            # 周期套餐：额度不叠加，续费只延长时间
            grant = max(previous_grant, grant) if grant > 0 else previous_grant
        # 下载流量额度（egress）：与转存同一套叠加规则
        egress = int(plan["egress_bytes"] or 0)
        prev_egress = int(user.get("plan_egress_bytes") or 0) if active else 0
        if egress_days == -1 and egress > 0:
            # 一次性（用完为止）：买 N 份 = 叠加 N 份
            egress = (prev_egress or 0) + egress * quantity
        elif prev_egress > 0:
            # 周期制：不叠加，续费只延长时间
            egress = max(prev_egress, egress) if egress > 0 else prev_egress
        started = int(user.get("plan_started_at") or now) if active else now
        conn.execute(
            "UPDATE users SET plan_id=?, plan_name=?, plan_started_at=?, plan_expires_at=?,"
            " plan_quota_bytes=?, plan_egress_bytes=?, plan_cycle_start=?, plan_egress_start=?"
            " WHERE id=?",
            (int(plan["id"]), plan["name"], started, expires, grant, egress, now, now, user_id))
        conn.execute(
            "INSERT INTO user_plans(user_id,plan_id,order_no,plan_name,started_at,"
            "expires_at,snapshot,status) VALUES (?,?,?,?,?,?,?,'active')",
            (user_id, int(plan["id"]), order_no or "", plan["name"], now, expires,
             json.dumps({"quota_bytes": grant, "egress_bytes": egress,
                         "speed_kbps": plan["speed_kbps"],
                         "max_tasks": plan["max_tasks"],
                         "retention_days": plan["retention_days"],
                         "allowed_providers": _json_list(plan["allowed_providers"])},
                        ensure_ascii=False)))
    db.audit("plan.apply", f"{plan['name']} -> uid {user_id}", actor_id=user_id,
             actor_name=user.get("username") or "")
    return {"expires_at": expires, "quota_bytes": grant, "egress_bytes": egress}


def revoke_order(user_id: int, order_no: str) -> dict[str, Any]:
    """退款批准后收回该订单授予的套餐权益（额度 / 下载流量 / 时长）。

    - 一次性额度（quota_days=-1 / egress_days=-1）：按 order.quantity 份扣减
    - 周期制额度：只有该套餐没有其它在用的已支付订单时才清零
    - 时长：duration_days × quantity 天，从到期时间扣回，最低到「现在」
    """
    order = get_order(order_no)
    if not order or str(order.get("kind") or "plan") == "topup":
        return {}
    plan = get_plan(int(order["plan_id"] or 0))
    if not plan:
        return {}
    qty = max(1, int(order.get("quantity") or 1))
    now = int(time.time())
    with db.db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if not row:
            return {}
        user = dict(row)

        # 该套餐是否还有其它已支付未退款订单
        others = 0
        for o in conn.execute(
                "SELECT order_no, quantity FROM orders WHERE user_id=? AND plan_id=? "
                "AND status='paid' AND order_no<>?", (user_id, int(plan["id"]), order_no)):
            others += max(1, int(o["quantity"] or 1))

        cur_q = int(user.get("plan_quota_bytes") or 0)
        cur_e = int(user.get("plan_egress_bytes") or 0)
        cur_exp = int(user.get("plan_expires_at") or 0)

        quota_days = int(plan["quota_days"] or 0)
        egress_days = int(plan["egress_days"] or 0)
        days = int(plan["duration_days"] or 0) * qty

        qb = int(plan["quota_bytes"] or 0)
        eb = int(plan["egress_bytes"] or 0)
        if quota_days == -1:
            new_q = max(0, cur_q - qb * qty)
        else:
            new_q = 0 if others == 0 else cur_q   # 周期制：退光才清零
        if egress_days == -1:
            new_e = max(0, cur_e - eb * qty)
        else:
            new_e = 0 if others == 0 else cur_e

        new_exp = 0
        if cur_exp:
            new_exp = cur_exp - days * 86400 if days else cur_exp
            if new_exp < now:
                new_exp = now if (others or new_q or new_e) else 0

        clear = (new_exp == 0 or new_exp <= now) and new_q == 0 and new_e == 0
        if clear:
            conn.execute(
                "UPDATE users SET plan_id=0, plan_name='', plan_quota_bytes=0,"
                " plan_egress_bytes=0, plan_expires_at=0, plan_started_at=0,"
                " plan_cycle_start=0, plan_egress_start=0 WHERE id=?", (user_id,))
        else:
            conn.execute(
                "UPDATE users SET plan_quota_bytes=?, plan_egress_bytes=?, plan_expires_at=?"
                " WHERE id=?", (new_q, new_e, new_exp, user_id))
    result = {"quota_bytes": new_q, "egress_bytes": new_e,
              "expires_at": new_exp, "cleared": clear,
              "quota_cut": max(0, cur_q - new_q), "egress_cut": max(0, cur_e - new_e)}
    db.audit("plan.revoke",
             f"{plan['name']} ×{qty} -> uid {user_id} 扣转存 {result['quota_cut']}B "
             f"扣下载 {result['egress_cut']}B", actor_id=user_id)
    return result


def expire_if_needed(user: dict) -> bool:
    """Clear an elapsed plan. Base limits were never modified, so nothing to restore."""
    if not user.get("plan_id"):
        return False
    expires = int(user.get("plan_expires_at") or 0)
    if expires == 0 or expires > int(time.time()):
        return False
    with db.db() as conn:
        conn.execute(
            "UPDATE users SET plan_id=0, plan_name='', plan_started_at=0, plan_expires_at=0,"
            " plan_quota_bytes=0, plan_egress_bytes=0, plan_cycle_start=0, plan_egress_start=0,"
            " plan_previous='{}' WHERE id=?", (user["id"],))
        conn.execute("UPDATE user_plans SET status='expired' WHERE user_id=? AND status='active'",
                     (user["id"],))
    db.audit("plan.expire", f"uid {user['id']} {user.get('plan_name') or ''}",
             actor_id=user["id"], actor_name=user.get("username") or "")
    return True


def sweep_expired() -> int:
    now = int(time.time())
    with db.db() as conn:
        rows = conn.execute(
            "SELECT * FROM users WHERE plan_id>0 AND plan_expires_at>0 AND plan_expires_at<=?",
            (now,)).fetchall()
    count = 0
    for row in rows:
        try:
            if expire_if_needed(dict(row)):
                count += 1
        except Exception:
            pass
    return count


# --------------------------------------------------------------------------
# orders
# --------------------------------------------------------------------------
def order_json(row) -> dict[str, Any]:
    return {
        "order_no": row["order_no"],
        "plan_id": row["plan_id"],
        "plan_name": row["plan_name"],
        "quantity": int(row["quantity"] or 1) if "quantity" in row.keys() else 1,
        "amount_cents": int(row["amount_cents"] or 0),
        "amount": payments.money(row["amount_cents"]),
        "channel": row["channel"],
        "kind": row["kind"] if "kind" in row.keys() else "plan",
        "status": row["status"],
        "trade_no": row["trade_no"],
        "code_url": row["code_url"],
        "pay_url": row["pay_url"],
        "message": row["message"],
        "created_at": row["created_at"],
        "paid_at": row["paid_at"],
        "expires_at": row["expires_at"],
    }


def get_order(order_no: str):
    with db.db() as conn:
        return db.row_to_dict(conn.execute(
            "SELECT * FROM orders WHERE order_no=?", (order_no,)).fetchone())


def create_order(user: dict, plan: dict, channel: str, quantity: int = 1) -> dict[str, Any]:
    if channel not in payments.CHANNELS:
        raise ValueError("不支持的支付方式")
    quantity = max(1, min(99, int(quantity or 1)))
    now = int(time.time())
    order_no = payments.new_order_no()
    amount = int(plan["price_cents"] or 0) * quantity
    with db.db() as conn:
        conn.execute(
            "INSERT INTO orders(order_no,user_id,plan_id,plan_name,quantity,amount_cents,channel,"
            "status,created_at,expires_at) VALUES (?,?,?,?,?,?,?,'pending',?,?)",
            (order_no, user["id"], int(plan["id"]), plan["name"], quantity, amount,
             channel, now, now + 1800))
    return order_json(get_order(order_no))


def mark_paid(order_no: str, trade_no: str = "", raw: str = "") -> dict[str, Any] | None:
    """Mark an order paid and apply its plan. Idempotent."""
    now = int(time.time())
    with db.db() as conn:
        row = conn.execute("SELECT * FROM orders WHERE order_no=?", (order_no,)).fetchone()
        if not row:
            return None
        order = dict(row)
        if order["status"] == "paid":
            return order_json(row)
        conn.execute("UPDATE orders SET status='paid', paid_at=?, trade_no=?, raw=? WHERE order_no=?",
                     (now, trade_no or order["trade_no"], raw[:4000], order_no))
    if order.get("kind") == "topup":
        import wallet
        wallet.credit(int(order["user_id"]), int(order["amount_cents"] or 0), "topup",
                      note="余额充值", ref=order_no)
    else:
        plan = get_plan(int(order["plan_id"]))
        if plan:
            qty = int(order.get("quantity") or 1) if "quantity" in order.keys() else 1
            apply_plan(int(order["user_id"]), plan, order_no, quantity=qty)
    db.audit("order.paid", f"{order['plan_name']} {payments.money(order['amount_cents'])}",
             actor_id=int(order["user_id"]), actor_name="")
    return order_json(get_order(order_no))


def close_order(order_no: str) -> None:
    with db.db() as conn:
        conn.execute("UPDATE orders SET status='closed' WHERE order_no=? AND status='pending'",
                     (order_no,))


def user_orders(user_id: int, limit: int = 20) -> list[dict[str, Any]]:
    with db.db() as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit)).fetchall()
    return [order_json(r) for r in rows]
