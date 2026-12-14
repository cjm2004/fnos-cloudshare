"""Domain helpers shared by the HTTP API and worker."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import charges
import db
import grants
import worker
from config import cfg
from security import sealer
from util import human_size

def quota_cycle_text(days: Any) -> str:
    try:
        days = int(days or 0)
    except (TypeError, ValueError):
        days = 0
    if days == -1:
        return "一次性"
    if days == 0:
        return "长期"
    return f"{days} 天"


STATUS_TEXT = {
    "pending": "排队中",
    "resolving": "解析中",
    "transferring": "转存中",
    "downloading": "下载中",
    "ready": "可下载",
    "failed": "失败",
    "canceled": "已取消",
    "expired": "已过期",
    "deleted": "已删除",
    "deleting": "清理中",
}

PROVIDER_TEXT = {
    "quark": "夸克网盘", "baidu": "百度网盘", "webdav": "WebDAV",
    "pan123": "123 云盘", "baidu_fnos": "百度网盘（飞牛 P2P）",
}


def json_field(value: Any, default: Any) -> Any:
    if value in (None, ""):
        return default
    if isinstance(value, (list, dict)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def public_user(user: dict) -> dict[str, Any]:
    return {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "enabled": bool(user["enabled"]),
        "created_at": user["created_at"],
        "last_login_at": user["last_login_at"],
        "allowed_providers": json_field(user["allowed_providers"], []),
        # base values only; the effective (base + plan) numbers come from usage
        "quota_bytes": int(user["quota_bytes"] or 0),
        "quota_days": int(user.get("quota_days") or 0),
        "egress_bytes": int(user.get("egress_bytes") or 0),
        "speed_kbps": int(user["speed_kbps"] or 0),
        "max_tasks": int(user["max_tasks"] or 0),
        "retention_days": int(user["retention_days"] or 0),
        "note": user["note"] or "",
        "email": user.get("email") or "",
        "email_verified": bool(user.get("email_verified")),
        "ui": ui_prefs(user),
        "plan_id": int(user.get("plan_id") or 0),
        "plan_name": user.get("plan_name") or "",
        "plan_quota_bytes": int(user.get("plan_quota_bytes") or 0),
        "balance_cents": int(user.get("balance_cents") or 0),
    }


def _merge_providers(base: list[str], extra: list[str]) -> list[str]:
    out = list(base)
    for item in extra:
        if item not in out:
            out.append(item)
    return out


_PLAN_CACHE: dict[int, tuple[float, dict | None]] = {}
_PLAN_CACHE_TTL = 60.0


def _plan_row(plan_id: int) -> dict | None:
    now = time.time()
    cached = _PLAN_CACHE.get(plan_id)
    if cached and now - cached[0] < _PLAN_CACHE_TTL:
        return cached[1]
    row = None
    try:
        with db.db() as conn:
            found = conn.execute("SELECT * FROM plans WHERE id=?", (plan_id,)).fetchone()
            row = dict(found) if found else None
    except Exception:
        row = None
    _PLAN_CACHE[plan_id] = (now, row)
    return row


def plan_active(user: dict) -> bool:
    expires = int(user.get("plan_expires_at") or 0)
    return bool(user.get("plan_id")) and (expires == 0 or expires > int(time.time()))


def egress_vouchers(user_id: int) -> list[dict[str, Any]]:
    """下载流量券（kind=egress），未过期且已启用。"""
    now = int(time.time())
    with db.db() as conn:
        rows = conn.execute(
            "SELECT * FROM grants WHERE user_id=? AND kind='egress' AND status='active' "
            "AND (expires_at=0 OR expires_at>?) ORDER BY id ASC", (user_id, now)).fetchall()
    out = []
    for r in rows:
        total = int(r["bytes_total"] or 0)
        out.append({"id": r["id"], "title": r["title"] or "下载流量券",
                    "bytes_total": total, "expires_at": int(r["expires_at"] or 0)})
    return out


def egress_state(user: dict, plan_row: dict | None, provider: str | None = None) -> dict[str, Any]:
    """Egress (NAS→user) buckets: 套餐 first, then 个人基础."""
    now = int(time.time())
    base_q = int(user.get("egress_bytes") or 0)
    # 优先用「实际授予的下载额度」（多份购买会叠加），无则回退套餐原值
    plan_q = int(user.get("plan_egress_bytes") or 0) or int((plan_row or {}).get("egress_bytes") or 0)
    if provider and not charges.plan_allows_provider(plan_row, provider):
        # 套餐限定了网盘：其它网盘的下载不占用套餐的下载额度
        plan_q = 0
    active = plan_active(user)
    if not active:
        plan_q = 0
    plan_days = 0
    if plan_q:
        try:
            plan_days = int((plan_row or {}).get("egress_days") or 0)
        except (TypeError, ValueError):
            plan_days = 0
    # window for the plan bucket (-1 = 一次性, 0 = 跟随用户周期)
    if plan_q and plan_days == -1:
        start = int(user.get("plan_started_at") or 0) or now
    elif plan_q and plan_days > 0:
        start = int(user.get("plan_egress_start") or 0) or now
        span = plan_days * 86400
        if now - start >= span:
            start += ((now - start) // span) * span
            try:
                with db.db() as conn:
                    conn.execute("UPDATE users SET plan_egress_start=? WHERE id=?",
                                 (start, user["id"]))
            except Exception:
                pass
    elif plan_q:
        start = db.quota_cycle_start(user)
    else:
        start = 0

    def total_since(ts: int) -> int:
        with db.db() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(bytes),0) FROM download_logs "
                "WHERE user_id=? AND created_at>=?", (user["id"], ts)).fetchone()
        return int(row[0] or 0)

    cycle_start = db.quota_cycle_start(user)
    in_cycle = total_since(cycle_start)
    plan_used = 0
    plan_remaining = 0
    if plan_q:
        plan_used = min(total_since(start), plan_q)
        plan_remaining = max(0, plan_q - plan_used)
    # 配额顺序：套餐 → 下载流量券 → 个人基础
    after_plan = max(0, in_cycle - min(plan_used, in_cycle))
    vlist = egress_vouchers(user["id"])
    v_total = sum(v["bytes_total"] for v in vlist)
    v_left = after_plan
    for v in vlist:
        take = min(v_left, v["bytes_total"])
        v["used_bytes"] = take
        v["remaining_bytes"] = max(0, v["bytes_total"] - take)
        v_left -= take
    v_used = min(after_plan, v_total)
    v_remaining = max(0, v_total - v_used)
    base_used = max(0, after_plan - v_used)
    base_remaining = max(0, base_q - base_used) if base_q else 0
    quota = 0 if base_q == 0 else base_q + plan_q + v_total
    remaining = 0 if base_q == 0 else plan_remaining + v_remaining + base_remaining
    used = plan_used + v_used + base_used
    percent = min(100.0, round(used * 100.0 / quota, 2)) if quota > 0 else 0.0
    return {
        "quota": quota, "used": used, "remaining": remaining, "percent": percent,
        "base_quota": base_q, "base_used": base_used, "base_remaining": base_remaining,
        "plan_quota": plan_q, "plan_used": plan_used, "plan_remaining": plan_remaining,
        "plan_days": plan_days, "window_start": start,
        "voucher_quota": v_total, "voucher_used": v_used,
        "voucher_remaining": v_remaining, "vouchers": vlist,
    }


def effective_limits(user: dict, provider: str | None = None) -> dict[str, Any]:
    """Combine base limits, plan grant and active vouchers.

    Ingress quota is charged 券 → 套餐 → 基础 (see ``charges``).  Speed,
    concurrency, retention and providers take the more permissive side; ``0``
    means unlimited and always wins.
    """
    base_quota = int(user.get("quota_bytes") or 0)
    base_egress = int(user.get("egress_bytes") or 0)
    base_speed = int(user.get("speed_kbps") or 0)
    base_tasks = int(user.get("max_tasks") or 0)
    base_days = int(user.get("retention_days") or 0)
    providers = json_field(user.get("allowed_providers"), [])
    active = plan_active(user)
    plan_row = _plan_row(int(user["plan_id"])) if active else None
    st = charges.state(user, plan_row, provider)
    vouchers = st["vouchers"]["items"]
    voucher_total = st["vouchers"]["total"]
    voucher_used = st["vouchers"]["used"]
    voucher_remaining = st["vouchers"]["remaining"]
    plan_quota = st["plan"]["quota"] if active else 0
    plan_used = st["plan"]["used"] if active else 0
    plan_remaining = st["plan"]["remaining"] if active else 0
    base_used = st["base"]["used"]
    base_remaining = max(0, base_quota - base_used) if base_quota else 0
    p_speed = p_tasks = p_days = p_egress = 0
    p_prov: list[str] = []
    if plan_row:
        p_speed = int(plan_row.get("speed_kbps") or 0)
        p_tasks = int(plan_row.get("max_tasks") or 0)
        p_days = int(plan_row.get("retention_days") or 0)
        p_egress = int(plan_row.get("egress_bytes") or 0)
        p_prov = json_field(plan_row.get("allowed_providers"), [])
    # quota totals
    if base_quota == 0:
        quota = 0
        remaining = 0
    else:
        quota = voucher_total + plan_quota + base_quota
        remaining = voucher_remaining + plan_remaining + base_remaining
    eg = egress_state(user, plan_row, provider)
    egress_quota = eg["quota"]
    egress_remaining = eg["remaining"]
    egress_used = eg["used"]
    p_egress = eg["plan_quota"]
    # speed: unlimited wins, otherwise the fastest available source
    speeds = [x for x in (base_speed, p_speed) if x > 0]
    voucher_speeds = [v["speed_kbps"] for v in vouchers
                      if v["remaining_bytes"] > 0 and v["speed_kbps"]]
    unlimited = base_speed == 0 or (active and p_speed == 0)
    if unlimited:
        speed = 0
    else:
        speed = max(speeds + voucher_speeds) if (speeds or voucher_speeds) else 0
    tasks = 0 if (base_tasks == 0 or (active and p_tasks == 0)) else max(base_tasks, p_tasks)
    days = max(base_days, p_days) if (base_days or p_days) else 0
    providers = _merge_providers(providers, p_prov)
    used = voucher_used + plan_used + base_used
    return {
        "quota_bytes": quota,
        "quota_days": int(user.get("quota_days") or 0),
        "egress_bytes": int(user.get("egress_bytes") or 0),
        "quota_anchor_at": st["base"]["window_start"],
        "base_quota_bytes": base_quota,
        "plan_quota_bytes": plan_quota,
        "plan_quota_days": int(st["plan"]["cycle_days"] or 0),
        "plan_window_start": int(st["plan"]["window_start"] or 0),
        "egress_quota_bytes": egress_quota,
        "egress_used_bytes": egress_used,
        "egress_remaining_bytes": egress_remaining,
        "egress_plan_days": eg["plan_days"],
        "egress_voucher_bytes": eg.get("voucher_quota", 0),
        "egress_voucher_used_bytes": eg.get("voucher_used", 0),
        "egress_voucher_remaining_bytes": eg.get("voucher_remaining", 0),
        "egress_base_used_bytes": eg["base_used"],
        "egress_plan_used_bytes": eg["plan_used"],
        "base_egress_bytes": base_egress,
        "plan_egress_bytes": p_egress if active else 0,
        "voucher_quota_bytes": voucher_total,
        "used_bytes": used,
        "base_used_bytes": base_used,
        "plan_used_bytes": plan_used,
        "voucher_used_bytes": voucher_used,
        "remaining_bytes": remaining,
        "base_remaining_bytes": base_remaining,
        "plan_remaining_bytes": plan_remaining,
        "voucher_remaining_bytes": voucher_remaining,
        "vouchers": vouchers,
        "speed_kbps": speed,
        "base_speed_kbps": base_speed,
        "plan_speed_kbps": p_speed if active else 0,
        "max_tasks": tasks,
        "retention_days": days,
        "allowed_providers": providers,
        "plan_active": active,
    }


def usage_summary(user: dict, provider: str | None = None) -> dict[str, Any]:
    limits = effective_limits(user, provider)
    quota = int(limits["quota_bytes"] or 0)
    used = int(limits["used_bytes"] or 0)
    reserved = db.reserved_bytes(user["id"])
    base_quota = int(limits["base_quota_bytes"] or 0)
    plan_quota = int(limits["plan_quota_bytes"] or 0)
    voucher_total = int(limits["voucher_quota_bytes"] or 0)
    base_used = int(limits["base_used_bytes"] or 0)
    plan_used = int(limits["plan_used_bytes"] or 0)
    voucher_used = int(limits["voucher_used_bytes"] or 0)
    egress_quota = int(limits["egress_quota_bytes"] or 0)
    egress_used = int(limits["egress_used_bytes"] or 0)
    egress_remaining = int(limits["egress_remaining_bytes"] or 0)
    egress_percent = (min(100.0, round(egress_used * 100.0 / egress_quota, 2))
                      if egress_quota > 0 else 0.0)
    remaining = int(limits["remaining_bytes"] or 0) if quota > 0 else 0
    percent = min(100.0, round(used * 100.0 / quota, 2)) if quota > 0 else 0.0
    with db.db() as conn:
        active = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE user_id=? AND status IN "
            "('pending','resolving','transferring','downloading')",
            (user["id"],),
        ).fetchone()[0]
    return {
        "quota_bytes": quota,
        "quota_days": int(user.get("quota_days") or 0),
        "egress_bytes": int(user.get("egress_bytes") or 0),
        "quota_cycle_text": quota_cycle_text(user.get("quota_days")),
        "used_bytes": used,
        "reserved_bytes": reserved,
        "remaining_bytes": remaining,
        "percent": percent,
        "active_tasks": int(active or 0),
        "speed_kbps": int(limits["speed_kbps"] or 0),
        "max_tasks": int(limits["max_tasks"] or 0),
        "retention_days": int(limits["retention_days"] or 0),
        "used_text": human_size(used),
        "quota_text": human_size(quota) if quota else "不限",
        "remaining_text": human_size(remaining) if quota else "不限",
        "base_quota_bytes": base_quota,
        "base_quota_text": human_size(base_quota) if base_quota else "不限",
        "base_used_bytes": base_used,
        "plan_quota_bytes": plan_quota,
        "plan_quota_text": human_size(plan_quota) if plan_quota else "",
        "plan_used_bytes": plan_used,
        "plan_remaining_bytes": int(limits["plan_remaining_bytes"] or 0),
        "plan_quota_days": int(limits["plan_quota_days"] or 0),
        "plan_cycle_text": quota_cycle_text(limits["plan_quota_days"]) if plan_quota else "",
        "voucher_remaining_bytes": int(limits["voucher_remaining_bytes"] or 0),
        "base_egress_bytes": int(limits["base_egress_bytes"] or 0),
        "plan_egress_bytes": int(limits["plan_egress_bytes"] or 0),
        "voucher_quota_bytes": voucher_total,
        "voucher_quota_text": human_size(voucher_total) if voucher_total else "",
        "voucher_used_bytes": voucher_used,
        "voucher_remaining_bytes": max(0, voucher_total - voucher_used) if voucher_total else 0,
        "vouchers": limits["vouchers"],
        "plan_active": bool(limits["plan_active"]),
        "egress_quota_bytes": egress_quota,
        "egress_used_bytes": egress_used,
        "egress_remaining_bytes": egress_remaining,
        "egress_percent": egress_percent,
        "egress_quota_text": human_size(egress_quota) if egress_quota else "不限",
        "egress_used_text": human_size(egress_used),
        "egress_remaining_text": human_size(egress_remaining) if egress_quota else "不限",
        "egress_plan_days": int(limits["egress_plan_days"] or 0),
        "egress_plan_quota_bytes": int(limits["plan_egress_bytes"] or 0),
        "egress_plan_used_bytes": int(limits["egress_plan_used_bytes"] or 0),
        "egress_base_used_bytes": int(limits["egress_base_used_bytes"] or 0),
        "base_egress_bytes": int(limits["base_egress_bytes"] or 0),
        "plan_egress_bytes": int(limits["plan_egress_bytes"] or 0),
        "egress_voucher_bytes": int(limits.get("egress_voucher_bytes") or 0),
        "egress_voucher_used_bytes": int(limits.get("egress_voucher_used_bytes") or 0),
        "egress_voucher_remaining_bytes": int(limits.get("egress_voucher_remaining_bytes") or 0),
        "egress_voucher_text": (human_size(int(limits.get("egress_voucher_bytes") or 0))
                               if limits.get("egress_voucher_bytes") else ""),
    }


def task_json(task: dict, include_files: bool = False, admin: bool = False) -> dict[str, Any]:
    total = int(task["total_bytes"] or 0)
    done = int(task["downloaded_bytes"] or 0)
    progress = min(100.0, round(done * 100.0 / total, 1)) if total else 0.0
    out = {
        "id": task["id"],
        "user_id": task["user_id"],
        "provider": task["provider"],
        "provider_label": PROVIDER_TEXT.get(task["provider"], task["provider"]),
        "title": task["title"] or "未命名任务",
        "status": task["status"],
        "status_text": STATUS_TEXT.get(task["status"], task["status"]),
        "message": task["message"] or "",
        "total_bytes": total,
        "downloaded_bytes": done,
        "speed_bps": int(task["speed_bps"] or 0) if task["status"] == "downloading" else 0,
        "file_count": int(task["file_count"] or 0),
        "progress": progress,
        "error": task["error"] or "",
        "error_code": task["error_code"] or "",
        "created_at": task["created_at"],
        "updated_at": task["updated_at"],
        "started_at": task["started_at"],
        "ready_at": task["ready_at"],
        "expires_at": task["expires_at"],
    }
    if admin:
        with db.db() as conn:
            row = conn.execute("SELECT username FROM users WHERE id=?", (task["user_id"],)).fetchone()
        out["username"] = row["username"] if row else ""
    if include_files:
        out["files"] = [
            {
                "id": f["id"],
                "relpath": f["relpath"],
                "name": f["relpath"].rsplit("/", 1)[-1],
                "size": int(f["size"] or 0),
                "mime": f["mime"],
                "status": f["status"],
                "downloaded": int(f["downloaded"] or 0),
            }
            for f in db.files_for_task(task["id"])
        ]
    return out


def account_json(account: dict, reveal: bool = False) -> dict[str, Any]:
    details = json_field(account["details"], {})
    summary = ""
    editable: dict[str, Any] = {}
    try:
        raw = decrypt_config(account)
        if account["type"] == "webdav":
            summary = str(raw.get("url") or "")
            editable = {
                "url": raw.get("url") or "",
                "username": raw.get("username") or "",
                "root": raw.get("root") or "",
                "has_password": bool(raw.get("password")),
            }
        elif account["type"] == "pan123":
            summary = str(raw.get("username") or "")
            editable = {
                "username": raw.get("username") or "",
                "has_password": bool(raw.get("password")),
            }
        elif account["type"] == "baidu_fnos":
            summary = "飞牛官方百度网盘 P2P 登录态"
            editable = {
                "fnos_url": raw.get("fnos_url") or "http://127.0.0.1:1000",
                "fnos_download_dir": raw.get("fnos_download_dir") or "/vol1/1000/下载/暂存",
                "has_cookie": bool(raw.get("fnos_cookie")),
            }
        else:
            summary = "已保存 Cookie" if raw else "未配置"
            editable = {"has_cookie": bool(raw)}
    except Exception:
        pass
    return {
        "id": account["id"],
        "type": account["type"],
        "type_label": PROVIDER_TEXT.get(account["type"], account["type"]),
        "name": account["name"],
        "enabled": bool(account["enabled"]),
        "status": account["status"],
        "status_msg": account["status_msg"] or "",
        "details": details,
        "summary": summary,
        "editable": editable,
        "created_at": account["created_at"],
        "last_check_at": account["last_check_at"],
    }


def decrypt_config(account: dict) -> dict[str, Any]:
    try:
        raw = sealer().open(account["config"])
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return {}


def encrypt_config(config: dict[str, Any]) -> str:
    return sealer().seal(json.dumps(config, ensure_ascii=False).encode("utf-8"))


NAV_ROUTES = ("dashboard", "files", "messages", "account", "plans", "orders",
              "wallet", "grants", "checkin", "lottery")
DEFAULT_NAV = ["dashboard", "plans", "files", "account"]


def ui_prefs(user: dict) -> dict[str, Any]:
    """用户界面偏好：底部导航项（3~6 个）与玻璃特效开关。"""
    raw = user.get("ui_prefs") if hasattr(user, "get") else None
    data: dict[str, Any] = {}
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                data = parsed
        except Exception:
            data = {}
    nav = data.get("nav")
    if not isinstance(nav, list):
        nav = list(DEFAULT_NAV)
    nav = [str(x) for x in nav if str(x) in NAV_ROUTES]
    # 去重并保证数量在 3~6 之间
    seen: list[str] = []
    for r in nav:
        if r not in seen:
            seen.append(r)
    nav = seen[:6]
    if len(nav) < 3:
        for r in DEFAULT_NAV + list(NAV_ROUTES):
            if r not in nav and len(nav) < 3:
                nav.append(r)
    glass = data.get("glass")
    return {"nav": nav, "glass": True if glass is None else bool(glass)}


def save_ui_prefs(user_id: int, prefs: dict[str, Any]) -> dict[str, Any]:
    nav = prefs.get("nav")
    if isinstance(nav, list):
        clean = [str(x) for x in nav if str(x) in NAV_ROUTES]
        dedup: list[str] = []
        for r in clean:
            if r not in dedup:
                dedup.append(r)
        nav = dedup[:6]
    else:
        nav = list(DEFAULT_NAV)
    if len(nav) < 3:
        raise ValueError("底栏至少选择 3 项")
    glass = prefs.get("glass")
    payload = {"nav": nav, "glass": True if glass is None else bool(glass)}
    with db.db() as conn:
        conn.execute("UPDATE users SET ui_prefs=? WHERE id=?",
                     (json.dumps(payload, ensure_ascii=False), user_id))
    return payload


def user_providers(user: dict) -> list[str]:
    allowed = effective_limits(user)["allowed_providers"] or json_field(user["allowed_providers"], [])
    return [p for p in allowed if p in ("quark", "baidu", "webdav", "pan123", "baidu_fnos")]


def webdav_accounts_for(user: dict) -> list[dict[str, Any]]:
    if "webdav" not in user_providers(user):
        return []
    return [
        {"id": a["id"], "name": a["name"], "status": a["status"],
         "details": json_field(a["details"], {})}
        for a in db.list_accounts("webdav", enabled_only=True)
    ]


def available_providers(user: dict) -> list[str]:
    """Providers the user may use *and* that have an enabled account."""
    allowed = user_providers(user)
    active = {a["type"] for a in db.list_accounts(enabled_only=True)}
    return [p for p in allowed if p in active]


class _Throttle:
    def __init__(self):
        self._lock = threading.Lock()
        self._next: dict[int, float] = {}

    def wait(self, user_id: int, kbps: int, nbytes: int) -> None:
        if kbps <= 0 or nbytes <= 0:
            return
        duration = nbytes / (kbps * 1024.0)
        with self._lock:
            now = time.monotonic()
            start = max(now, self._next.get(user_id, 0.0))
            self._next[user_id] = start + duration
        delay = start - time.monotonic()
        if delay > 0:
            time.sleep(delay)


THROTTLE = _Throttle()


def effective_speed(user: dict, provider: str | None = None) -> int:
    """User speed (base vs plan, faster wins) further capped by the global cap.

    套餐限定了网盘时，只有该网盘的下载才享受套餐速度。
    """
    speeds = [int(effective_limits(user, provider)["speed_kbps"] or 0),
              int(db.get_setting("global_speed_kbps", 0) or 0)]
    speeds = [s for s in speeds if s > 0]
    return min(speeds) if speeds else 0


def task_files(task: dict) -> list[dict[str, Any]]:
    root = Path(task["storage_path"]) if task["storage_path"] else cfg().storage_root / "tasks" / task["id"]
    out = []
    for f in db.files_for_task(task["id"]):
        path = root / f["relpath"]
        out.append({**f, "path": path})
    return out
