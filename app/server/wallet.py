"""用户余额、充值订单与退款申请。"""
from __future__ import annotations

import secrets
import time
from typing import Any

import db
import payments


def balance(user_id: int) -> int:
    with db.db() as conn:
        row = conn.execute("SELECT balance_cents FROM users WHERE id=?", (user_id,)).fetchone()
    return int(row[0] or 0) if row else 0


def _write_txn(conn, user_id: int, kind: str, amount: int, note: str = "", ref: str = "") -> int:
    after = int(conn.execute("SELECT balance_cents FROM users WHERE id=?",
                             (user_id,)).fetchone()[0] or 0)
    conn.execute(
        "INSERT INTO wallet_txns(user_id,kind,amount_cents,balance_after,ref,note,created_at) "
        "VALUES (?,?,?,?,?,?,?)", (user_id, kind, int(amount), after, ref[:64], note[:200],
                                    int(time.time())))
    return after


def credit(user_id: int, cents: int, kind: str = "topup", note: str = "", ref: str = "") -> int:
    cents = int(cents)
    if cents <= 0:
        raise ValueError("金额必须大于 0")
    with db.db() as conn:
        conn.execute("UPDATE users SET balance_cents = balance_cents + ? WHERE id=?",
                     (cents, user_id))
        after = _write_txn(conn, user_id, kind, cents, note, ref)
    db.audit("wallet.credit", f"uid {user_id} +{payments.money(cents)}", actor_id=user_id)
    return after


def debit(user_id: int, cents: int, kind: str = "purchase", note: str = "", ref: str = "") -> int:
    cents = int(cents)
    with db.db() as conn:
        row = conn.execute("SELECT balance_cents FROM users WHERE id=?", (user_id,)).fetchone()
        if not row or int(row[0] or 0) < cents:
            raise ValueError("余额不足")
        conn.execute("UPDATE users SET balance_cents = balance_cents - ? WHERE id=?",
                     (cents, user_id))
        after = _write_txn(conn, user_id, kind, -cents, note, ref)
    db.audit("wallet.debit", f"uid {user_id} -{payments.money(cents)}", actor_id=user_id)
    return after


