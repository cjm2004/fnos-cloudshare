"""Per-public-IP and per-key rate limits backed by SQLite.

Counters are stored as events so they survive restarts, and old rows are
pruned on every check.
"""
from __future__ import annotations

import ipaddress
import time
from typing import Any

import db
from util import is_private_addr


def public_ip(ip: str, forwarded: str = "") -> str:
    """Best-effort public client IP.

    When the direct peer is private (reverse proxy / LAN), fall back to the
    first public address in X-Forwarded-For so limits still apply per client.
    """
    candidate = str(ip or "").strip()
    if candidate.startswith("::ffff:"):
        candidate = candidate[7:]
    if candidate and not is_private_addr(candidate):
        return candidate
    for part in str(forwarded or "").split(","):
        item = part.strip()
        if not item:
            continue
        if item.startswith("::ffff:"):
            item = item[7:]
        try:
            ipaddress.ip_address(item)
        except ValueError:
            continue
        if not is_private_addr(item):
            return item
    return candidate


def allow(scope: str, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
    """Record an event for ``key``; return (allowed, retry_after_seconds)."""
    if limit <= 0:
        return True, 0
    now = int(time.time())
    since = now - max(1, int(window_seconds))
    with db.db() as conn:
        conn.execute("DELETE FROM rate_events WHERE at<?", (since - 86400,))
        count = int(conn.execute(
            "SELECT COUNT(*) FROM rate_events WHERE scope=? AND key=? AND at>=?",
            (scope, key, since)).fetchone()[0] or 0)
        if count >= limit:
            oldest = conn.execute(
                "SELECT at FROM rate_events WHERE scope=? AND key=? AND at>=? "
                "ORDER BY at ASC LIMIT 1", (scope, key, since)).fetchone()
            retry = max(1, int(window_seconds) - (now - int(oldest["at"]))) if oldest else 60
            return False, retry
        conn.execute("INSERT INTO rate_events(scope,key,at) VALUES (?,?,?)",
                     (scope, key, now))
    return True, 0


def record(scope: str, key: str) -> None:
    """Record an event without enforcing a limit."""
    with db.db() as conn:
        conn.execute("INSERT INTO rate_events(scope,key,at) VALUES (?,?,?)",
                     (scope, key, int(time.time())))


def block(scope: str, key: str, window_seconds: int) -> int:
    """Return how many seconds until ``key`` may act again (0 = allowed now)."""
    now = int(time.time())
    since = now - max(1, int(window_seconds))
    with db.db() as conn:
        row = conn.execute(
            "SELECT at FROM rate_events WHERE scope=? AND key=? AND at>=? "
            "ORDER BY at DESC LIMIT 1", (scope, key, since)).fetchone()
    if not row:
        return 0
    return max(0, int(window_seconds) - (now - int(row["at"])))


def count(scope: str, key: str, window_seconds: int) -> int:
    now = int(time.time())
    with db.db() as conn:
        return int(conn.execute(
            "SELECT COUNT(*) FROM rate_events WHERE scope=? AND key=? AND at>=?",
            (scope, key, now - max(1, int(window_seconds)))).fetchone()[0] or 0)


def cleanup(days: int = 2) -> None:
    with db.db() as conn:
        conn.execute("DELETE FROM rate_events WHERE at<?", (int(time.time()) - days * 86400,))
