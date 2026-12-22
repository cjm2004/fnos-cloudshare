"""User agreement / privacy policy documents and acceptance tracking."""
from __future__ import annotations

import time
from typing import Any

import db


def documents(settings: dict[str, Any] | None = None) -> dict[str, Any]:
    settings = settings or db.all_settings()
    return {
        "enabled": bool(settings.get("legal_enabled", True)),
        "version": int(settings.get("legal_version") or 1),
        "terms": {
            "title": str(settings.get("legal_terms_title") or "用户协议"),
            "body": str(settings.get("legal_terms_body") or ""),
        },
        "privacy": {
            "title": str(settings.get("legal_privacy_title") or "隐私政策"),
            "body": str(settings.get("legal_privacy_body") or ""),
        },
    }


def accepted(user_id: int, version: int) -> bool:
    with db.db() as conn:
        row = conn.execute(
            "SELECT 1 FROM legal_acceptances WHERE user_id=? AND version=? LIMIT 1",
            (user_id, version)).fetchone()
    return row is not None


def status(user: dict, settings: dict[str, Any] | None = None) -> dict[str, Any]:
    docs = documents(settings)
    docs["accepted"] = (not docs["enabled"]) or accepted(user["id"], docs["version"])
    return docs


def accept(user_id: int, version: int, ip: str = "") -> None:
    if accepted(user_id, version):
        return
    with db.db() as conn:
        conn.execute(
            "INSERT INTO legal_acceptances(user_id,version,at) VALUES (?,?,?)",
            (user_id, int(version), int(time.time())))
    db.audit("legal.accept", f"v{version}", actor_id=user_id, actor_name="", ip=ip)


def save(body: dict[str, Any]) -> dict[str, Any]:
    """Persist edited documents. Bumping the text bumps the version."""
    fields = {
        "legal_terms_title": str(body.get("terms_title") or "").strip()[:60],
        "legal_terms_body": str(body.get("terms_body") or "")[:20000],
        "legal_privacy_title": str(body.get("privacy_title") or "").strip()[:60],
        "legal_privacy_body": str(body.get("privacy_body") or "")[:20000],
    }
    with db.db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        settings = db.all_settings(conn)
        for key, value in fields.items():
            if value:
                db.set_setting(key, value, conn)
        if "enabled" in body:
            db.set_setting("legal_enabled", bool(body["enabled"]), conn)
        changed = any(value and value != str(settings.get(key) or "") for key, value in fields.items())
        if body.get("bump_version") or changed:
            db.set_setting("legal_version", int(settings.get("legal_version") or 1) + 1, conn)
        result = documents(db.all_settings(conn))
        conn.commit()
    return result
