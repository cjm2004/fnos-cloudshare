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

SCHEMA_VERSION = 2

DEFAULT_SETTINGS: dict[str, Any] = {
    "site_name": "云盘共享",
    "announcement": "",
    "register_mode": "invite",  # closed | invite | open
    "default_quota_bytes": 0,
    "default_quota_days": 30,  # 0 = 长期不重置
    "default_egress_bytes": 0,  # 下载（NAS→用户）容量，0 = 不限
    "default_allowed_providers": ["quark", "baidu", "webdav", "pan123", "baidu_fnos"],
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
    # ---- legal documents ----
    "legal_enabled": True,
    "legal_version": 1,
    "legal_terms_title": "用户协议",
    "legal_terms_body": "本《用户协议》（以下简称“本协议”）是你与本服务运营者（即部署本应用的 NAS 所有者，以下简称“运营者”）之间就使用「云盘共享」达成的约定。请在使用前完整阅读并同意本协议。\n\n一、服务说明\n1. 「云盘共享」是部署在运营者自有 NAS 上的自托管文件转存工具：你提交网盘分享链接后，由 NAS 使用运营者配置的网盘账号将文件转存并下载到本机，再由你通过网页取回。\n2. 本服务不是网盘官方客户端，与夸克、百度、123 云盘等第三方平台无隶属关系。你的网盘账号由运营者自行持有与管理，你不因使用本服务而获得该账号的任何权利。\n3. 运营者可随时调整可用网盘、配额、限速、并发、缓存保留期等功能与限制，并通过本应用界面公示。\n\n二、账号与安全\n1. 你应妥善保管账号与密码，因保管不善造成的损失由你自行承担。\n2. 一个账号仅供你本人使用，不得出租、出借、转让或共享给他人。\n3. 发现账号被盗用或存在异常，应立即修改密码并联系运营者。\n\n三、使用规范\n你承诺不利用本服务从事下列行为：\n1. 上传、转存、下载、传播法律法规禁止的内容，包括但不限于危害国家安全、淫秽色情、暴力恐怖、赌博诈骗、侵犯他人知识产权或隐私的内容；\n2. 传播恶意软件、病毒、木马，或任何用于攻击、扫描、探测他人系统的工具；\n3. 未经授权访问他人账号、数据或系统，或干扰本服务正常运行；\n4. 使用自动化脚本、爬虫等方式高频请求，绕过配额、限速或并发限制；\n5. 将本服务用于商业转售、二次分发或搭建对外下载站点。\n\n四、内容与责任\n1. 你通过本服务转存、下载的文件由你自行负责，运营者不对其合法性、完整性、可用性作出保证。\n2. 因第三方网盘接口调整、链接失效、限速策略变化、资源被删除等原因导致任务失败，运营者不承担赔偿责任。\n3. 你因违反本协议或侵害第三方权益而产生的全部责任由你自行承担；因此给运营者造成损失的，你应予赔偿。\n\n五、配额、限速与缓存\n1. 你的下载配额、限速、并发数、缓存保留天数由运营者设定，可能随时调整。\n2. 缓存文件仅用于向你在本应用内提供下载，到期后自动清理，配额不因清理而退回。\n3. 本服务不承诺数据长期保存，请及时将重要文件下载到自己的设备。\n\n六、服务变更与终止\n1. 运营者可因维护、升级、安全或成本原因暂停或终止全部或部分服务。\n2. 你违反本协议时，运营者可限制功能、暂停或删除账号，且无需退还已支付费用（如适用）。\n3. 你可随时停止使用并联系运营者删除账号与数据。\n\n七、付费服务（如启用）\n1. 套餐、赠送券的价格、容量、有效期以购买页面显示为准。\n2. 虚拟服务一经开通即视为交付，除法律另有规定或运营者另有承诺外，不支持退款。\n3. 通过第三方支付渠道付款时，以该渠道的订单与到账记录为准。\n\n八、其他\n1. 本协议的订立、履行与解释适用中华人民共和国法律（不含港澳台地区法律）。\n2. 本协议部分条款无效不影响其他条款的效力。\n3. 运营者可修订本协议；修订后你需重新确认同意方可继续使用。\n4. 如对本协议有疑问，请通过运营者在站点内公示的方式联系。",
    "legal_privacy_title": "隐私政策",
    "legal_privacy_body": "本《隐私政策》说明「云盘共享」在你使用过程中收集哪些信息、如何使用与保存，以及你享有的权利。本应用部署在运营者自有 NAS 上，数据不经过本应用的开发者服务器。\n\n一、我们收集的信息\n1. 账号信息：用户名、密码（仅保存不可逆的哈希值）、邮箱（如你使用邮箱登录）、账号角色与创建时间。\n2. 使用信息：提交的分享链接、任务标题与文件清单、下载记录（时间、字节数、IP、浏览器标识）、配额与限速设置。\n3. 登录信息：登录时间、IP 地址、浏览器 User-Agent，用于安全审计与限流。\n4. 文件内容：为完成转存与下载，文件会临时保存在 NAS 的缓存目录，并在到期后自动删除。\n5. 配置信息（仅运营者）：你配置的网盘账号凭据、支付渠道参数，均在本机加密保存。\n\n二、信息的使用\n1. 提供核心功能：解析分享、转存与下载、按配额与限速提供下载。\n2. 安全与风控：识别异常登录、限制同 IP 高频请求、防止滥用。\n3. 计费与对账（如启用付费）：记录订单、金额与开通状态。\n4. 统计与排障：汇总下载量、任务成功率，用于容量规划与故障定位。\n\n三、信息的存储与保护\n1. 所有数据保存在运营者的 NAS 本地数据库中，不上传至任何第三方服务器。\n2. 网盘凭据、支付密钥等敏感配置使用本机密钥加密保存，接口不返回明文。\n3. 密码使用 scrypt 加盐哈希，会话令牌仅保存哈希值。\n4. 缓存文件在保留期结束后自动删除；删除账号时其任务、日志与缓存会被清理。\n5. 尽管采取了合理的技术措施，仍无法保证绝对安全；请勿在分享链接或文件名中放置敏感信息。\n\n四、信息的共享\n1. 除以下情形外，我们不会向第三方提供你的个人信息：\n   - 为完成你的请求，向你所提交链接对应的网盘平台发起必要请求；\n   - 为完成支付，向你所选择的支付渠道传递订单号与金额；\n   - 法律法规要求或有权机关依法要求。\n2. 我们不会出售、出租你的个人信息。\n\n五、Cookie 与本地存储\n1. 使用会话 Cookie 维持登录状态，退出登录或会话过期后失效。\n2. 浏览器本地存储保存主题、语言等偏好设置，可随时清除。\n\n六、你的权利\n1. 查询与更正：可在「账户」页面查看并修改密码与偏好。\n2. 删除：可联系运营者删除你的账号、任务与缓存文件。\n3. 撤回同意：停止使用并申请删除账号即视为撤回；撤回后你将无法继续使用本服务。\n\n七、未成年人\n本服务不面向 14 周岁以下未成年人。若你未满 14 周岁，请在监护人陪同下阅读本政策并取得其同意。\n\n八、政策更新\n本政策修订后会提升版本号，你需要重新确认同意；重大变更会在站内公告中说明。\n\n九、联系我们\n如对本政策有疑问、需行使上述权利，请通过运营者在站点内公示的联系方式沟通。",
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
    "register_email_verify": False,  # 注册时是否必须邮箱验证码
    "email_verify_reward_bytes": 0,  # 验证邮箱奖励：转存容量（字节，0 = 不奖励）
    "email_verify_reward_egress_bytes": 0,  # 验证邮箱奖励：下载流量（字节）
    "checkin_enabled": True,
    "checkin_reward_min_bytes": 0,  # 签到奖励：转存容量下限（字节）
    "checkin_reward_max_bytes": 0,  # 签到奖励：转存容量上限（字节，连签越久越接近上限）
    "checkin_egress_min_bytes": 0,  # 签到奖励：下载流量下限（字节）
    "checkin_egress_max_bytes": 0,  # 签到奖励：下载流量上限（字节）
    "lottery_enabled": True,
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
    quota_days INTEGER NOT NULL DEFAULT 30,
    quota_anchor_at INTEGER NOT NULL DEFAULT 0,
    egress_bytes INTEGER NOT NULL DEFAULT 0,
    balance_cents INTEGER NOT NULL DEFAULT 0,
    deleted INTEGER NOT NULL DEFAULT 0,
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
    plan_egress_bytes INTEGER NOT NULL DEFAULT 0,
    plan_cycle_start INTEGER NOT NULL DEFAULT 0,
    plan_egress_start INTEGER NOT NULL DEFAULT 0,
    email TEXT NOT NULL DEFAULT '',
    email_verified INTEGER NOT NULL DEFAULT 0,
    ui_prefs TEXT NOT NULL DEFAULT ''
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
    speed_bps INTEGER NOT NULL DEFAULT 0,
    plan_bytes INTEGER,
    voucher_bytes INTEGER NOT NULL DEFAULT 0,
    plan_id INTEGER NOT NULL DEFAULT 0,
    plan_once_bytes INTEGER
);
CREATE INDEX IF NOT EXISTS idx_download_user_time ON download_logs(user_id, created_at);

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
    quota_days INTEGER NOT NULL DEFAULT 0,
    egress_bytes INTEGER NOT NULL DEFAULT 0,
    egress_days INTEGER NOT NULL DEFAULT 0,
    speed_kbps INTEGER NOT NULL DEFAULT 0,
    max_tasks INTEGER NOT NULL DEFAULT 0,
    retention_days INTEGER NOT NULL DEFAULT 7,
    allowed_providers TEXT NOT NULL DEFAULT '[]',
    features TEXT NOT NULL DEFAULT '[]',
    badge TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 1,
    sort INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL,
    plan_id INTEGER NOT NULL DEFAULT 0,
    kind TEXT NOT NULL DEFAULT 'plan',
    plan_name TEXT NOT NULL DEFAULT '',
    quantity INTEGER NOT NULL DEFAULT 1,
    amount_cents INTEGER NOT NULL DEFAULT 0,
    channel TEXT NOT NULL DEFAULT 'manual',
    balance_applied_cents INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    trade_no TEXT NOT NULL DEFAULT '',
    code_url TEXT NOT NULL DEFAULT '',
    pay_url TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL DEFAULT 0,
    paid_at INTEGER NOT NULL DEFAULT 0,
    expires_at INTEGER NOT NULL DEFAULT 0,
    raw TEXT NOT NULL DEFAULT '',
    plan_snapshot TEXT NOT NULL DEFAULT '{}'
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
    quantity INTEGER NOT NULL DEFAULT 1,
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
    bytes_used INTEGER NOT NULL DEFAULT 0,
    amount_cents INTEGER NOT NULL DEFAULT 0,
    speed_kbps INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    expires_at INTEGER NOT NULL DEFAULT 0,
    claim_until INTEGER NOT NULL DEFAULT 0,
    active_days INTEGER NOT NULL DEFAULT 0,
    claimed INTEGER NOT NULL DEFAULT 0,
    message_id INTEGER NOT NULL DEFAULT 0,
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

