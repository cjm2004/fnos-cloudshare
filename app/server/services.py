"""Domain helpers shared by the HTTP API and worker."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import db
import worker
from config import cfg
from security import sealer
from util import human_size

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
        "quota_bytes": int(user["quota_bytes"] or 0),
        "quota_period": user["quota_period"] or "month",
        "speed_kbps": int(user["speed_kbps"] or 0),
        "max_tasks": int(user["max_tasks"] or 0),
        "retention_days": int(user["retention_days"] or 0),
        "note": user["note"] or "",
    }


def usage_summary(user: dict) -> dict[str, Any]:
    quota = int(user["quota_bytes"] or 0)
    used = db.usage_bytes(user["id"], user["quota_period"] or "month")
    reserved = db.reserved_bytes(user["id"])
    remaining = max(0, quota - used) if quota > 0 else 0
    percent = min(100.0, round(used * 100.0 / quota, 2)) if quota > 0 else 0.0
    with db.db() as conn:
        active = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE user_id=? AND status IN "
            "('pending','resolving','transferring','downloading')",
            (user["id"],),
        ).fetchone()[0]
    return {
        "quota_bytes": quota,
        "quota_period": user["quota_period"] or "month",
        "used_bytes": used,
        "reserved_bytes": reserved,
        "remaining_bytes": remaining,
        "percent": percent,
        "active_tasks": int(active or 0),
        "speed_kbps": int(user["speed_kbps"] or 0),
        "max_tasks": int(user["max_tasks"] or 0),
        "used_text": human_size(used),
        "quota_text": human_size(quota) if quota else "不限",
        "remaining_text": human_size(remaining) if quota else "不限",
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


def user_providers(user: dict) -> list[str]:
    allowed = json_field(user["allowed_providers"], [])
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


def effective_speed(user: dict) -> int:
    speeds = [int(user["speed_kbps"] or 0), int(db.get_setting("global_speed_kbps", 0) or 0)]
    speeds = [s for s in speeds if s > 0]
    return min(speeds) if speeds else 0


def task_files(task: dict) -> list[dict[str, Any]]:
    root = Path(task["storage_path"]) if task["storage_path"] else cfg().storage_root / "tasks" / task["id"]
    out = []
    for f in db.files_for_task(task["id"]):
        path = root / f["relpath"]
        out.append({**f, "path": path})
    return out
