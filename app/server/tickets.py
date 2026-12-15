"""用户工单：普通用户提交问题，管理员收消息并回复。"""
from __future__ import annotations

import time
from typing import Any

import db

CATEGORY_LABEL = {
    "bug": "功能异常",
    "billing": "支付 / 退款",
    "quota": "额度 / 限速",
    "account": "账号 / 登录",
    "provider": "网盘下载",
    "other": "其他",
}
STATUS_LABEL = {"open": "待处理", "replied": "已回复", "closed": "已关闭"}


def _json(row, replies=None) -> dict[str, Any]:
    d = {
        "id": row["id"],
        "user_id": row["user_id"],
        "subject": row["subject"] or "",
        "category": row["category"] or "other",
        "category_label": CATEGORY_LABEL.get(row["category"] or "other", "其他"),
        "body": row["body"] or "",
        "status": row["status"] or "open",
        "status_label": STATUS_LABEL.get(row["status"] or "open", "待处理"),
        "created_at": int(row["created_at"] or 0),
        "updated_at": int(row["updated_at"] or 0),
        "closed_at": int(row["closed_at"] or 0),
    }
    if replies is not None:
        d["replies"] = replies
    return d


def _replies(ticket_id: int) -> list[dict[str, Any]]:
    with db.db() as conn:
        rows = conn.execute(
            "SELECT r.*, u.username FROM ticket_replies r "
            "LEFT JOIN users u ON u.id=r.author_id "
            "WHERE r.ticket_id=? ORDER BY r.id ASC", (ticket_id,)).fetchall()
    return [{
        "id": r["id"], "ticket_id": r["ticket_id"],
        "author_id": int(r["author_id"] or 0),
        "author_name": r["username"] or ("管理员" if r["author_role"] == "admin" else "用户"),
        "author_role": r["author_role"] or "user",
        "body": r["body"] or "",
        "created_at": int(r["created_at"] or 0),
    } for r in rows]


def create(user_id: int, subject: str, body: str, category: str = "other") -> dict[str, Any]:
    subject = str(subject or "").strip()[:120]
    body = str(body or "").strip()[:4000]
    if not subject:
        raise ValueError("请填写标题")
    if not body:
        raise ValueError("请描述问题")
    if category not in CATEGORY_LABEL:
        category = "other"
    now = int(time.time())
    with db.db() as conn:
        cur = conn.execute(
            "INSERT INTO tickets(user_id,subject,category,body,status,created_at,updated_at) "
            "VALUES (?,?,?,?,'open',?,?)", (user_id, subject, category, body, now, now))
        tid = cur.lastrowid
        row = conn.execute("SELECT * FROM tickets WHERE id=?", (tid,)).fetchone()
    db.audit("ticket.create", f"#{tid} {subject}", actor_id=user_id)
    return _json(row, _replies(tid))


def list_user(user_id: int) -> list[dict[str, Any]]:
    with db.db() as conn:
        rows = conn.execute("SELECT * FROM tickets WHERE user_id=? ORDER BY updated_at DESC, id DESC LIMIT 50",
                            (user_id,)).fetchall()
    with db.db() as conn:
        counts = {r[0]: r[1] for r in conn.execute(
            "SELECT ticket_id, COUNT(*) FROM ticket_replies GROUP BY ticket_id")}
    out = []
    for r in rows:
        item = _json(r)
        item["reply_count"] = int(counts.get(r["id"], 0) or 0)
        out.append(item)
    return out


def list_admin(status: str = "", limit: int = 100) -> list[dict[str, Any]]:
    sql = ("SELECT t.*, u.username FROM tickets t LEFT JOIN users u ON u.id=t.user_id")
    args: list[Any] = []
    if status in STATUS_LABEL:
        sql += " WHERE t.status=?"
        args.append(status)
    sql += " ORDER BY (t.status='open') DESC, t.updated_at DESC, t.id DESC LIMIT ?"
    args.append(limit)
    with db.db() as conn:
        rows = conn.execute(sql, args).fetchall()
        counts = {r[0]: r[1] for r in conn.execute(
            "SELECT ticket_id, COUNT(*) FROM ticket_replies GROUP BY ticket_id")}
    out = []
    for r in rows:
        item = _json(r)
        item["username"] = r["username"] or f"用户{r['user_id']}"
        item["reply_count"] = int(counts.get(r["id"], 0) or 0)
        out.append(item)
    return out


def get(ticket_id: int, user_id: int | None = None) -> dict[str, Any] | None:
    with db.db() as conn:
        row = conn.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
        if not row:
            return None
        if user_id is not None and int(row["user_id"]) != int(user_id):
            return None
        uname = conn.execute("SELECT username FROM users WHERE id=?", (row["user_id"],)).fetchone()
    item = _json(row, _replies(ticket_id))
    item["username"] = (uname[0] if uname else "") or f"用户{row['user_id']}"
    return item


def add_reply(ticket_id: int, author_id: int, role: str, body: str) -> dict[str, Any]:
    body = str(body or "").strip()[:4000]
    if not body:
        raise ValueError("请填写内容")
    now = int(time.time())
    with db.db() as conn:
        row = conn.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
        if not row:
            raise ValueError("工单不存在")
        if row["status"] == "closed" and role != "admin":
            raise ValueError("工单已关闭，请重新提交")
        conn.execute(
            "INSERT INTO ticket_replies(ticket_id,author_id,author_role,body,created_at) "
            "VALUES (?,?,?,?,?)", (ticket_id, author_id, role, body, now))
        new_status = "replied" if role == "admin" else ("open" if row["status"] == "closed" else row["status"])
        conn.execute("UPDATE tickets SET updated_at=?, status=? WHERE id=?",
                     (now, new_status, ticket_id))
    db.audit("ticket.reply", f"#{ticket_id} by {role}", actor_id=author_id)
    return get(ticket_id) or {}


def close(ticket_id: int, actor_id: int) -> dict[str, Any]:
    now = int(time.time())
    with db.db() as conn:
        row = conn.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
        if not row:
            raise ValueError("工单不存在")
        conn.execute("UPDATE tickets SET status='closed', closed_at=?, updated_at=? WHERE id=?",
                     (now, now, ticket_id))
    db.audit("ticket.close", f"#{ticket_id}", actor_id=actor_id)
    return get(ticket_id) or {}


def pending_count() -> int:
    """待处理工单（open）数量，管理员角标用。"""
    with db.db() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM tickets WHERE status='open'").fetchone()[0] or 0)


def unread_for_user(user_id: int) -> int:
    """用户有「管理员已回复」但自己还没看过回复的工单数（简单口径：replied 状态）。"""
    with db.db() as conn:
        return int(conn.execute(
            "SELECT COUNT(*) FROM tickets WHERE user_id=? AND status='replied'", (user_id,)).fetchone()[0] or 0)