CREATE TABLE IF NOT EXISTS wallet_txns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    kind TEXT NOT NULL DEFAULT 'adjust',
    amount_cents INTEGER NOT NULL DEFAULT 0,
    balance_after INTEGER NOT NULL DEFAULT 0,
    ref TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_wallet_user ON wallet_txns(user_id, id);

CREATE TABLE IF NOT EXISTS refunds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no TEXT NOT NULL,
    user_id INTEGER NOT NULL,
    amount_cents INTEGER NOT NULL DEFAULT 0,
    reason TEXT NOT NULL DEFAULT '',
    refund_method TEXT NOT NULL DEFAULT 'balance',
    qr_account TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    admin_note TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL DEFAULT 0,
    handled_at INTEGER NOT NULL DEFAULT 0,
    handled_by INTEGER NOT NULL DEFAULT 0,
    payout_confirmed_at INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_refunds_user ON refunds(user_id, id);

CREATE TABLE IF NOT EXISTS checkins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    day TEXT NOT NULL,
    reward_bytes INTEGER NOT NULL DEFAULT 0,
    egress_bytes INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_checkin_user_day ON checkins(user_id, day);

CREATE TABLE IF NOT EXISTS lottery_prizes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    bytes INTEGER NOT NULL DEFAULT 0,
    egress_bytes INTEGER NOT NULL DEFAULT 0,
    weight INTEGER NOT NULL DEFAULT 1,
    enabled INTEGER NOT NULL DEFAULT 1,
    sort INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS lottery_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    prize_id INTEGER NOT NULL DEFAULT 0,
    prize_name TEXT NOT NULL DEFAULT '',
    bytes INTEGER NOT NULL DEFAULT 0,
    egress_bytes INTEGER NOT NULL DEFAULT 0,
    day TEXT NOT NULL,
    created_at INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_lottery_user_day ON lottery_records(user_id, day);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sender_id INTEGER NOT NULL DEFAULT 0,
    receiver_id INTEGER NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    read INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_messages_user ON messages(receiver_id, id);

CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    subject TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'other',
    body TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',
    user_read_reply_id INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL DEFAULT 0,
    closed_at INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_tickets_user ON tickets(user_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status, updated_at DESC);

CREATE TABLE IF NOT EXISTS ticket_replies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id INTEGER NOT NULL,
    author_id INTEGER NOT NULL DEFAULT 0,
    author_role TEXT NOT NULL DEFAULT 'user',
    body TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_ticket_replies ON ticket_replies(ticket_id, id);

CREATE TABLE IF NOT EXISTS usage_charges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    task_id TEXT NOT NULL DEFAULT '',
    voucher_bytes INTEGER NOT NULL DEFAULT 0,
    plan_bytes INTEGER NOT NULL DEFAULT 0,
    plan_id INTEGER NOT NULL DEFAULT 0,
    plan_once_bytes INTEGER,
    at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_charges_user ON usage_charges(user_id, at);

CREATE TABLE IF NOT EXISTS legal_acceptances (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    version INTEGER NOT NULL,
    at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_legal_accept ON legal_acceptances(user_id, version);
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


@contextmanager
def write_transaction(conn=None):
    """Serialize read/modify/write operations; join an existing transaction."""
    if conn is None:
        with db() as own_conn, write_transaction(own_conn) as tx:
            yield tx
        return
    if conn.in_transaction:
        yield conn
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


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
            ("quota_days", "INTEGER NOT NULL DEFAULT 30"),
            ("quota_anchor_at", "INTEGER NOT NULL DEFAULT 0"),
            ("egress_bytes", "INTEGER NOT NULL DEFAULT 0"),
            ("plan_cycle_start", "INTEGER NOT NULL DEFAULT 0"),
            ("plan_egress_start", "INTEGER NOT NULL DEFAULT 0"),
            ("balance_cents", "INTEGER NOT NULL DEFAULT 0"),
            ("deleted", "INTEGER NOT NULL DEFAULT 0"),
            ("email_verified", "INTEGER NOT NULL DEFAULT 0"),
            ("plan_egress_bytes", "INTEGER NOT NULL DEFAULT 0"),
            ("ui_prefs", "TEXT NOT NULL DEFAULT ''"),
        ):
            if name not in user_cols:
                conn.execute(f"ALTER TABLE users ADD COLUMN {name} {ddl}")
        plan_cols = {r["name"] for r in conn.execute("PRAGMA table_info(plans)")}
        if "egress_bytes" not in plan_cols:
            conn.execute("ALTER TABLE plans ADD COLUMN egress_bytes INTEGER NOT NULL DEFAULT 0")
        if "quota_days" not in plan_cols:
            conn.execute("ALTER TABLE plans ADD COLUMN quota_days INTEGER NOT NULL DEFAULT 0")
        order_cols = {r["name"] for r in conn.execute("PRAGMA table_info(orders)")}
        if "kind" not in order_cols:
            conn.execute("ALTER TABLE orders ADD COLUMN kind TEXT NOT NULL DEFAULT 'plan'")
        refund_cols = {r["name"] for r in conn.execute("PRAGMA table_info(refunds)")}
        if "refund_method" not in refund_cols:
            conn.execute("ALTER TABLE refunds ADD COLUMN refund_method TEXT NOT NULL DEFAULT 'balance'")
        if "qr_account" not in refund_cols:
            conn.execute("ALTER TABLE refunds ADD COLUMN qr_account TEXT NOT NULL DEFAULT ''")
        if "egress_days" not in plan_cols:
            conn.execute("ALTER TABLE plans ADD COLUMN egress_days INTEGER NOT NULL DEFAULT 0")
        ck_cols = {r["name"] for r in conn.execute("PRAGMA table_info(checkins)")}
        if "egress_bytes" not in ck_cols:
            conn.execute("ALTER TABLE checkins ADD COLUMN egress_bytes INTEGER NOT NULL DEFAULT 0")
        lr_cols = {r["name"] for r in conn.execute("PRAGMA table_info(lottery_records)")}
        if "egress_bytes" not in lr_cols:
            conn.execute("ALTER TABLE lottery_records ADD COLUMN egress_bytes INTEGER NOT NULL DEFAULT 0")
        lz_cols = {r["name"] for r in conn.execute("PRAGMA table_info(lottery_prizes)")}
        if "egress_bytes" not in lz_cols:
            conn.execute("ALTER TABLE lottery_prizes ADD COLUMN egress_bytes INTEGER NOT NULL DEFAULT 0")
        if "category" not in plan_cols:
            conn.execute("ALTER TABLE plans ADD COLUMN category TEXT NOT NULL DEFAULT ''")
        grant_cols = {r["name"] for r in conn.execute("PRAGMA table_info(grants)")}
        if "bytes_used" not in grant_cols:
            conn.execute("ALTER TABLE grants ADD COLUMN bytes_used INTEGER NOT NULL DEFAULT 0")
        for name, ddl in (
            ("amount_cents", "INTEGER NOT NULL DEFAULT 0"),
            ("claim_until", "INTEGER NOT NULL DEFAULT 0"),
            ("active_days", "INTEGER NOT NULL DEFAULT 0"),
            ("claimed", "INTEGER NOT NULL DEFAULT 0"),
            ("message_id", "INTEGER NOT NULL DEFAULT 0"),
        ):
            if name not in grant_cols:
                conn.execute(f"ALTER TABLE grants ADD COLUMN {name} {ddl}")
        order_cols = {r["name"] for r in conn.execute("PRAGMA table_info(orders)")}
        if "quantity" not in order_cols:
            conn.execute("ALTER TABLE orders ADD COLUMN quantity INTEGER NOT NULL DEFAULT 1")
        dl_cols = {r["name"] for r in conn.execute("PRAGMA table_info(download_logs)")}
        if "duration_ms" not in dl_cols:
            conn.execute("ALTER TABLE download_logs ADD COLUMN duration_ms INTEGER NOT NULL DEFAULT 0")
        if "speed_bps" not in dl_cols:
            conn.execute("ALTER TABLE download_logs ADD COLUMN speed_bps INTEGER NOT NULL DEFAULT 0")
        for table, columns in (
            ("orders", (("plan_snapshot", "TEXT NOT NULL DEFAULT '{}'"),
                        ("balance_applied_cents", "INTEGER NOT NULL DEFAULT 0"))),
            ("user_plans", (("quantity", "INTEGER NOT NULL DEFAULT 1"),)),
            ("refunds", (("payout_confirmed_at", "INTEGER NOT NULL DEFAULT 0"),)),
            ("tickets", (("user_read_reply_id", "INTEGER NOT NULL DEFAULT 0"),)),
            ("usage_charges", (("plan_id", "INTEGER NOT NULL DEFAULT 0"),
                               ("plan_once_bytes", "INTEGER"))),
            ("download_logs", (("plan_bytes", "INTEGER"),
                               ("voucher_bytes", "INTEGER NOT NULL DEFAULT 0"),
                               ("plan_id", "INTEGER NOT NULL DEFAULT 0"),
                               ("plan_once_bytes", "INTEGER"))),
        ):
            existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
            for column, ddl in columns:
                if column not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
        if version < 2:
            # Freeze the best available terms for pre-upgrade unpaid orders.
            # A deleted catalog row cannot be reconstructed; leave such orders
            # pending for review rather than mark them paid without delivery.
            with write_transaction(conn):
                catalog = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM plans")}
                for order in conn.execute(
                    "SELECT order_no,plan_id,plan_name FROM orders WHERE kind='plan' "
                    "AND status='pending' AND plan_snapshot='{}'"
                ).fetchall():
                    plan = catalog.get(order["plan_id"])
                    if plan:
                        terms = dict(plan, name=order["plan_name"])
                        conn.execute("UPDATE orders SET plan_snapshot=? WHERE order_no=?",
                                     (json.dumps(terms, ensure_ascii=False), order["order_no"]))
                # Old external approvals are not evidence that money was sent.
                conn.execute(
                    "UPDATE refunds SET status='legacy_review' WHERE status='approved' "
                    "AND refund_method IN ('qr','original') AND payout_confirmed_at=0")
                # Only ledger-confirmed old wallet refunds can be marked as paid out.
                conn.execute(
                    "UPDATE orders SET status='refunded' WHERE status='paid' AND EXISTS ("
                    "SELECT 1 FROM refunds r JOIN wallet_txns w ON w.user_id=r.user_id "
                    "AND w.ref=r.order_no AND w.kind='refund' AND w.amount_cents=r.amount_cents "
                    "WHERE r.order_no=orders.order_no AND r.user_id=orders.user_id "
                    "AND r.status='approved' AND r.refund_method='balance')")
                conn.execute(
                    "UPDATE refunds SET status='legacy_review' WHERE status='approved' "
                    "AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.order_no=refunds.order_no "
                    "AND o.user_id=refunds.user_id AND o.status='refunded')")
                conn.execute(
                    "UPDATE user_plans SET status='refunded' WHERE status='active' "
                    "AND EXISTS (SELECT 1 FROM orders o WHERE o.order_no=user_plans.order_no "
                    "AND o.user_id=user_plans.user_id AND o.status='refunded')")
                conn.execute(
                    "UPDATE users SET plan_id=0,plan_name='',plan_started_at=0,plan_expires_at=0,"
                    "plan_quota_bytes=0,plan_egress_bytes=0,plan_cycle_start=0,plan_egress_start=0,"
                    "plan_previous='{}' WHERE plan_id>0 AND EXISTS (SELECT 1 FROM user_plans p "
                    "WHERE p.user_id=users.id AND p.plan_id=users.plan_id AND p.status='refunded') "
                    "AND NOT EXISTS (SELECT 1 FROM user_plans p WHERE p.user_id=users.id "
                    "AND p.plan_id=users.plan_id AND p.status='active') "
                    "AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.user_id=users.id "
                    "AND o.plan_id=users.plan_id AND o.status='paid')")
                for user in conn.execute(
                    "SELECT id,plan_id,plan_previous FROM users WHERE plan_id>0"
                ).fetchall():
                    plan = catalog.get(user['plan_id'], {})
                    try:
                        previous = json.loads(user['plan_previous'] or '{}')
                    except ValueError:
                        previous = {}
                    if not isinstance(previous, dict):
                        previous = {}
                    if previous.get('version') == 2:
                        continue
                    # Old entitlement rows omit cycle lengths and duration.
                    # Preserve their own quota and options; capture only the
                    # missing metadata from the catalog at upgrade time.
                    for key in ('duration_days', 'quota_days', 'egress_days', 'speed_kbps',
                                'max_tasks', 'retention_days', 'allowed_providers'):
                        if key in plan:
                            previous.setdefault(key, plan[key])
                    conn.execute('UPDATE users SET plan_previous=? WHERE id=?',
                                 (json.dumps(previous, ensure_ascii=False), user['id']))
        # New providers are enabled for existing administrators, while
        # ordinary users keep their current restrictions until an admin
        # explicitly grants the provider.
        # Migrate the old day/month/total enum to a custom day count.
        try:
            for row in conn.execute(
                    "SELECT id, quota_period, quota_days, quota_anchor_at, created_at FROM users"):
                period = str(row["quota_period"] or "month")
                mapped = {"day": 1, "month": 30, "total": 0}.get(period)
                days = int(row["quota_days"] or 0)
                anchor = int(row["quota_anchor_at"] or 0)
                changed = False
                if mapped is not None and days == 30 and period != "month":
                    days = mapped
                    changed = True
                if days > 0 and not anchor:
                    anchor = int(row["created_at"] or time.time())
                    changed = True
                if changed:
                    conn.execute("UPDATE users SET quota_days=?, quota_anchor_at=? WHERE id=?",
                                 (days, anchor, row["id"]))
        except (sqlite3.Error, TypeError, ValueError):
            pass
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
                    "quota_bytes,quota_days,quota_anchor_at,speed_kbps,max_tasks,retention_days,note) "
                    "VALUES (?,?,'admin',?,'[\"quark\",\"baidu\",\"webdav\",\"pan123\",\"baidu_fnos\"]',0,0,?,0,0,0,'')",
                    (admin_username, admin_hash, now, now),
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


