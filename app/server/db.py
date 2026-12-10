"""SQLite storage for CloudShare.

Every thread opens its own connection; WAL keeps concurrent readers cheap.
"""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from config import cfg

SCHEMA_VERSION = 1

DEFAULT_SETTINGS: dict[str, Any] = {
    "site_name": "云盘共享",
    "announcement": "",
    "register_mode": "invite",  # closed | invite | open
    "default_quota_bytes": 0,
    "default_quota_period": "month",  # day | month | total
    "default_speed_kbps": 0,
    "default_max_tasks": 2,
    "default_retention_days": 7,
    "storage_root": "",
    "max_storage_bytes": 0,
    "global_speed_kbps": 0,
    "worker_concurrency": 2,
    "allow_user_delete": True,
    "max_task_bytes": 0,
    "auto_update": True,
    # ---- plans & payments ----
    "plans_enabled": False,
    "pay_currency": "CNY",
    "pay_manual_enabled": True,
    "pay_manual_note": "扫码转账后，把订单号或付款截图发给管理员，管理员确认后自动开通。",
    "pay_qr_wechat": "",
    "pay_qr_alipay": "",
    "pay_alipay_enabled": False,
    "pay_alipay_app_id": "",
    "pay_alipay_gateway": "https://openapi.alipay.com/gateway.do",
    "pay_alipay_private_key": "",
    "pay_alipay_public_key": "",
    "pay_alipay_mode": "page",
    "pay_wxpay_enabled": False,
    "pay_wxpay_app_id": "",
    "pay_wxpay_mch_id": "",
    "pay_wxpay_api_key": "",
    "pay_notify_base": "",
    "plan_default_days": 30,
    # ---- email login ----
    "email_login_enabled": False,
    "smtp_host": "",
    "smtp_port": 465,
    "smtp_security": "ssl",          # ssl | starttls | none
    "smtp_user": "",
    "smtp_password": "",
    "smtp_from": "",
    "smtp_from_name": "云盘共享",
    "email_use_default_whitelist": True,
    "email_domain_whitelist": "",
    "email_code_ttl": 300,
    "email_send_interval": 60,
    "email_hour_limit": 5,
    # ---- per-IP limits ----
    "limit_ip_downloads": 300,
    "limit_ip_submits": 30,
    "limit_ip_emails": 10,
    "limit_window_minutes": 60,
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at INTEGER NOT NULL,
    last_login_at INTEGER,
    allowed_providers TEXT NOT NULL DEFAULT '["quark","baidu","webdav","pan123","baidu_fnos"]',
    quota_bytes INTEGER NOT NULL DEFAULT 0,
    quota_period TEXT NOT NULL DEFAULT 'month',
    speed_kbps INTEGER NOT NULL DEFAULT 0,
    max_tasks INTEGER NOT NULL DEFAULT 2,
    retention_days INTEGER NOT NULL DEFAULT 7,
    note TEXT NOT NULL DEFAULT '',
    plan_id INTEGER NOT NULL DEFAULT 0,
    plan_name TEXT NOT NULL DEFAULT '',
    plan_started_at INTEGER NOT NULL DEFAULT 0,
    plan_expires_at INTEGER NOT NULL DEFAULT 0,
    plan_previous TEXT NOT NULL DEFAULT '{}',
    plan_quota_bytes INTEGER NOT NULL DEFAULT 0,
    email TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    last_seen_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    ip TEXT NOT NULL DEFAULT '',
    ua TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

CREATE TABLE IF NOT EXISTS cloud_accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL,
    name TEXT NOT NULL,
    config TEXT NOT NULL DEFAULT '{}',
    enabled INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'unknown',
    status_msg TEXT NOT NULL DEFAULT '',
    details TEXT NOT NULL DEFAULT '{}',
    created_at INTEGER NOT NULL,
    last_check_at INTEGER
);

