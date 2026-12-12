"""Quota bucket accounting for the ingress quota (网盘 → NAS).

Buckets are charged in this order: 券 → 套餐 → 个人基础.

* voucher usage is cumulative and stored on ``grants.bytes_used``;
* plan usage is summed inside the plan's own cycle (``plans.quota_days``);
* base usage is the remainder of the ledger inside the user's quota cycle.

Every task writes one ``usage_charges`` row so base usage can be derived as
``ledger - charges`` without touching historical rows.
"""
from __future__ import annotations

import time
from typing import Any

import db


def plan_allows_provider(plan: dict | None, provider: str | None) -> bool:
    """套餐声明的可用网盘是否包含该网盘；未声明 = 全部网盘。"""
    if not plan or not provider:
        return True
    raw = plan.get("allowed_providers") if hasattr(plan, "get") else None
    allowed: list[str] = []
    if isinstance(raw, (list, tuple)):
        allowed = [str(x) for x in raw]
    elif isinstance(raw, str) and raw.strip():
        try:
            import json
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                allowed = [str(x) for x in parsed]
        except Exception:
            allowed = []
    if not allowed:
        return True
    if provider == "baidu_fnos":
        provider = "baidu"
    return provider in allowed or ("baidu_fnos" in allowed and provider == "baidu")


def _plan_cycle_days(user: dict, plan: dict | None) -> int:
    """-1 = 一次性（不重置）, 0 = 跟随用户周期, N = 每 N 天。"""
    try:
        days = int((plan or {}).get("quota_days") or 0)
    except (TypeError, ValueError):
        days = 0
    if days < 0:
        return -1
    if days == 0:
        days = int(user.get("quota_days") or 0)
    return max(0, days)


def plan_window(user: dict, plan: dict | None, now: int | None = None) -> int:
    """Start of the plan quota cycle; lazily advances and persists.

    ``-1`` (one-off pack) pins the window at the moment the plan started, so
    the allowance never refreshes; ``0`` follows the user's own cycle.
    """
    now = int(now or time.time())
    days = _plan_cycle_days(user, plan)
    if days == -1:
        return int(user.get("plan_started_at") or 0) or int(user.get("created_at") or now)
    if days == 0:
        return db.quota_cycle_start(user)
    start = int(user.get("plan_cycle_start") or 0) or now
    span = days * 86400
    if now - start >= span:
        start += ((now - start) // span) * span
        try:
            with db.db() as conn:
                conn.execute("UPDATE users SET plan_cycle_start=? WHERE id=?",
                             (start, user["id"]))
        except Exception:
            pass
    return start


def _sum(sql: str, args: tuple) -> int:
    with db.db() as conn:
        row = conn.execute(sql, args).fetchone()
    return int(row[0] or 0) if row else 0


def voucher_state(user_id: int) -> dict[str, Any]:
    now = int(time.time())
    with db.db() as conn:
        rows = conn.execute(
            "SELECT * FROM grants WHERE user_id=? AND status='active' AND kind IN ('quota','speed') "
            "AND (expires_at=0 OR expires_at>?) ORDER BY id ASC",
            (user_id, now)).fetchall()
    items = []
    total = used = 0
    for r in rows:
        grant_total = int(r["bytes_total"] or 0)
        grant_used = min(int(r["bytes_used"] or 0), grant_total)
        total += grant_total
        used += grant_used
        items.append({
            "id": r["id"], "kind": r["kind"],
            "title": r["title"] or ("高速券" if r["kind"] == "speed" else "容量券"),
            "speed_kbps": int(r["speed_kbps"] or 0),
            "bytes_total": grant_total,
            "used_bytes": grant_used,
            "remaining_bytes": max(0, grant_total - grant_used),
            "expires_at": int(r["expires_at"] or 0),
        })
    return {"items": items, "total": total, "used": used,
            "remaining": max(0, total - used)}


def plan_state(user: dict, plan: dict | None, provider: str | None = None) -> dict[str, Any]:
    covers = plan_allows_provider(plan, provider)
    quota = int((plan or {}).get("quota_bytes") or 0) if covers else 0
    if covers and not quota:
        quota = int(user.get("plan_quota_bytes") or 0)
    start = plan_window(user, plan)
    used = _sum("SELECT COALESCE(SUM(plan_bytes),0) FROM usage_charges WHERE user_id=? AND at>=?",
                (user["id"], start)) if quota else 0
    return {"quota": quota, "used": min(used, quota), "remaining": max(0, quota - used),
            "window_start": start, "cycle_days": _plan_cycle_days(user, plan)}


def base_state(user: dict) -> dict[str, Any]:
    cycle_start = db.quota_cycle_start(user)
    ledger = _sum("SELECT COALESCE(SUM(bytes),0) FROM usage_ledger WHERE user_id=? AND created_at>=?",
                  (user["id"], cycle_start))
    charged = _sum("SELECT COALESCE(SUM(voucher_bytes+plan_bytes),0) FROM usage_charges "
                   "WHERE user_id=? AND at>=?", (user["id"], cycle_start))
    return {"used": max(0, ledger - charged), "window_start": cycle_start}


def state(user: dict, plan: dict | None, provider: str | None = None) -> dict[str, Any]:
    vouchers = voucher_state(user["id"])
    plan_info = plan_state(user, plan, provider)
    base = base_state(user)
    return {"vouchers": vouchers, "plan": plan_info, "base": base}


def split(user: dict, plan: dict | None, total: int,
          provider: str | None = None) -> tuple[int, int]:
    """Decide how much of ``total`` goes to vouchers and to the plan."""
    total = max(0, int(total))
    now = int(time.time())
    st = state(user, plan, provider)
    take_v = min(total, st["vouchers"]["remaining"])
    left = total - take_v
    take_p = min(left, st["plan"]["remaining"]) if st["plan"]["quota"] else 0
    if not take_v and not take_p:
        return 0, 0
    # distribute voucher charge across grants (oldest first)
    remaining = take_v
    with db.db() as conn:
        rows = conn.execute(
            "SELECT id, bytes_total, bytes_used FROM grants WHERE user_id=? AND status='active' "
            "AND (expires_at=0 OR expires_at>?) ORDER BY id ASC", (user["id"], now)).fetchall()
        for r in rows:
            if remaining <= 0:
                break
            room = int(r["bytes_total"] or 0) - int(r["bytes_used"] or 0)
            if room <= 0:
                continue
            piece = min(room, remaining)
            conn.execute("UPDATE grants SET bytes_used=bytes_used+? WHERE id=?", (piece, r["id"]))
            remaining -= piece
        conn.execute(
            "INSERT INTO usage_charges(user_id,task_id,voucher_bytes,plan_bytes,at) "
            "VALUES (?,?,?,?,?)", (user["id"], "", take_v, take_p, now))
    return take_v, take_p


def record_task(user_id: int, task_id: str, voucher_bytes: int, plan_bytes: int) -> None:
    with db.db() as conn:
        conn.execute(
            "UPDATE usage_charges SET task_id=? WHERE id=(SELECT MAX(id) FROM usage_charges "
            "WHERE user_id=? AND task_id='')", (task_id, user_id))
