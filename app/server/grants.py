"""Admin grants ("券") and the ordered consumption buckets.

Voucher usage is persisted when a transfer or download is recorded.
"""
from __future__ import annotations

import json
import time
from typing import Any

import db

KINDS = ("quota", "speed", "cash", "egress")
KIND_LABEL = {"quota": "转存容量券", "speed": "高速券", "cash": "余额券",
              "egress": "下载流量券"}


def _get(row, key, default=0):
    try:
        return row[key] if key in row.keys() and row[key] is not None else default
    except (IndexError, KeyError):
        return default


def grant_json(row, now: int | None = None) -> dict[str, Any]:
    now = int(time.time()) if now is None else now
    total = int(_get(row, "bytes_total", 0) or 0)
    used = min(total, max(0, int(_get(row, "bytes_used", 0) or 0)))
    amount = int(_get(row, "amount_cents", 0) or 0)
    kind = row["kind"]
    claim_until = int(_get(row, "claim_until", 0) or 0)
    active_days = int(_get(row, "active_days", 0) or 0)
    claimed = bool(_get(row, "claimed", 0))
    expires_at = int(row["expires_at"] or 0)
    if kind == "cash":
        value_text = f"¥{amount / 100:.2f}" if amount else "¥0.00"
    else:
        value_text = f"{total / 1073741824:.2f} GB" if total else "不限"
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "kind": kind,
        "kind_label": KIND_LABEL.get(kind, kind),
        "title": row["title"] or KIND_LABEL.get(kind, "券"),
        "note": row["note"] or "",
        "bytes_total": total,
        "used_bytes": used,
        "remaining_bytes": total - used,
        "amount_cents": amount,
        "size_text": value_text,
        "value_text": value_text,
        "speed_kbps": int(row["speed_kbps"] or 0),
        "status": row["status"],
        "claimed": claimed,
        "claim_until": claim_until,
        "claim_expired": bool(claim_until and claim_until <= now and not claimed),
        "active_days": active_days,
        "message_id": int(_get(row, "message_id", 0) or 0),
        "expires_at": expires_at,
        "expired": bool(expires_at and expires_at <= now),
        "created_at": int(row["created_at"] or 0),
        "activated_at": int(row["activated_at"] or 0),
    }


def count_owned(user_id: int) -> int:
    """待处理券数量：未领取 + 已领取但还没用（active 已生效的不算）。"""
    now = int(time.time())
    with db.db() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM grants WHERE user_id=? AND status='pending' "
            "AND (claim_until=0 OR claim_until>?)", (user_id, now)).fetchone()
    return int(row[0] or 0)


def count_all(user_id: int) -> int:
    """用户名下所有未失效券（含已生效的）。"""
    now = int(time.time())
    with db.db() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM grants WHERE user_id=? AND status IN ('pending','active') "
            "AND (expires_at=0 OR expires_at>?)", (user_id, now)).fetchone()
    return int(row[0] or 0)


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


def _voucher_rows(conn, uid, kinds, now, started):
    marks = ','.join('?' for _ in kinds)
    return conn.execute(
        f"SELECT * FROM grants WHERE user_id=? AND kind IN ({marks}) AND status='active' "
        "AND activated_at<=? AND created_at<=? AND (expires_at=0 OR expires_at>?) ORDER BY id",
        (uid, *kinds, started, started, now)).fetchall()


def voucher_items(conn, uid, kinds, now):
    return [grant_json(row, now) for row in _voucher_rows(conn, uid, kinds, now, now)]


def consume_bytes(conn, uid, kinds, total, now, started):
    left = total
    for row in _voucher_rows(conn, uid, kinds, now, started):
        take = min(left, max(0, row['bytes_total'] - row['bytes_used']))
        if take:
            conn.execute('UPDATE grants SET bytes_used=bytes_used+? WHERE id=?', (take, row['id']))
            left -= take
        if not left:
            break
    return total - left