CREATE TABLE IF NOT EXISTS invites (
    code TEXT PRIMARY KEY,
    created_by INTEGER,
    max_uses INTEGER NOT NULL DEFAULT 1,
    used INTEGER NOT NULL DEFAULT 0,
    expires_at INTEGER,
    enabled INTEGER NOT NULL DEFAULT 1,
    config TEXT NOT NULL DEFAULT '{}',
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    account_id INTEGER,
    provider TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    passcode TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    message TEXT NOT NULL DEFAULT '',
    total_bytes INTEGER NOT NULL DEFAULT 0,
    downloaded_bytes INTEGER NOT NULL DEFAULT 0,
    speed_bps INTEGER NOT NULL DEFAULT 0,
    file_count INTEGER NOT NULL DEFAULT 0,
    error TEXT NOT NULL DEFAULT '',
    error_code TEXT NOT NULL DEFAULT '',
    storage_path TEXT NOT NULL DEFAULT '',
    remote_tmp TEXT NOT NULL DEFAULT '',
    remote_meta TEXT NOT NULL DEFAULT '{}',
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    started_at INTEGER,
    ready_at INTEGER,
    expires_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_tasks_user ON tasks(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);

CREATE TABLE IF NOT EXISTS files (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    relpath TEXT NOT NULL,
    size INTEGER NOT NULL DEFAULT 0,
    mime TEXT NOT NULL DEFAULT 'application/octet-stream',
    remote_path TEXT NOT NULL DEFAULT '',
    file_id TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    downloaded INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_files_task ON files(task_id);

CREATE TABLE IF NOT EXISTS usage_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    task_id TEXT NOT NULL UNIQUE,
    bytes INTEGER NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_usage_user ON usage_ledger(user_id, created_at);

CREATE TABLE IF NOT EXISTS download_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    task_id TEXT NOT NULL,
    file_id TEXT NOT NULL DEFAULT '',
    bytes INTEGER NOT NULL DEFAULT 0,
    ip TEXT NOT NULL DEFAULT '',
    ua TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL,
    completed INTEGER NOT NULL DEFAULT 0,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    speed_bps INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at INTEGER NOT NULL,
    level TEXT NOT NULL DEFAULT 'info',
    actor_id INTEGER,
    actor_name TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    ip TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_audit_at ON audit_logs(at DESC);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    subtitle TEXT NOT NULL DEFAULT '',
    price_cents INTEGER NOT NULL DEFAULT 0,
    duration_days INTEGER NOT NULL DEFAULT 30,
    quota_bytes INTEGER NOT NULL DEFAULT 0,
    speed_kbps INTEGER NOT NULL DEFAULT 0,
    max_tasks INTEGER NOT NULL DEFAULT 0,
    retention_days INTEGER NOT NULL DEFAULT 7,
    allowed_providers TEXT NOT NULL DEFAULT '[]',
    features TEXT NOT NULL DEFAULT '[]',
    badge TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 1,
    sort INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL,
    plan_id INTEGER NOT NULL,
    plan_name TEXT NOT NULL DEFAULT '',
    amount_cents INTEGER NOT NULL DEFAULT 0,
    channel TEXT NOT NULL DEFAULT 'manual',
    status TEXT NOT NULL DEFAULT 'pending',
    trade_no TEXT NOT NULL DEFAULT '',
    code_url TEXT NOT NULL DEFAULT '',
    pay_url TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL DEFAULT 0,
    paid_at INTEGER NOT NULL DEFAULT 0,
    expires_at INTEGER NOT NULL DEFAULT 0,
    raw TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status, created_at DESC);

CREATE TABLE IF NOT EXISTS user_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    plan_id INTEGER NOT NULL DEFAULT 0,
    order_no TEXT NOT NULL DEFAULT '',
    plan_name TEXT NOT NULL DEFAULT '',
    started_at INTEGER NOT NULL DEFAULT 0,
    expires_at INTEGER NOT NULL DEFAULT 0,
    snapshot TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'active'
);
CREATE INDEX IF NOT EXISTS idx_user_plans_user ON user_plans(user_id, id DESC);

CREATE TABLE IF NOT EXISTS email_codes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL,
    code_hash TEXT NOT NULL,
    purpose TEXT NOT NULL DEFAULT 'login',
    ip TEXT NOT NULL DEFAULT '',
    attempts INTEGER NOT NULL DEFAULT 0,
    used INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL DEFAULT 0,
    expires_at INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_email_codes_email ON email_codes(email, created_at DESC);

CREATE TABLE IF NOT EXISTS rate_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scope TEXT NOT NULL,
    key TEXT NOT NULL,
    at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rate_events ON rate_events(scope, key, at);

CREATE TABLE IF NOT EXISTS grants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    kind TEXT NOT NULL DEFAULT 'quota',
    title TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    bytes_total INTEGER NOT NULL DEFAULT 0,
    speed_kbps INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    expires_at INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL DEFAULT 0,
    activated_at INTEGER NOT NULL DEFAULT 0,
    created_by INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_grants_user ON grants(user_id, status, id);

