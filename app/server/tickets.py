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


class TicketNotFound(ValueError):
    pass


def _json(row, replies=None, last_admin_reply_id: int = 0) -> dict[str, Any]:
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
        "unread": last_admin_reply_id > row["user_read_reply_id"],
    }
    if replies is not None:
        d["replies"] = replies
        d["last_admin_reply_id"] = last_admin_reply_id
    return d


def _replies(conn, ticket_id: int) -> list[dict[str, Any]]:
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


def _notify_admins(conn, user_id: int, ticket_id: int, title: str, now: int) -> None:
    # 同一事务写入站内消息，不把工单内容重复存到私信。
    conn.execute(
        "INSERT INTO messages(sender_id,receiver_id,title,body,read,created_at) "
        "SELECT ?,id,?,?,0,? FROM users WHERE role='admin' AND enabled=1 AND deleted=0",
        (user_id, title, f"工单 #{ticket_id} 待处理，请在管理面板查看。", now),
    )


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
    with db.db() as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        if not conn.execute("SELECT 1 FROM users WHERE id=? AND enabled=1 AND deleted=0",
                            (user_id,)).fetchone():
            raise ValueError("用户不存在")
        cur = conn.execute(
            "INSERT INTO tickets(user_id,subject,category,body,status,created_at,updated_at) "
            "VALUES (?,?,?,?,'open',?,?)", (user_id, subject, category, body, now, now))
        tid = cur.lastrowid
        _notify_admins(conn, user_id, tid, "新工单", now)
        row = conn.execute("SELECT * FROM tickets WHERE id=?", (tid,)).fetchone()
    db.audit("ticket.create", f"#{tid}", actor_id=user_id)
    return _json(row, [])


def list_user(user_id: int) -> list[dict[str, Any]]:
    with db.db() as conn:
        rows = conn.execute(
            "SELECT t.*, (SELECT COUNT(*) FROM ticket_replies r WHERE r.ticket_id=t.id) AS reply_count, "
            "COALESCE((SELECT MAX(r.id) FROM ticket_replies r WHERE r.ticket_id=t.id "
            "AND r.author_role='admin'),0) AS last_admin_reply_id FROM tickets t "
            "WHERE t.user_id=? ORDER BY t.updated_at DESC, t.id DESC LIMIT 50", (user_id,)).fetchall()
    out = []
    for r in rows:
        item = _json(r, last_admin_reply_id=r["last_admin_reply_id"])
        item["reply_count"] = r["reply_count"]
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
        item.pop("unread")  # 用户的阅读状态不用于管理员列表。
        item["username"] = r["username"] or f"用户{r['user_id']}"
        item["reply_count"] = int(counts.get(r["id"], 0) or 0)
        out.append(item)
    return out


def get(ticket_id: int, user_id: int | None = None) -> dict[str, Any] | None:
    with db.db() as conn, conn:
        conn.execute("BEGIN")  # 工单状态和回复列表使用同一读取快照。
        sql = "SELECT t.*, u.username FROM tickets t LEFT JOIN users u ON u.id=t.user_id WHERE t.id=?"
        params = (ticket_id,)
        if user_id is not None:
            sql += " AND t.user_id=?"
            params += (user_id,)
        row = conn.execute(sql, params).fetchone()
        if not row:
            return None
        replies = _replies(conn, ticket_id)
    last_admin_reply_id = next((r["id"] for r in reversed(replies) if r["author_role"] == "admin"), 0)
    item = _json(row, replies, last_admin_reply_id)
    item["username"] = row["username"] or f"用户{row['user_id']}"
    return item


def add_reply(ticket_id: int, author_id: int, role: str, body: str) -> dict[str, Any]:
    body = str(body or "").strip()[:4000]
    if not body:
        raise ValueError("请填写内容")
    if role not in ("user", "admin"):
        raise ValueError("未知回复角色")
    now = int(time.time())
    with db.db() as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        sql = "SELECT * FROM tickets WHERE id=?"
        params = (ticket_id,)
        if role == "user":
            sql += " AND user_id=?"
            params += (author_id,)
        row = conn.execute(sql, params).fetchone()
        if not row:
            raise TicketNotFound("工单不存在")
        if row["status"] == "closed" and role == "user":
            raise ValueError("工单已关闭，请重新提交")
        conn.execute(
            "INSERT INTO ticket_replies(ticket_id,author_id,author_role,body,created_at) "
            "VALUES (?,?,?,?,?)", (ticket_id, author_id, role, body, now))
        new_status = "replied" if role == "admin" else "open"
        conn.execute("UPDATE tickets SET updated_at=?, status=?, closed_at=0 WHERE id=?",
                     (now, new_status, ticket_id))
        if role == "user":
            _notify_admins(conn, author_id, ticket_id, "工单有新追问", now)
    db.audit("ticket.reply", f"#{ticket_id} by {role}", actor_id=author_id)
    return get(ticket_id, author_id if role == "user" else None) or {}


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
    """用户尚未读完管理员回复的工单数，与工单处理状态无关。"""
    with db.db() as conn:
        return int(conn.execute(
            "SELECT COUNT(*) FROM tickets t WHERE t.user_id=? AND EXISTS ("
            "SELECT 1 FROM ticket_replies r WHERE r.ticket_id=t.id AND r.author_role='admin' "
            "AND r.id > t.user_read_reply_id)", (user_id,)).fetchone()[0])


def mark_read(ticket_id: int, user_id: int, reply_id: int) -> bool:
    """仅确认客户端已展示的最后一条管理员回复，避免并发新回复被误标已读。"""
    with db.db() as conn:
        updated = conn.execute(
            "UPDATE tickets SET user_read_reply_id=MAX(user_read_reply_id, COALESCE(("
            "SELECT id FROM ticket_replies WHERE ticket_id=tickets.id AND id=? AND author_role='admin'"
            "),0)) WHERE id=? AND user_id=?", (reply_id, ticket_id, user_id))
    return updated.rowcount == 1


def delete_user_data(conn, user_id: int) -> None:
    """删除账号所属工单及相关回复；由调用方管理事务。"""
    conn.execute(
        "DELETE FROM ticket_replies WHERE author_id=? OR ticket_id IN (SELECT id FROM tickets WHERE user_id=?)",
        (user_id, user_id),
    )
    conn.execute("DELETE FROM tickets WHERE user_id=?", (user_id,))