def set_setting(key: str, value: Any, conn: sqlite3.Connection | None = None) -> None:
    if conn is None:
        with db() as own_conn:
            return set_setting(key, value, own_conn)
    conn.execute(
        "INSERT INTO settings(key,value) VALUES (?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value, ensure_ascii=False)),
    )


def all_settings(conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    if conn is None:
        with db() as own_conn:
            return all_settings(own_conn)
    out = dict(DEFAULT_SETTINGS)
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


def quota_cycle_start(user: dict, now: int | None = None, *, persist: bool = True) -> int:
    """Start of the user's current quota cycle (custom day count).

    0 means the quota never resets, so the whole history counts.
    """
    days = int(user.get("quota_days") or 0)
    if days <= 0:
        return 0
    now = int(now or time.time())
    anchor = int(user.get("quota_anchor_at") or 0) or int(user.get("created_at") or now)
    span = days * 86400
    if now - anchor >= span:
        steps = (now - anchor) // span
        anchor += steps * span
        if persist:
            try:
                with db() as conn:
                    conn.execute("UPDATE users SET quota_anchor_at=? WHERE id=?",
                                 (anchor, user["id"]))
            except sqlite3.Error:
                pass
    return anchor


def usage_bytes_cycle(user: dict) -> int:
    start = quota_cycle_start(user)
    with db() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(bytes),0) AS s FROM usage_ledger "
            "WHERE user_id=? AND created_at>=?", (user["id"], start)).fetchone()
    return int(row["s"] or 0)


def egress_bytes_cycle(user: dict) -> int:
    """Bytes actually delivered from the NAS to this user in the current cycle."""
    start = quota_cycle_start(user)
    with db() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(bytes),0) AS s FROM download_logs "
            "WHERE user_id=? AND created_at>=?", (user["id"], start)).fetchone()
    return int(row["s"] or 0)


def usage_bytes(user_id: int, period: str = "month") -> int:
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


def set_account_status(account_id: int, status: str, message: str = "") -> None:
    with db() as conn:
        conn.execute(
            "UPDATE cloud_accounts SET status=?, status_msg=?, last_check_at=? WHERE id=?",
            (status, message, int(time.time()), account_id))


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