CREATE TABLE IF NOT EXISTS announcements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 1,
    require_seconds INTEGER NOT NULL DEFAULT 0,
    hide_days INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS announcement_dismissals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    announcement_id INTEGER NOT NULL,
    at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ann_dismiss ON announcement_dismissals(user_id, announcement_id);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(cfg().db_path), timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def db():
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


def init(admin_username: str | None = None, admin_hash: str | None = None) -> None:
    Path(cfg().db_path).parent.mkdir(parents=True, exist_ok=True)
    with db() as conn:
        conn.executescript(SCHEMA)
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        # Lightweight compatible migrations for existing installations.
        user_cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)")}
        for name, ddl in (
            ("plan_id", "INTEGER NOT NULL DEFAULT 0"),
            ("plan_name", "TEXT NOT NULL DEFAULT ''"),
            ("plan_started_at", "INTEGER NOT NULL DEFAULT 0"),
            ("plan_expires_at", "INTEGER NOT NULL DEFAULT 0"),
            ("plan_previous", "TEXT NOT NULL DEFAULT '{}'"),
            ("plan_quota_bytes", "INTEGER NOT NULL DEFAULT 0"),
        ):
            if name not in user_cols:
                conn.execute(f"ALTER TABLE users ADD COLUMN {name} {ddl}")
        dl_cols = {r["name"] for r in conn.execute("PRAGMA table_info(download_logs)")}
        if "duration_ms" not in dl_cols:
            conn.execute("ALTER TABLE download_logs ADD COLUMN duration_ms INTEGER NOT NULL DEFAULT 0")
        if "speed_bps" not in dl_cols:
            conn.execute("ALTER TABLE download_logs ADD COLUMN speed_bps INTEGER NOT NULL DEFAULT 0")
        # New providers are enabled for existing administrators, while
        # ordinary users keep their current restrictions until an admin
        # explicitly grants the provider.
        try:
            for row in conn.execute("SELECT id, allowed_providers FROM users WHERE role='admin'"):
                allowed = json.loads(row["allowed_providers"] or "[]")
                changed = False
                for provider in ("pan123", "baidu_fnos"):
                    if provider not in allowed:
                        allowed.append(provider)
                        changed = True
                if changed:
                    conn.execute("UPDATE users SET allowed_providers=? WHERE id=?",
                                 (json.dumps(allowed, ensure_ascii=False), row["id"]))
        except (ValueError, TypeError, sqlite3.Error):
            pass
        if "email" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN email TEXT NOT NULL DEFAULT ''")
        try:
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email "
                         "ON users(email) WHERE email<>''")
        except sqlite3.Error:
            pass
        if version < SCHEMA_VERSION:
            conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
                (key, json.dumps(value, ensure_ascii=False)),
            )
        if admin_username and admin_hash:
            exists = conn.execute("SELECT id FROM users LIMIT 1").fetchone()
            if not exists:
                now = int(time.time())
                conn.execute(
                    "INSERT INTO users(username,password_hash,role,created_at,allowed_providers,"
                    "quota_bytes,quota_period,speed_kbps,max_tasks,retention_days,note) "
                    "VALUES (?,?,'admin',?,'[\"quark\",\"baidu\",\"webdav\",\"pan123\",\"baidu_fnos\"]',0,'total',0,0,0,'')",
                    (admin_username, admin_hash, now),
                )


def has_admin() -> bool:
    with db() as conn:
        row = conn.execute("SELECT id FROM users WHERE role='admin' LIMIT 1").fetchone()
        return row is not None


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def get_setting(key: str, default: Any = None) -> Any:
    with db() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    if row is None:
        return DEFAULT_SETTINGS.get(key, default)
    try:
        return json.loads(row["value"])
    except (TypeError, ValueError):
        return row["value"]


def set_setting(key: str, value: Any) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO settings(key,value) VALUES (?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value, ensure_ascii=False)),
        )


def all_settings() -> dict[str, Any]:
    out = dict(DEFAULT_SETTINGS)
    with db() as conn:
        for row in conn.execute("SELECT key,value FROM settings"):
            try:
                out[row["key"]] = json.loads(row["value"])
            except (TypeError, ValueError):
                out[row["key"]] = row["value"]
    return out


