"""Admin grants ("券") and the ordered consumption buckets.

Consumption order (per user request): 券 → 套餐 → 个人基础。
Voucher usage is derived positionally from the period ledger, so nothing has to
be written per task and the order stays deterministic.
"""
from __future__ import annotations

import json
import time
from typing import Any

import db

KINDS = ("quota", "speed")
KIND_LABEL = {"quota": "容量券", "speed": "高速券"}


def grant_json(row, now: int | None = None) -> dict[str, Any]:
    now = int(time.time()) if now is None else now
    total = int(row["bytes_total"] or 0)
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "kind": row["kind"],
        "kind_label": KIND_LABEL.get(row["kind"], row["kind"]),
        "title": row["title"] or KIND_LABEL.get(row["kind"], "券"),
        "note": row["note"] or "",
        "bytes_total": total,
        "size_text": f"{total / 1073741824:.2f} GB" if total else "不限",
        "speed_kbps": int(row["speed_kbps"] or 0),
        "status": row["status"],
        "expires_at": int(row["expires_at"] or 0),
        "expired": bool(row["expires_at"] and int(row["expires_at"]) <= now),
        "created_at": int(row["created_at"] or 0),
        "activated_at": int(row["activated_at"] or 0),
    }


def list_user_grants(user_id: int) -> list[dict[str, Any]]:
    with db.db() as conn:
        rows = conn.execute(
            "SELECT * FROM grants WHERE user_id=? ORDER BY id ASC", (user_id,)).fetchall()
    return [grant_json(r) for r in rows]


