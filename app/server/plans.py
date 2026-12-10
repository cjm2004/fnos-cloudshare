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
        "quota_label": services.human_size(row["quota_bytes"]) if row["quota_bytes"] else "不限",
        "speed_kbps": int(row["speed_kbps"] or 0),
        "speed_label": f"{row['speed_kbps']} KB/s" if row["speed_kbps"] else "不限速",
        "max_tasks": int(row["max_tasks"] or 0),
        "retention_days": int(row["retention_days"] or 0),
        "allowed_providers": _json_list(row["allowed_providers"]),
        "features": _json_list(row["features"]),
        "badge": row["badge"],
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
ENTITLEMENT_FIELDS = ("quota_bytes", "quota_period", "speed_kbps", "max_tasks",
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
    return {
        "active": active,
        "plan_id": plan_id,
        "name": user.get("plan_name") or "",
        "started_at": int(user.get("plan_started_at") or 0),
        "expires_at": expires,
        "days_left": days_left,
        "permanent": bool(plan_id and expires == 0),
    }


def apply_plan(user_id: int, plan: dict, order_no: str = "") -> dict[str, Any]:
    """Grant ``plan`` to ``user_id`` and extend it if one is still active."""
    now = int(time.time())
    with db.db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if not row:
            raise ValueError("用户不存在")
        user = dict(row)
        previous = services.json_field(user.get("plan_previous"), {})
        if not plan_active(user) or not previous:
            previous = {key: user.get(key) for key in ENTITLEMENT_FIELDS}
        days = int(plan["duration_days"] or 0)
        current_expiry = int(user.get("plan_expires_at") or 0)
        if plan_active(user) and current_expiry:
            base = current_expiry
        else:
            base = now
        expires = base + days * 86400 if days > 0 else 0
        providers = _json_list(plan["allowed_providers"])
        if not providers:
            providers = services.json_field(user.get("allowed_providers"), [])
        conn.execute(
            "UPDATE users SET plan_id=?, plan_name=?, plan_started_at=?, plan_expires_at=?,"
            " plan_previous=?, quota_bytes=?, quota_period=?, speed_kbps=?, max_tasks=?,"
            " retention_days=?, allowed_providers=? WHERE id=?",
            (int(plan["id"]), plan["name"], int(user.get("plan_started_at") or now),
             expires, json.dumps(previous, ensure_ascii=False),
             int(plan["quota_bytes"] or 0), "total",
             int(plan["speed_kbps"] or 0), int(plan["max_tasks"] or 0),
             int(plan["retention_days"] or 7),
             json.dumps(providers, ensure_ascii=False), user_id))
        conn.execute(
            "INSERT INTO user_plans(user_id,plan_id,order_no,plan_name,started_at,"
            "expires_at,snapshot,status) VALUES (?,?,?,?,?,?,?,'active')",
            (user_id, int(plan["id"]), order_no or "", plan["name"], now, expires,
             json.dumps({"quota_bytes": plan["quota_bytes"],
                         "speed_kbps": plan["speed_kbps"],
                         "max_tasks": plan["max_tasks"],
                         "retention_days": plan["retention_days"],
                         "allowed_providers": providers}, ensure_ascii=False)))
    db.audit("plan.apply", f"{plan['name']} -> uid {user_id}", actor_id=user_id,
             actor_name=user.get("username") or "")
    return {"expires_at": expires}


def expire_if_needed(user: dict) -> bool:
    """Restore previous limits once a plan has elapsed. Returns True if changed."""
    if not user.get("plan_id"):
        return False
    expires = int(user.get("plan_expires_at") or 0)
    if expires == 0 or expires > int(time.time()):
        return False
    previous = services.json_field(user.get("plan_previous"), {})
    providers = previous.get("allowed_providers") or []
    if isinstance(providers, str):
        try:
            providers = json.loads(providers)
        except (TypeError, ValueError):
            providers = []
    with db.db() as conn:
        conn.execute(
            "UPDATE users SET plan_id=0, plan_name='', plan_started_at=0, plan_expires_at=0,"
            " plan_previous='{}', quota_bytes=?, quota_period=?, speed_kbps=?, max_tasks=?,"
            " retention_days=?, allowed_providers=? WHERE id=?",
            (int(previous.get("quota_bytes") or 0), previous.get("quota_period") or "month",
             int(previous.get("speed_kbps") or 0), int(previous.get("max_tasks") or 2),
             int(previous.get("retention_days") or 7),
             json.dumps(providers, ensure_ascii=False),
             user["id"]))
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
        "amount_cents": int(row["amount_cents"] or 0),
        "amount": payments.money(row["amount_cents"]),
        "channel": row["channel"],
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


def create_order(user: dict, plan: dict, channel: str) -> dict[str, Any]:
    if channel not in payments.CHANNELS:
        raise ValueError("不支持的支付方式")
    now = int(time.time())
    order_no = payments.new_order_no()
    with db.db() as conn:
        conn.execute(
            "INSERT INTO orders(order_no,user_id,plan_id,plan_name,amount_cents,channel,"
            "status,created_at,expires_at) VALUES (?,?,?,?,?,?,'pending',?,?)",
            (order_no, user["id"], int(plan["id"]), plan["name"],
             int(plan["price_cents"] or 0), channel, now, now + 1800))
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
    plan = get_plan(int(order["plan_id"]))
    if plan:
        apply_plan(int(order["user_id"]), plan, order_no)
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