def audit(action: str, detail: str = "", actor_id: int | None = None,
          actor_name: str = "", level: str = "info", ip: str = "") -> None:
    try:
        with db() as conn:
            conn.execute(
                "INSERT INTO audit_logs(at,level,actor_id,actor_name,action,detail,ip) "
                "VALUES (?,?,?,?,?,?,?)",
                (int(time.time()), level, actor_id, actor_name, action, detail[:2000], ip),
            )
    except sqlite3.Error:
        pass


def period_start(period: str, now: int | None = None) -> int:
    """Start of the current local day / month / all time."""
    now = int(now or time.time())
    dt = datetime.fromtimestamp(now)
    if period == "day":
        start = dt.replace(hour=0, minute=0, second=0, microsecond=0)
        return int(start.timestamp())
    if period == "month":
        start = dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return int(start.timestamp())
    return 0


def usage_bytes(user_id: int, period: str) -> int:
    start = period_start(period)
    with db() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(bytes),0) AS s FROM usage_ledger "
            "WHERE user_id=? AND created_at>=?",
            (user_id, start),
        ).fetchone()
        return int(row["s"] or 0)


def reserved_bytes(user_id: int) -> int:
    with db() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(CASE WHEN total_bytes>0 THEN total_bytes ELSE 0 END),0) AS s "
            "FROM tasks WHERE user_id=? AND status IN "
            "('pending','resolving','transferring','downloading')",
            (user_id,),
        ).fetchone()
        return int(row["s"] or 0)


def tasks_for_user(user_id: int, limit: int = 100, offset: int = 0) -> list[dict]:
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM tasks WHERE user_id=? AND status!='deleted' "
            "ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (user_id, limit, offset),
        ).fetchall()
        return [dict(r) for r in rows]


def task_by_id(task_id: str) -> dict | None:
    with db() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        return dict(row) if row else None


def files_for_task(task_id: str) -> list[dict]:
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM files WHERE task_id=? ORDER BY relpath", (task_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def file_by_id(file_id: str) -> dict | None:
    with db() as conn:
        row = conn.execute("SELECT * FROM files WHERE id=?", (file_id,)).fetchone()
        return dict(row) if row else None


def update_task(task_id: str, **fields: Any) -> None:
    if not fields:
        return
    fields["updated_at"] = int(time.time())
    cols = ", ".join(f"{k}=?" for k in fields)
    vals = list(fields.values()) + [task_id]
    with db() as conn:
        conn.execute(f"UPDATE tasks SET {cols} WHERE id=?", vals)


def task_dir(task: dict) -> Path:
    root = cfg().storage_root
    configured = get_setting("storage_root", "")
    if configured:
        root = Path(configured)
    return Path(task["storage_path"]) if task.get("storage_path") else root / "tasks" / task["id"]


def account_by_id(account_id: int) -> dict | None:
    with db() as conn:
        row = conn.execute("SELECT * FROM cloud_accounts WHERE id=?", (account_id,)).fetchone()
        return dict(row) if row else None


def first_account(provider: str) -> dict | None:
    with db() as conn:
        row = conn.execute(
            "SELECT * FROM cloud_accounts WHERE type=? AND enabled=1 ORDER BY id LIMIT 1",
            (provider,),
        ).fetchone()
        return dict(row) if row else None


def list_accounts(provider: str | None = None, enabled_only: bool = False) -> list[dict]:
    sql = "SELECT * FROM cloud_accounts"
    args: list[Any] = []
    where = []
    if provider:
        where.append("type=?")
        args.append(provider)
    if enabled_only:
        where.append("enabled=1")
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id"
    with db() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


def storage_used() -> int:
    with db() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(CASE WHEN status IN ('ready','downloading','transferring') "
            "THEN total_bytes ELSE 0 END),0) AS s FROM tasks"
        ).fetchone()
    return int(row["s"] or 0)


def daily_usage(days: int = 14) -> list[dict]:
    now = int(time.time())
    start = now - days * 86400
    with db() as conn:
        rows = conn.execute(
            "SELECT date(created_at,'unixepoch','localtime') AS day, "
            "SUM(bytes) AS bytes, COUNT(*) AS tasks FROM usage_ledger "
            "WHERE created_at>=? GROUP BY day ORDER BY day",
            (start,),
        ).fetchall()
    return [dict(r) for r in rows]


def iter_active_tasks() -> Iterable[dict]:
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM tasks WHERE status IN "
            "('pending','resolving','transferring','downloading') ORDER BY created_at"
        ).fetchall()
        return [dict(r) for r in rows]
