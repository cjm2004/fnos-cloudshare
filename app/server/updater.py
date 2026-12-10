"""Client for the local fnOS 应用更新管理器 (fnos-update-manager).

The updater only serves update metadata.  This module checks it, and asks the
updater's authenticated local installer endpoint to upgrade the FPK in place
(appcenter-cli install-fpk, no uninstall) and restart it.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import db

log = logging.getLogger("cloudshare.updater")

APP_KEY = "cloudshare"
DEFAULT_MANAGER = os.environ.get("CS_UPDATE_MANAGER_URL", "http://127.0.0.1:18080").rstrip("/")
TOKEN_FILE = "/vol1/@appdata/fnos-update-manager/.cloudshare_install_token"
CHECK_INTERVAL = 6 * 3600
_CACHE_TTL = 120
_STARTED = False
_LOCK = threading.RLock()
_INSTALLING = False
_CACHE: dict[str, Any] = {"at": 0.0, "value": None}


def current_version() -> str:
    for candidate in (
        os.environ.get("CS_VERSION"),
        "/var/apps/cloudshare/manifest",
        str(Path(__file__).resolve().parent.parent.parent / "manifest"),
    ):
        if not candidate:
            continue
        try:
            text = Path(candidate).read_text(encoding="utf-8", errors="replace")
            match = re.search(r"^\s*version\s*=\s*(\S+)", text, re.M)
            if match:
                return match.group(1).strip()
        except OSError:
            pass
    return "0.0.0"


def _get_json(url: str, timeout: int = 12) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": "CloudShare-Updater"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read(2 * 1024 * 1024).decode("utf-8", "replace"))


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str],
               timeout: int = 600) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": "CloudShare-Updater", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read(1024 * 1024).decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        raw = exc.read(4096).decode("utf-8", "replace")
        try:
            data = json.loads(raw)
            raise RuntimeError(str(data.get("error") or data.get("message") or raw)) from exc
        except ValueError:
            raise RuntimeError(raw or f"HTTP {exc.code}") from exc


def _manager_url(path: str) -> str:
    return DEFAULT_MANAGER + path


def check(force: bool = False) -> dict[str, Any]:
    with _LOCK:
        if not force and _CACHE["value"] is not None and time.time() - _CACHE["at"] < _CACHE_TTL:
            return dict(_CACHE["value"])
    current = current_version()
    result: dict[str, Any] = {
        "current_version": current,
        "latest_version": "",
        "update_available": False,
        "update_mode": "none",
        "release_notes": "",
        "requires_restart": False,
        "auto_update": bool(db.get_setting("auto_update", True)),
        "installing": _INSTALLING,
        "error": "",
        "checked_at": int(time.time()),
    }
    try:
        query = urllib.parse.urlencode({"app_key": APP_KEY, "current_version": current,
                                        "channel": "stable"})
        data = _get_json(_manager_url("/api/check-update?" + query))
        result["latest_version"] = str(data.get("version") or "")
        result["update_available"] = bool(data.get("update_available"))
        result["update_mode"] = str(data.get("update_mode") or "none")
        result["release_notes"] = str(data.get("release_notes") or "")[:2000]
        result["requires_restart"] = bool(data.get("requires_restart"))
        result["manager"] = True
    except Exception as exc:
        result["error"] = str(exc)
        result["manager"] = False
    with _LOCK:
        _CACHE["at"] = time.time()
        _CACHE["value"] = dict(result)
    return result


def install() -> dict[str, Any]:
    global _INSTALLING
    with _LOCK:
        if _INSTALLING:
            return {"ok": False, "error": "正在更新，请稍候"}
        _INSTALLING = True
    try:
        try:
            token = Path(TOKEN_FILE).read_text(encoding="ascii").strip()
        except OSError as exc:
            raise RuntimeError(
                "无法读取应用更新器的安装令牌。请确认已安装「应用更新管理器」，"
                "并在 upgrade 后重新应用 updater-integration 补丁。") from exc
        if not token:
            raise RuntimeError("应用更新器的安装令牌为空")
        result = _post_json(_manager_url("/api/install-cloudshare"),
                            {"app_key": APP_KEY},
                            {"X-Cloudshare-Token": token})
        log.info("update install requested: %s", result.get("version") or "")
        return {"ok": True, "version": str(result.get("version") or ""),
                "restart": bool(result.get("restart", True))}
    except Exception as exc:
        message = str(exc)
        if "404" in message or "接口不存在" in message:
            message = ("应用更新管理器缺少 cloudshare 安装接口（可能被升级覆盖）。"
                       "请在 /文件/项目/fpk/cloudshare/updater-integration 重新应用补丁，"
                       "或手动安装最新 FPK。")
        log.warning("update install failed: %s", message)
        return {"ok": False, "error": message}
    finally:
        with _LOCK:
            _INSTALLING = False
            _CACHE["at"] = 0.0


def status() -> dict[str, Any]:
    result = check(force=False)
    result["installing"] = _INSTALLING
    return result


def _auto_loop() -> None:
    # Let the HTTP server finish starting before the first check.
    time.sleep(15)
    while True:
        try:
            info = check(force=True)
            if info.get("update_available") and db.get_setting("auto_update", True):
                install()
        except Exception:
            log.exception("update loop failed")
        time.sleep(CHECK_INTERVAL)


def start() -> None:
    global _STARTED
    with _LOCK:
        if _STARTED:
            return
        _STARTED = True
    threading.Thread(target=_auto_loop, name="auto-update", daemon=True).start()