def list_grants(limit: int = 200) -> list[dict[str, Any]]:
    with db.db() as conn:
        rows = conn.execute(
            "SELECT g.*, u.username FROM grants g LEFT JOIN users u ON u.id=g.user_id "
            "ORDER BY g.id DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        item = grant_json(r)
        item["username"] = r["username"] or ""
        out.append(item)
    return out


def active_grants(user_id: int) -> list[dict[str, Any]]:
    """Active, unexpired grants in consumption order (oldest first)."""
    now = int(time.time())
    with db.db() as conn:
        rows = conn.execute(
            "SELECT * FROM grants WHERE user_id=? AND status='active' "
            "AND (expires_at=0 OR expires_at>?) ORDER BY id ASC",
            (user_id, now)).fetchall()
    return [dict(r) for r in rows]


def voucher_breakdown(user_id: int, used_bytes: int) -> tuple[list[dict[str, Any]], int, int]:
    """Split ``used_bytes`` across active vouchers in order.

    Returns (vouchers with used/remaining, total_bytes, used_bytes_of_vouchers).
    """
    vouchers = active_grants(user_id)
    left = max(0, int(used_bytes or 0))
    out: list[dict[str, Any]] = []
    total = 0
    taken_all = 0
    for row in vouchers:
        total_bytes = int(row["bytes_total"] or 0)
        total += total_bytes
        take = min(total_bytes, left)
        left -= take
        taken_all += take
        out.append({
            "id": row["id"],
            "kind": row["kind"],
            "title": row["title"] or KIND_LABEL.get(row["kind"], "券"),
            "speed_kbps": int(row["speed_kbps"] or 0),
            "bytes_total": total_bytes,
            "used_bytes": take,
            "remaining_bytes": max(0, total_bytes - take),
            "expires_at": int(row["expires_at"] or 0),
        })
    return out, total, taken_all


def boost_speed(user_id: int, used_bytes: int, base_speed: int) -> int:
    """Highest speed from vouchers that still have bytes left (0 = unlimited)."""
    vouchers, _total, _used = voucher_breakdown(user_id, used_bytes)
    speeds = [v["speed_kbps"] for v in vouchers if v["remaining_bytes"] > 0 and v["speed_kbps"]]
    if not speeds:
        return base_speed
    if base_speed == 0:
        return 0
    return max([base_speed, *speeds])


def create_grant(user_id: int, kind: str, *, title: str = "", note: str = "",
                 bytes_total: int = 0, speed_kbps: int = 0, expires_at: int = 0,
                 created_by: int = 0) -> dict[str, Any]:
    if kind not in KINDS:
        raise ValueError("不支持的券类型")
    now = int(time.time())
    with db.db() as conn:
        cur = conn.execute(
            "INSERT INTO grants(user_id,kind,title,note,bytes_total,speed_kbps,status,"
            "expires_at,created_at,created_by) VALUES (?,?,?,?,?,?,'pending',?,?,?)",
            (user_id, kind, title[:60], note[:200], max(0, int(bytes_total)),
             max(0, int(speed_kbps)), int(expires_at), now, created_by))
        grant_id = cur.lastrowid
        row = conn.execute("SELECT * FROM grants WHERE id=?", (grant_id,)).fetchone()
    db.audit("grant.create", f"uid {user_id} {kind} {bytes_total}",
             actor_id=created_by or 0, actor_name="")
    return grant_json(row)


def activate(grant_id: int, user_id: int) -> dict[str, Any]:
    now = int(time.time())
    with db.db() as conn:
        row = conn.execute("SELECT * FROM grants WHERE id=? AND user_id=?",
                           (grant_id, user_id)).fetchone()
        if not row:
            raise ValueError("券不存在")
        if row["status"] != "pending":
            return grant_json(row)
        if row["expires_at"] and int(row["expires_at"]) <= now:
            conn.execute("UPDATE grants SET status='expired' WHERE id=?", (grant_id,))
            raise ValueError("券已过期")
        conn.execute("UPDATE grants SET status='active', activated_at=? WHERE id=?",
                     (now, grant_id))
        row = conn.execute("SELECT * FROM grants WHERE id=?", (grant_id,)).fetchone()
    db.audit("grant.activate", f"grant {grant_id}", actor_id=user_id, actor_name="")
    return grant_json(row)


def delete_grant(grant_id: int, actor_id: int = 0) -> None:
    with db.db() as conn:
        conn.execute("DELETE FROM grants WHERE id=?", (grant_id,))
    db.audit("grant.delete", str(grant_id), actor_id=actor_id, actor_name="")


def expire_stale() -> int:
    now = int(time.time())
    with db.db() as conn:
        cur = conn.execute(
            "UPDATE grants SET status='expired' WHERE status IN ('pending','active') "
            "AND expires_at>0 AND expires_at<=?", (now,))
    return int(cur.rowcount or 0)


# --------------------------------------------------------------------------
# announcements
# --------------------------------------------------------------------------
def announcement_json(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "body": row["body"],
        "enabled": bool(row["enabled"]),
        "require_seconds": int(row["require_seconds"] or 0),
        "hide_days": int(row["hide_days"] or 0),
        "created_at": int(row["created_at"] or 0),
        "updated_at": int(row["updated_at"] or 0),
    }


def list_announcements(admin: bool = False) -> list[dict[str, Any]]:
    with db.db() as conn:
        sql = "SELECT * FROM announcements"
        if not admin:
            sql += " WHERE enabled=1"
        sql += " ORDER BY id DESC"
        rows = conn.execute(sql).fetchall()
    return [announcement_json(r) for r in rows]


def announcements_for(user_id: int) -> list[dict[str, Any]]:
    """Enabled announcements the user has not dismissed inside their hide window."""
    now = int(time.time())
    items = list_announcements()
    with db.db() as conn:
        dismissed = {r["announcement_id"]: int(r["at"] or 0) for r in conn.execute(
            "SELECT announcement_id, MAX(at) AS at FROM announcement_dismissals "
            "WHERE user_id=? GROUP BY announcement_id", (user_id,))}
    out = []
    for item in items:
        last = dismissed.get(item["id"], 0)
        hide = int(item["hide_days"] or 0)
        # hide_days = 0 means it pops up on every login
        if last and hide > 0 and now - last < hide * 86400:
            continue
        item["dismissed_at"] = last
        out.append(item)
    return out


def announcements_all(user_id: int) -> list[dict[str, Any]]:
    """All enabled announcements (newest first) with per-user dismissal state.

    ``suppressed`` means the user dismissed it and is still inside the
    hide_days window, so it no longer pops up on login.
    """
    now = int(time.time())
    items = list_announcements()
    with db.db() as conn:
        dismissed = {r["announcement_id"]: int(r["at"] or 0) for r in conn.execute(
            "SELECT announcement_id, MAX(at) AS at FROM announcement_dismissals "
            "WHERE user_id=? GROUP BY announcement_id", (user_id,))}
    out = []
    for item in items:
        last = dismissed.get(item["id"], 0)
        hide = int(item["hide_days"] or 0)
        suppressed = bool(last and hide > 0 and now - last < hide * 86400)
        item["dismissed_at"] = last
        item["suppressed"] = suppressed
        out.append(item)
    return out


def dismiss(user_id: int, announcement_id: int) -> None:
    with db.db() as conn:
        exists = conn.execute("SELECT 1 FROM announcements WHERE id=?",
                              (announcement_id,)).fetchone()
        if not exists:
            raise ValueError("公告不存在")
        conn.execute(
            "INSERT INTO announcement_dismissals(user_id,announcement_id,at) VALUES (?,?,?)",
            (user_id, announcement_id, int(time.time())))


def save_announcement(body: dict[str, Any], ann_id: int = 0) -> dict[str, Any]:
    title = str(body.get("title") or "").strip()[:100]
    text = str(body.get("body") or "").strip()[:4000]
    if not title and not text:
        raise ValueError("请填写公告标题或内容")
    enabled = 1 if body.get("enabled", True) else 0
    require = max(0, min(600, int(body.get("require_seconds") or 0)))
    hide = max(0, min(3650, int(body.get("hide_days") or 0)))
    now = int(time.time())
    with db.db() as conn:
        if ann_id:
            conn.execute(
                "UPDATE announcements SET title=?, body=?, enabled=?, require_seconds=?,"
                " hide_days=?, updated_at=? WHERE id=?",
                (title, text, enabled, require, hide, now, ann_id))
        else:
            cur = conn.execute(
                "INSERT INTO announcements(title,body,enabled,require_seconds,hide_days,"
                "created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
                (title, text, enabled, require, hide, now, now))
            ann_id = cur.lastrowid
        row = conn.execute("SELECT * FROM announcements WHERE id=?", (ann_id,)).fetchone()
    return announcement_json(row)


def delete_announcement(ann_id: int) -> None:
    with db.db() as conn:
        conn.execute("DELETE FROM announcements WHERE id=?", (ann_id,))
        conn.execute("DELETE FROM announcement_dismissals WHERE announcement_id=?", (ann_id,))
