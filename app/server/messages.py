"""站内私信：管理员 → 用户。"""
from __future__ import annotations

import time
from typing import Any

import db


def send(sender_id: int, receiver_id: int, title: str, body: str,
         gift: dict[str, Any] | None = None) -> dict[str, Any]:
    title = str(title or "").strip()[:100] or "系统消息"
    body = str(body or "").strip()[:2000]
    if not body:
        raise ValueError("内容不能为空")
    now = int(time.time())
    with db.db() as conn:
        cur = conn.execute(
            "INSERT INTO messages(sender_id,receiver_id,title,body,read,created_at) "
            "VALUES (?,?,?,?,0,?)", (int(sender_id), int(receiver_id), title, body, now))
        mid = cur.lastrowid
        row = conn.execute("SELECT * FROM messages WHERE id=?", (mid,)).fetchone()
    if gift:
        _attach_gift(mid, receiver_id, sender_id, gift)
    db.audit("message.send", f"uid {receiver_id} {title}", actor_id=sender_id or 0)
    return message_json(row)


def _attach_gift(message_id: int, receiver_id: int, sender_id: int, gift: dict[str, Any]) -> None:
    """余额/容量实时到账；券需要用户领取并手动使用。"""
    import grants
    import wallet
    balance = int(gift.get("balance_cents") or 0)
    if balance > 0:
        wallet.credit(receiver_id, balance, "gift",
                      note=f"管理员赠送（私信 #{message_id}）", ref=f"msg{message_id}")
    quota = int(gift.get("bytes") or 0)
    if quota > 0:
        grants.create_grant(receiver_id, "quota", title="管理员赠送转存容量",
                            note="私信附赠转存容量，已直接生效。", bytes_total=quota,
                            created_by=sender_id, message_id=message_id,
                            auto_activate=True)
    egress = int(gift.get("egress_bytes") or 0)
    if egress > 0:
        grants.create_grant(receiver_id, "egress", title="管理员赠送下载流量",
                            note="私信附赠下载流量，已直接生效。", bytes_total=egress,
                            created_by=sender_id, message_id=message_id,
                            auto_activate=True)
    voucher = gift.get("voucher") or None
    if voucher:
        kind = str(voucher.get("kind") or "quota")
        claim_days = int(voucher.get("claim_days") or 0)
        active_days = int(voucher.get("active_days") or 0)
        grants.create_grant(
            receiver_id, kind,
            title=str(voucher.get("title") or ""),
            note=str(voucher.get("note") or "来自管理员私信，请先领取再使用。"),
            bytes_total=int(voucher.get("bytes") or 0),
            amount_cents=int(voucher.get("amount_cents") or 0),
            speed_kbps=int(voucher.get("speed_kbps") or 0),
            claim_until=int(time.time()) + claim_days * 86400 if claim_days else 0,
            active_days=active_days, created_by=sender_id, message_id=message_id)


def message_json(row, sender_name: str = "") -> dict[str, Any]:
    return {
        "id": row["id"], "sender_id": int(row["sender_id"] or 0),
        "sender_name": sender_name,
        "receiver_id": int(row["receiver_id"] or 0),
        "title": row["title"] or "", "body": row["body"] or "",
        "read": bool(row["read"]),
        "created_at": int(row["created_at"] or 0),
    }


def inbox(user_id: int, limit: int = 100) -> list[dict[str, Any]]:
    with db.db() as conn:
        rows = conn.execute(
            "SELECT m.*, u.username FROM messages m LEFT JOIN users u ON u.id=m.sender_id "
            "WHERE m.receiver_id=? ORDER BY m.id DESC LIMIT ?", (user_id, limit)).fetchall()
    items = []
    for r in rows:
        item = message_json(r, r["username"] or "系统")
        item["gifts"] = gifts_for_message(int(r["id"]), user_id)
        items.append(item)
    return items


def gifts_for_message(message_id: int, user_id: int) -> list[dict[str, Any]]:
    import grants
    with db.db() as conn:
        rows = conn.execute("SELECT * FROM grants WHERE message_id=? AND user_id=? ORDER BY id",
                            (message_id, user_id)).fetchall()
    return [grants.grant_json(r) for r in rows]


def unread_count(user_id: int) -> int:
    with db.db() as conn:
        row = conn.execute("SELECT COUNT(*) FROM messages WHERE receiver_id=? AND read=0",
                           (user_id,)).fetchone()
    return int(row[0] or 0)


def mark_read(user_id: int, message_id: int) -> None:
    with db.db() as conn:
        conn.execute("UPDATE messages SET read=1 WHERE id=? AND receiver_id=?",
                     (message_id, user_id))


def mark_all_read(user_id: int) -> None:
    with db.db() as conn:
        conn.execute("UPDATE messages SET read=1 WHERE receiver_id=? AND read=0", (user_id,))


def send_refund_notice(user_id: int, order_no: str, amount: str, status: str, note: str) -> None:
    """退款/拒绝后发一条站内私信通知用户。"""
    if status == "rejected":
        title = "退款申请被拒绝"
        body = f"订单 {order_no} 的退款申请（¥{amount}）已被拒绝。"
        if note:
            body += f"\n管理员回复：{note}"
    elif status == "approved":
        title = "退款已处理"
        body = f"订单 {order_no} 的退款（¥{amount}）已处理。"
        if note:
            body += f"\n备注：{note}"
    else:
        return
    send(0, user_id, title, body)