def voucher_breakdown(user_id: int, used_bytes: int) -> tuple[list[dict[str, Any]], int, int]:
    """Return stored ingress voucher consumption, not positional estimates."""
    with db.db() as conn:
        items = voucher_items(conn, user_id, ('quota', 'speed'), int(time.time()))
    return items, sum(row['bytes_total'] for row in items), sum(row['used_bytes'] for row in items)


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
                 created_by: int = 0, amount_cents: int = 0, claim_until: int = 0,
                 active_days: int = 0, message_id: int = 0,
                 auto_activate: bool = False) -> dict[str, Any]:
    if kind not in KINDS:
        raise ValueError("不支持的券类型")
    now = int(time.time())
    activated = now if auto_activate else 0
    if auto_activate and active_days:
        expires_at = now + active_days * 86400
    with db.db() as conn:
        cur = conn.execute(
            "INSERT INTO grants(user_id,kind,title,note,bytes_total,amount_cents,speed_kbps,"
            "status,expires_at,claim_until,active_days,claimed,message_id,created_at,"
            "activated_at,created_by) VALUES (?,?,?,?,?,?,?,'pending_or_active',?,?,?,?,?,?,?,?)"
            .replace("'pending_or_active'", "'active'" if auto_activate else "'pending'"),
            (user_id, kind, title[:60], note[:200], max(0, int(bytes_total)),
             max(0, int(amount_cents)), max(0, int(speed_kbps)), int(expires_at),
             int(claim_until), max(0, int(active_days)), 1 if auto_activate else 0,
             int(message_id), now, activated, created_by))
        grant_id = cur.lastrowid
        row = conn.execute("SELECT * FROM grants WHERE id=?", (grant_id,)).fetchone()
    db.audit("grant.create", f"uid {user_id} {kind} {bytes_total}",
             actor_id=created_by or 0, actor_name="")
    return grant_json(row)


def claim(grant_id: int, user_id: int) -> dict[str, Any]:
    """用户点击「领取」：仅标记已领取，仍需点击「使用」才生效。"""
    now = int(time.time())
    with db.db() as conn:
        row = conn.execute("SELECT * FROM grants WHERE id=? AND user_id=?",
                           (grant_id, user_id)).fetchone()
        if not row:
            raise ValueError("券不存在")
        if row["status"] == "active":
            return grant_json(row)
        claim_until = int(_get(row, "claim_until", 0) or 0)
        if claim_until and claim_until <= now:
            raise ValueError("该券已超过领取期限")
        conn.execute("UPDATE grants SET claimed=1 WHERE id=?", (grant_id,))
        row = conn.execute("SELECT * FROM grants WHERE id=?", (grant_id,)).fetchone()
    db.audit("grant.claim", f"grant {grant_id}", actor_id=user_id)
    return grant_json(row)


def activate(grant_id: int, user_id: int) -> dict[str, Any]:
    now = int(time.time())
    with db.write_transaction() as conn:
        row = conn.execute("SELECT * FROM grants WHERE id=? AND user_id=?",
                           (grant_id, user_id)).fetchone()
        if not row:
            raise ValueError("券不存在")
        if row["status"] == "active":
            return grant_json(row)
        claim_until = int(_get(row, "claim_until", 0) or 0)
        if claim_until and claim_until <= now:
            raise ValueError("该券已超过领取期限")
        if row["expires_at"] and int(row["expires_at"]) <= now:
            raise ValueError("券已过期")
        active_days = int(_get(row, "active_days", 0) or 0)
        new_expiry = now + active_days * 86400 if active_days else int(row["expires_at"] or 0)
        conn.execute("UPDATE grants SET status='active', activated_at=?, claimed=1,"
                     " expires_at=? WHERE id=?", (now, new_expiry, grant_id))
        row = conn.execute("SELECT * FROM grants WHERE id=?", (grant_id,)).fetchone()
        if row["kind"] == "cash":
            import wallet
            wallet.credit(user_id, int(_get(row, "amount_cents", 0) or 0), "voucher",
                          note=f"余额券 {row['title']}", ref=str(grant_id), conn=conn)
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