def txns(user_id: int, limit: int = 50) -> list[dict[str, Any]]:
    with db.db() as conn:
        rows = conn.execute(
            "SELECT * FROM wallet_txns WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit)).fetchall()
    kind_label = {"topup": "充值", "refund": "退款", "purchase": "购买套餐",
                  "adjust": "管理员调整", "gift": "私信赠送", "voucher": "余额券兑换"}
    return [{
        "id": r["id"], "kind": r["kind"], "kind_label": kind_label.get(r["kind"], r["kind"]),
        "amount_cents": int(r["amount_cents"] or 0),
        "amount": payments.money(r["amount_cents"]),
        "positive": int(r["amount_cents"] or 0) > 0,
        "balance_after_cents": int(r["balance_after"] or 0),
        "note": r["note"] or "", "ref": r["ref"] or "",
        "created_at": int(r["created_at"] or 0),
    } for r in rows]


# --------------------------------------------------------------------------
# 充值订单（复用 orders 表，kind='topup'）
# --------------------------------------------------------------------------
def create_topup(user_id: int, cents: int, channel: str) -> dict[str, Any]:
    cents = int(cents)
    if cents < 100:
        raise ValueError("充值金额不能少于 1 元")
    if cents > 100000_00:
        raise ValueError("单笔充值不能超过 10 万元")
    no = payments.new_order_no()
    now = int(time.time())
    with db.db() as conn:
        conn.execute(
            "INSERT INTO orders(order_no,user_id,plan_id,kind,plan_name,amount_cents,channel,"
            "status,created_at,expires_at) VALUES (?,?,0,'topup','余额充值',?,?,'pending',?,?)",
            (no, user_id, cents, channel, now, now + 1800))
    return dict(get_order(no) or {})


def get_order(order_no: str):
    with db.db() as conn:
        row = conn.execute("SELECT * FROM orders WHERE order_no=?", (order_no,)).fetchone()
    return dict(row) if row else None


def pending_topups(limit: int = 100) -> list[dict[str, Any]]:
    with db.db() as conn:
        rows = conn.execute(
            "SELECT o.*, u.username FROM orders o LEFT JOIN users u ON u.id=o.user_id "
            "WHERE o.kind='topup' ORDER BY o.id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


# --------------------------------------------------------------------------
# 退款申请
# --------------------------------------------------------------------------
REFUND_METHOD_LABEL = {"balance": "退至余额", "qr": "收款码转账", "original": "原路退回"}


def refund_methods(order: dict, settings: dict) -> list[dict[str, Any]]:
    """订单可用退款方式：原路退回要求该渠道的商户凭据已配置。"""
    channel = str(order.get("channel") or "manual")
    out = [{"v": "balance", "label": "退至余额",
            "desc": "退回钱包余额，可直接购买其它套餐或继续下载"}]
    if channel == "balance":
        # 余额支付的订单：钱本来就在余额里，「原路」就是余额，无需其它选项
        return out
    original_ok = False
    if channel == "alipay" and settings.get("pay_alipay_enabled") \
            and settings.get("pay_alipay_app_id") and settings.get("pay_alipay_private_key"):
        original_ok = True
    elif channel == "wxpay" and settings.get("pay_wxpay_enabled") \
            and settings.get("pay_wxpay_app_id") and settings.get("pay_wxpay_mch_id") \
            and settings.get("pay_wxpay_api_key"):
        original_ok = True
    if original_ok:
        out.append({"v": "original", "label": "原路退回",
                    "desc": "退回原支付账户（管理员在渠道后台操作）"})
    else:
        # 扫码转账订单，或在线渠道未配置凭据 → 只能收款码转账
        out.append({"v": "qr", "label": "提交收款码",
                    "desc": "上传收款码，管理员转账给你"})
    return out


def refund_json(row, username: str = "") -> dict[str, Any]:
    method = row["refund_method"] if "refund_method" in row.keys() else "balance"
    return {
        "id": row["id"], "order_no": row["order_no"], "user_id": row["user_id"],
        "username": username,
        "amount_cents": int(row["amount_cents"] or 0),
        "amount": payments.money(row["amount_cents"]),
        "reason": row["reason"] or "", "status": row["status"],
        "refund_method": method,
        "refund_method_label": REFUND_METHOD_LABEL.get(method, method),
        "qr_account": row["qr_account"] if "qr_account" in row.keys() else "",
        "admin_note": row["admin_note"] or "",
        "created_at": int(row["created_at"] or 0),
        "handled_at": int(row["handled_at"] or 0),
    }


def request_refund(user_id: int, order_no: str, reason: str,
                  refund_method: str = "balance", qr_account: str = "") -> dict[str, Any]:
    reason = str(reason or "").strip()
    if len(reason) < 2:
        raise ValueError("请填写退款理由")
    refund_method = str(refund_method or "balance")
    with db.db() as conn:
        order_row = conn.execute("SELECT * FROM orders WHERE order_no=?", (order_no,)).fetchone()
    if not order_row:
        raise ValueError("订单不存在")
    allowed = {m["v"] for m in refund_methods(dict(order_row), db.all_settings())}
    if refund_method not in allowed:
        if refund_method == "original":
            raise ValueError("该订单不支持原路退回（支付渠道未配置），请选择退至余额或收款码")
        raise ValueError("退款方式无效")
    qr_account = str(qr_account or "").strip()
    if refund_method == "qr" and not qr_account:
        raise ValueError("请上传收款码或填写收款账号")
    with db.db() as conn:
        order = conn.execute("SELECT * FROM orders WHERE order_no=?", (order_no,)).fetchone()
        if not order or int(order["user_id"]) != user_id:
            raise ValueError("订单不存在")
        if order["kind"] != "plan":
            raise ValueError("充值订单不能申请退款")
        if order["status"] != "paid":
            raise ValueError("只有已支付的订单可以申请退款")
        exists = conn.execute(
            "SELECT 1 FROM refunds WHERE order_no=? AND status IN ('pending','approved')",
            (order_no,)).fetchone()
        if exists:
            raise ValueError("该订单已提交过退款申请")
        conn.execute(
            "INSERT INTO refunds(order_no,user_id,amount_cents,reason,refund_method,qr_account,"
            "status,created_at) VALUES (?,?,?,?,?,?,'pending',?)",
            (order_no, user_id, int(order["amount_cents"] or 0), reason[:500],
             refund_method, qr_account[:400000], int(time.time())))
        rid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        row = conn.execute("SELECT * FROM refunds WHERE id=?", (rid,)).fetchone()
    db.audit("refund.request", f"{order_no} {reason[:60]}", actor_id=user_id)
    return refund_json(row)


def list_refunds(user_id: int | None = None, limit: int = 100, pending_only: bool = False) -> list[dict[str, Any]]:
    sql = ("SELECT r.*, u.username FROM refunds r LEFT JOIN users u ON u.id=r.user_id ")
    where, args = [], []
    if user_id is not None:
        where.append("r.user_id=?")
        args.append(user_id)
    if pending_only:
        where.append("r.status='pending'")
    if where:
        sql += "WHERE " + " AND ".join(where) + " "
    sql += "ORDER BY r.id DESC LIMIT ?"
    args.append(limit)
    with db.db() as conn:
        rows = conn.execute(sql, tuple(args)).fetchall()
    return [refund_json(r, r["username"] or "") for r in rows]


def handle_refund(refund_id: int, approve: bool, note: str, actor_id: int) -> dict[str, Any]:
    with db.db() as conn:
        row = conn.execute("SELECT * FROM refunds WHERE id=?", (refund_id,)).fetchone()
        if not row:
            raise ValueError("申请不存在")
        if row["status"] != "pending":
            raise ValueError("该申请已处理")
        status = "approved" if approve else "rejected"
        conn.execute(
            "UPDATE refunds SET status=?, admin_note=?, handled_at=?, handled_by=? WHERE id=?",
            (status, str(note or "")[:200], int(time.time()), actor_id, refund_id))
    method = row["refund_method"] if "refund_method" in row.keys() else "balance"
    with db.db() as conn:
        order_row = conn.execute("SELECT * FROM orders WHERE order_no=?", (row["order_no"],)).fetchone()
    allowed = {m["v"] for m in refund_methods(dict(order_row) if order_row else {}, db.all_settings())}
    if approve and method not in allowed:
        raise ValueError(
            f"该订单不支持「{REFUND_METHOD_LABEL.get(method, method)}」"
            f"（支付渠道未配置或订单为余额支付），请改为"
            f"「{'、'.join(REFUND_METHOD_LABEL[m] for m in allowed)}」后再批准")
    revoked: dict[str, Any] = {}
    if approve:
        if method == "balance":
            credit(int(row["user_id"]), int(row["amount_cents"] or 0), "refund",
                   note=f"订单 {row['order_no']} 退款", ref=row["order_no"])
        # 收回该订单授予的套餐权益（额度 / 下载流量 / 时长）
        try:
            import plans
            revoked = plans.revoke_order(int(row["user_id"]), row["order_no"])
        except Exception:
            revoked = {}
        if revoked:
            try:
                import messages
                site = db.get_setting("site_name", "云盘共享")
                def _fmt(b: int) -> str:
                    if b >= 1073741824:
                        return f"{b / 1073741824:.2f} GB"
                    if b >= 1048576:
                        return f"{b / 1048576:.1f} MB"
                    if b >= 1024:
                        return f"{b / 1024:.1f} KB"
                    return f"{b} B"

                parts = []
                if revoked.get("quota_cut"):
                    parts.append(f"转存容量 {_fmt(int(revoked['quota_cut']))}")
                if revoked.get("egress_cut"):
                    parts.append(f"下载流量 {_fmt(int(revoked['egress_cut']))}")
                body = (f"订单 {row['order_no']} 的退款已处理，"
                        f"退还 ¥{int(row['amount_cents'] or 0) / 100:.2f}。")
                if parts:
                    body += f" 该订单授予的{'、'.join(parts)}已同时收回。"
                if revoked.get("cleared"):
                    body += " 套餐权益已全部收回，如需继续使用请重新购买。"
                messages.send(0, int(row["user_id"]), "退款已完成", body)
            except Exception:
                pass
    db.audit("refund." + status, f"{row['order_no']}", actor_id=actor_id)
    with db.db() as conn:
        r = conn.execute("SELECT * FROM refunds WHERE id=?", (refund_id,)).fetchone()
    return refund_json(r)
