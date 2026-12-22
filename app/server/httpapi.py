"""HTTP API and static file server for CloudShare."""
from __future__ import annotations

import base64
import hmac
import json
import logging
import mimetypes
import os
import re
import secrets
import shutil
import threading
import tickets
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable

import daily
import db
import grants
import legal
import mailer
import messages
import payments
import plans
import ratelimit
import services
import wallet
import updater
import worker
from config import cfg
from httpclient import request as http_request
from providers import PROVIDER_META, ProviderError, build
from security import (hash_password, limiter, new_token, sealer, token_hash,
                      verify_password)
from util import (clamp_int, detect_provider, human_size, is_private_addr,
                  parse_bytes, safe_relpath, safe_filename, within)
from zipstream import ZipStream

log = logging.getLogger("cloudshare.api")

SESSION_COOKIE = "cs_session"
SESSION_DAYS = 30
API_VERSION = "1.22.3"


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400, code: str = "error"):
        self.status = status
        self.code = code
        super().__init__(message)


class Streamed:
    pass


def _sendall(handler, data: bytes) -> None:
    """Write a response body without relying on wfile's partial-send behavior."""
    handler.connection.sendall(data)


STREAMED = Streamed()
ROUTES: list[tuple[str, re.Pattern, Callable, bool, bool]] = []
_QR: dict[str, dict[str, Any]] = {}
_QR_LOCK = __import__("threading").Lock()


def route(method: str, pattern: str, auth: bool = True, admin: bool = False,
          csrf: bool = True):
    compiled = re.compile("^" + pattern + "$")

    def deco(fn):
        ROUTES.append((method.upper(), compiled, fn, auth, admin, csrf))
        return fn
    return deco


def add_routes(prefix: str = "") -> None:
    return None


def parse_range(header: str, size: int) -> tuple[int, int] | None:
    if not header or size <= 0:
        return None
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", header.strip())
    if not m:
        return None
    start_s, end_s = m.groups()
    if not start_s and not end_s:
        return None
    if not start_s:
        length = int(end_s)
        start = max(0, size - length)
        end = size - 1
    else:
        start = int(start_s)
        end = int(end_s) if end_s else size - 1
    if start >= size or start > end:
        raise ApiError("请求范围无效", 416, "range")
    return start, min(end, size - 1)


class App:
    def __init__(self, web_dir: Path):
        self.web_dir = Path(web_dir).resolve()
        # ThreadingHTTPServer handles every request in its own thread, while
        # this App object is shared.  All request-scoped state lives in TLS.
        self._local = threading.local()

    @property
    def user(self) -> dict[str, Any] | None:
        return getattr(self._local, "user", None)

    @user.setter
    def user(self, value: dict[str, Any] | None) -> None:
        self._local.user = value

    @property
    def session_token(self) -> str:
        return getattr(self._local, "session_token", "")

    @session_token.setter
    def session_token(self, value: str) -> None:
        self._local.session_token = value

    @property
    def request_ip(self) -> str:
        return getattr(self._local, "request_ip", "")

    @request_ip.setter
    def request_ip(self, value: str) -> None:
        self._local.request_ip = value

    @property
    def request_ua(self) -> str:
        return getattr(self._local, "request_ua", "")

    @request_ua.setter
    def request_ua(self, value: str) -> None:
        self._local.request_ua = value

    @property
    def extra_headers(self) -> list[tuple[str, str]]:
        if not hasattr(self._local, "extra_headers"):
            self._local.extra_headers = []
        return self._local.extra_headers

    @extra_headers.setter
    def extra_headers(self, value: list[tuple[str, str]]) -> None:
        self._local.extra_headers = value

    # ------------------------------------------------------------------
    # request dispatch
    # ------------------------------------------------------------------
    def handle(self, handler) -> None:
        started = time.time()
        self.extra_headers: list[tuple[str, str]] = []
        parsed = urllib.parse.urlsplit(handler.path)
        path = urllib.parse.unquote(parsed.path)
        query = {k: v[-1] for k, v in urllib.parse.parse_qs(parsed.query).items()}
        self.request_ip = handler.client_address[0] if handler.client_address else ""
        self.request_ua = handler.headers.get("User-Agent", "")[:300]
        try:
            if not path.startswith("/api/"):
                self._static(handler, path, head=handler.command == "HEAD")
                return
            self.user = self._resolve_user(handler)
            match = None
            for method, pattern, fn, auth, admin, csrf in ROUTES:
                if method != handler.command:
                    continue
                m = pattern.match(path)
                if m:
                    match = (fn, auth, admin, csrf, m.groups())
                    break
            if not match:
                raise ApiError("接口不存在", 404, "not_found")
            fn, auth, admin, csrf, groups = match
            if auth and not self.user:
                raise ApiError("请先登录", 401, "unauthorized")
            if admin and (not self.user or self.user["role"] != "admin"):
                raise ApiError("需要管理员权限", 403, "forbidden")
            if handler.command in ("POST", "PUT", "PATCH", "DELETE") and csrf:
                if handler.headers.get("X-Requested-With") != "CloudShare":
                    raise ApiError("请求校验失败，请刷新页面重试", 403, "csrf")
            body: dict[str, Any] = {}
            if handler.command in ("POST", "PUT", "PATCH") and csrf:
                body = self._read_json(handler)
            ctx = {
                "body": body,
                "query": query,
                "ip": self.request_ip,
                "ip_key": ratelimit.public_ip(self.request_ip,
                                              handler.headers.get("X-Forwarded-For", "")),
                "ua": self.request_ua,
                "handler": handler,
            }
            result = fn(self, ctx, *groups)
            if result is STREAMED:
                return
            self._json(handler, result if result is not None else {"ok": True})
        except ApiError as exc:
            self._json(handler, {"ok": False, "error": {"code": exc.code, "message": str(exc)}},
                       status=exc.status)
        except ProviderError as exc:
            self._json(handler, {"ok": False, "error": {"code": exc.code, "message": str(exc)}},
                       status=400)
        except BrokenPipeError:
            pass
        except Exception as exc:
            log.exception("request failed: %s", path)
            self._json(handler, {"ok": False, "error": {"code": "internal",
                                                       "message": f"服务器错误: {exc}"}},
                       status=500)
        finally:
            if time.time() - started > 2:
                log.info("%s %s %.1fs", handler.command, path, time.time() - started)

    def _read_json(self, handler) -> dict[str, Any]:
        length = int(handler.headers.get("Content-Length") or 0)
        if length > 2 * 1024 * 1024:
            raise ApiError("请求体过大", 413, "too_large")
        raw = handler.rfile.read(length) if length else b""
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except ValueError:
            raise ApiError("请求格式错误", 400, "bad_json")
        if not isinstance(data, dict):
            raise ApiError("请求格式错误", 400, "bad_json")
        return data

    def _json(self, handler, payload: Any, status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        handler.send_response(status)
        handler.send_header("Content-Type", "application/json; charset=utf-8")
        handler.send_header("Content-Length", str(len(raw)))
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("X-Content-Type-Options", "nosniff")
        for key, value in getattr(self, "extra_headers", []):
            handler.send_header(key, value)
        handler.end_headers()
        if handler.command != "HEAD":
            try:
                _sendall(handler, raw)
            except BrokenPipeError:
                pass

    # ------------------------------------------------------------------
    # auth helpers
    # ------------------------------------------------------------------
    def _cookies(self, handler) -> dict[str, str]:
        raw = handler.headers.get("Cookie", "")
        out = {}
        for part in raw.split(";"):
            if "=" in part:
                k, v = part.split("=", 1)
                out[k.strip()] = v.strip()
        return out

    def _resolve_user(self, handler) -> dict[str, Any] | None:
        token = self._cookies(handler).get(SESSION_COOKIE, "")
        if not token or len(token) > 200:
            return None
        self.session_token = token
        digest = token_hash(token)
        now = int(time.time())
        with db.db() as conn:
            row = conn.execute(
                "SELECT u.*, s.last_seen_at AS session_seen FROM sessions s "
                "JOIN users u ON u.id=s.user_id "
                "WHERE s.token_hash=? AND s.expires_at>? AND u.enabled=1",
                (digest, now),
            ).fetchone()
            if not row:
                return None
            if now - int(row["session_seen"] or 0) > 300:
                conn.execute("UPDATE sessions SET last_seen_at=? WHERE token_hash=?",
                             (now, digest))
        return dict(row)

    def _new_session(self, user_id: int, ip: str, ua: str) -> str:
        token = new_token(32)
        now = int(time.time())
        with db.db() as conn:
            conn.execute("DELETE FROM sessions WHERE expires_at<?", (now,))
            conn.execute(
                "INSERT INTO sessions(token_hash,user_id,created_at,last_seen_at,expires_at,ip,ua) "
                "VALUES (?,?,?,?,?,?,?)",
                (token_hash(token), user_id, now, now, now + SESSION_DAYS * 86400, ip[:64], ua[:200]),
            )
        self.session_token = token
        return token

    def _session_cookie(self, token: str, clear: bool = False) -> str:
        if clear:
            return f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
        return (f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; "
                f"Max-Age={SESSION_DAYS * 86400}")

    def _require_admin(self) -> dict[str, Any]:
        if not self.user or self.user["role"] != "admin":
            raise ApiError("需要管理员权限", 403, "forbidden")
        return self.user

    # ------------------------------------------------------------------
    # static files
    # ------------------------------------------------------------------
    def _static(self, handler, path: str, head: bool = False) -> None:
        if path in ("/", "/index.html"):
            target = self.web_dir / "index.html"
        else:
            rel = safe_relpath(path.lstrip("/"), "index.html")
            target = (self.web_dir / rel).resolve()
            if not within(self.web_dir, target) or not target.is_file():
                if Path(path).suffix:
                    handler.send_response(404)
                    handler.send_header("Content-Length", "0")
                    handler.end_headers()
                    return
                target = self.web_dir / "index.html"
        if not target.is_file():
            self._json(handler, {"ok": False, "error": {"message": "UI 未安装"}}, status=404)
            return
        mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        data = target.read_bytes()
        handler.send_response(200)
        handler.send_header("Content-Type", mime + ("; charset=utf-8" if mime.startswith("text/") or mime in ("application/javascript", "application/json") else ""))
        handler.send_header("Content-Length", str(len(data)))
        handler.send_header("Cache-Control", "no-cache")
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.end_headers()
        if not head:
            try:
                _sendall(handler, data)
            except BrokenPipeError:
                pass

    # ------------------------------------------------------------------
    # public
    # ------------------------------------------------------------------
    @route("GET", r"/api/site", auth=False, csrf=False)
    def site(self, ctx):
        settings = db.all_settings()
        return {
            "ok": True,
            "data": {
                "site_name": settings.get("site_name", "云盘共享"),
                "announcement": settings.get("announcement", ""),
                "register_mode": settings.get("register_mode", "invite"),
                "needs_setup": not db.has_admin(),
                "version": API_VERSION,
                "providers": PROVIDER_META,
                "register_open": settings.get("register_mode") == "open",
                "email_login_enabled": bool(settings.get("email_login_enabled")),
                "register_email_verify": bool(settings.get("register_email_verify")),
                "checkin_enabled": bool(settings.get("checkin_enabled", True)),
                "lottery_enabled": bool(settings.get("lottery_enabled", True)),
                "legal_enabled": bool(settings.get("legal_enabled", True)),
                "legal_version": int(settings.get("legal_version") or 1),
            },
        }

    @route("POST", r"/api/auth/login", auth=False)
    def login(self, ctx):
        username = str(ctx["body"].get("username") or "").strip()
        password = str(ctx["body"].get("password") or "")
        if not username or not password:
            raise ApiError("请输入账号和密码", 400, "bad_credentials")
        key = f"{ctx['ip']}|{username.lower()}"
        wait = limiter.check(key)
        if wait > 0:
            raise ApiError(f"尝试次数过多，请 {int(wait) + 1} 秒后再试", 429, "rate_limited")
        user = self._user_by_name(username)
        if not user and "@" in username:
            # 支持用邮箱 + 密码登录
            with db.db() as conn:
                row = conn.execute("SELECT * FROM users WHERE email=? COLLATE NOCASE",
                                   (username,)).fetchone()
            user = dict(row) if row else None
        if not user or not user["enabled"] or not verify_password(password, user["password_hash"]):
            limiter.fail(key)
            raise ApiError("账号或密码错误", 401, "bad_credentials")
        limiter.reset(key)
        token = self._new_session(user["id"], ctx["ip"], ctx["ua"])
        with db.db() as conn:
            conn.execute("UPDATE users SET last_login_at=? WHERE id=?",
                         (int(time.time()), user["id"]))
        db.audit("auth.login", "", actor_id=user["id"], actor_name=user["username"], ip=ctx["ip"])
        self.extra_headers.append(("Set-Cookie", self._session_cookie(token)))
        return {"ok": True, "data": self._me_payload(dict(user))}

    @route("GET", r"/api/auth/email/config", auth=False)
    def email_config(self, ctx):
        settings = db.all_settings()
        return {"ok": True, "data": {
            "enabled": bool(settings.get("email_login_enabled")),
            "interval": int(settings.get("email_send_interval") or 60),
            "use_default_whitelist": bool(settings.get("email_use_default_whitelist", True)),
            "domains": mailer.allowed_domains(settings)[:40],
        }}

    @route("POST", r"/api/auth/email/code", auth=False)
    def email_code(self, ctx):
        settings = db.all_settings()
        if not settings.get("email_login_enabled") and not settings.get("register_email_verify"):
            raise ApiError("本站未开启邮箱验证", 403, "email_disabled")
        addr = mailer.normalize(ctx["body"].get("email"))
        if not mailer.valid_email(addr):
            raise ApiError("邮箱格式不正确", 400, "bad_email")
        if not mailer.domain_allowed(settings, addr):
            raise ApiError("该邮箱后缀不在允许名单内", 400, "domain_blocked")
        ip_key = ctx.get("ip_key") or ctx.get("ip") or "unknown"
        window = max(1, int(settings.get("limit_window_minutes") or 60)) * 60
        ip_limit = int(settings.get("limit_ip_emails") or 0)
        if ip_limit > 0 and ratelimit.count("email-ip", ip_key, window) >= ip_limit:
            raise ApiError("该网络获取验证码过于频繁，请稍后再试", 429, "ip_limited")
        interval = max(30, int(settings.get("email_send_interval") or 60))
        wait = ratelimit.block("email-interval", addr, interval)
        if wait > 0:
            raise ApiError(f"请 {wait} 秒后再获取验证码", 429, "email_cooldown")
        hour_limit = int(settings.get("email_hour_limit") or 0)
        if hour_limit > 0 and ratelimit.count("email-hour", addr, 3600) >= hour_limit:
            raise ApiError("该邮箱今日获取次数过多，请稍后再试", 429, "email_limited")
        code = mailer.issue_code(addr, ctx.get("ip") or "", "login",
                                 int(settings.get("email_code_ttl") or 300))
        site = str(settings.get("site_name") or "云盘共享")
        ttl_min = max(1, int(settings.get("email_code_ttl") or 300) // 60)
        try:
            mailer.send_mail(settings, addr, f"{site} 登录验证码",
                             mailer.code_body(site, code, ttl_min))
        except mailer.MailError as exc:
            raise ApiError(f"发送失败：{exc}", 502, "mail_failed")
        ratelimit.record("email-interval", addr)
        ratelimit.record("email-hour", addr)
        ratelimit.record("email-ip", ip_key)
        db.audit("auth.email_code", addr, ip=ctx.get("ip") or "")
        return {"ok": True, "data": {"sent": True, "interval": interval,
                                     "expires_in": int(settings.get("email_code_ttl") or 300)}}

    @route("POST", r"/api/auth/email/login", auth=False)
    def email_login(self, ctx):
        settings = db.all_settings()
        if not settings.get("email_login_enabled"):
            raise ApiError("本站未开启邮箱验证登录", 403, "email_disabled")
        addr = mailer.normalize(ctx["body"].get("email"))
        code = str(ctx["body"].get("code") or "").strip()
        if not mailer.valid_email(addr):
            raise ApiError("邮箱格式不正确", 400, "bad_email")
        key = f"{ctx['ip']}|{addr}"
        wait = limiter.check(key)
        if wait > 0:
            raise ApiError(f"尝试次数过多，请 {int(wait) + 1} 秒后再试", 429, "rate_limited")
        with db.db() as conn:
            row = conn.execute("SELECT * FROM users WHERE email=? COLLATE NOCASE",
                               (addr,)).fetchone()
        user = dict(row) if row else None
        if user and not user["enabled"]:
            raise ApiError("该账号已被禁用", 403, "user_disabled")
        # Validate registration requirements *before* consuming the code so a
        # missing invite does not burn a one-time code.
        invite = None
        if not user:
            mode = settings.get("register_mode", "invite")
            if mode == "closed":
                raise ApiError("本站未开放注册，请联系管理员", 403, "register_closed")
            self._registration_consent(ctx["body"], settings)
            if mode == "invite":
                invite_code = str(ctx["body"].get("invite_code") or "").strip().upper()
                if not invite_code:
                    raise ApiError("请输入邀请码", 400, "invite_required")
                invite = self._get_invite(invite_code)
                if not invite:
                    raise ApiError("邀请码无效或已用完", 400, "invite_invalid")
        ok, message = mailer.verify_code(addr, code, "login")
        if not ok:
            limiter.fail(key)
            raise ApiError(message or "验证码不正确", 401, "bad_code")
        limiter.reset(key)
        if not user:
            preset = services.json_field(invite["config"], {}) if invite else {}
            defaults = {
                "allowed_providers": self._default_providers(settings),
                "quota_bytes": int(settings.get("default_quota_bytes") or 0),
                "egress_bytes": int(settings.get("default_egress_bytes") or 0),
                "quota_days": int(settings.get("default_quota_days") or 0),
                "speed_kbps": int(settings.get("default_speed_kbps") or 0),
                "max_tasks": int(settings.get("default_max_tasks") or 2),
                "retention_days": int(settings.get("default_retention_days") or 7),
            }
            defaults.update({k: v for k, v in preset.items() if v is not None})
            username = self._unique_username(addr.split("@", 1)[0])
            now = int(time.time())
            password_hash = hash_password(secrets.token_urlsafe(24))
            try:
                with db.db() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    consent_version = self._registration_consent(ctx["body"], db.all_settings(conn))
                    cur = conn.execute(
                        "INSERT INTO users(username,password_hash,role,created_at,email,"
                        "email_verified,allowed_providers,quota_bytes,egress_bytes,quota_days,"
                        "quota_anchor_at,speed_kbps,max_tasks,retention_days,note) "
                        "VALUES (?,?,'user',?,?,1,?,?,?,?,?,?,?,?,?)",
                        (username, password_hash, now, addr,
                         json.dumps(defaults["allowed_providers"], ensure_ascii=False),
                         int(defaults["quota_bytes"]), int(defaults["egress_bytes"]),
                         int(defaults["quota_days"]), now,
                         int(defaults["speed_kbps"]), int(defaults["max_tasks"]),
                         int(defaults["retention_days"]), ""))
                    user_id = cur.lastrowid
                    if invite:
                        conn.execute("UPDATE invites SET used=used+1 WHERE code=?",
                                     (invite["code"],))
                    if consent_version is not None:
                        conn.execute("INSERT INTO legal_acceptances(user_id,version,at) VALUES (?,?,?)",
                                     (user_id, consent_version, now))
                    conn.commit()
            except Exception as exc:
                if "UNIQUE" in str(exc).upper():
                    raise ApiError("该邮箱已被注册", 409, "email_taken")
                raise
            user = self._user_by_id(user_id)
            db.audit("auth.register", f"email {addr}", actor_id=user_id,
                     actor_name=username, ip=ctx["ip"])
        token = self._new_session(user["id"], ctx["ip"], ctx["ua"])
        with db.db() as conn:
            conn.execute("UPDATE users SET last_login_at=? WHERE id=?",
                         (int(time.time()), user["id"]))
        db.audit("auth.login", "email", actor_id=user["id"], actor_name=user["username"],
                 ip=ctx["ip"])
        self.extra_headers.append(("Set-Cookie", self._session_cookie(token)))
        return {"ok": True, "data": self._me_payload(dict(user))}

    def _unique_username(self, base: str) -> str:
        cleaned = re.sub(r"[^A-Za-z0-9_.-]", "", str(base or ""))[:24] or "user"
        if len(cleaned) < 3:
            cleaned = f"user{cleaned}"
        candidate = cleaned
        with db.db() as conn:
            for _ in range(50):
                row = conn.execute("SELECT 1 FROM users WHERE username=? COLLATE NOCASE",
                                   (candidate,)).fetchone()
                if not row:
                    return candidate
                candidate = f"{cleaned}{secrets.randbelow(9000) + 1000}"
        return f"{cleaned}{secrets.token_hex(3)}"

    @route("POST", r"/api/admin/email/test", admin=True)
    def admin_email_test(self, ctx):
        settings = db.all_settings()
        addr = mailer.normalize(ctx["body"].get("to"))
        if not mailer.valid_email(addr):
            raise ApiError("收件邮箱格式不正确", 400, "bad_email")
        try:
            body = ("这是一封来自云盘共享的测试邮件。\n\n"
                    "如果你收到它，说明 SMTP 配置可用。\n")
            mailer.send_mail(settings, addr,
                             f"{settings.get('site_name') or '云盘共享'} 测试邮件", body)
        except mailer.MailError as exc:
            raise ApiError(str(exc), 502, "mail_failed")
        db.audit("email.test", addr, actor_id=self.user["id"],
                 actor_name=self.user["username"])
        return {"ok": True, "data": {"sent": True}}

    @route("POST", r"/api/auth/logout")
    def logout(self, ctx):
        with db.db() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash(self.session_token),))
        self.extra_headers.append(("Set-Cookie", self._session_cookie("", clear=True)))
        return {"ok": True}

    @route("GET", r"/api/auth/me")
    def me(self, ctx):
        return {"ok": True, "data": self._me_payload(self.user)}

    @route("PUT", r"/api/auth/ui")
    def save_ui(self, ctx):
        body = ctx["body"] or {}
        try:
            prefs = services.save_ui_prefs(self.user["id"], {
                "nav": body.get("nav"), "glass": body.get("glass")})
        except ValueError as exc:
            raise ApiError(str(exc), 400, "bad_nav")
        fresh = self._user_by_id(self.user["id"]) or self.user
        return {"ok": True, "data": services.ui_prefs(fresh)}

    @route("POST", r"/api/auth/password")
    def change_password(self, ctx):
        old = str(ctx["body"].get("old_password") or "")
        new = str(ctx["body"].get("new_password") or "")
        if not verify_password(old, self.user["password_hash"]):
            raise ApiError("原密码不正确", 400, "bad_password")
        _validate_password(new, self.user["role"] == "admin")
        with db.db() as conn:
            conn.execute("UPDATE users SET password_hash=? WHERE id=?",
                         (hash_password(new), self.user["id"]))
            conn.execute("DELETE FROM sessions WHERE user_id=? AND token_hash!=?",
                         (self.user["id"], token_hash(self.session_token)))
        db.audit("auth.password", "", actor_id=self.user["id"], actor_name=self.user["username"])
        return {"ok": True}

    @staticmethod
    def _registration_consent(body, settings) -> int | None:
        docs = legal.documents(settings)
        if not docs["enabled"]:
            return None
        if body.get("legal_agreed") is not True:
            raise ApiError("请先阅读并同意用户协议和隐私政策", 400, "legal_required")
        version = body.get("legal_version")
        if type(version) is not int or version != docs["version"]:
            raise ApiError("协议版本已变化，请重新阅读并同意", 409, "version_changed")
        return version

    @route("POST", r"/api/auth/register", auth=False)
    def register(self, ctx):
        settings = db.all_settings()
        mode = settings.get("register_mode", "invite")
        if mode == "closed":
            raise ApiError("本站暂未开放注册", 403, "register_closed")
        body = ctx["body"]
        self._registration_consent(body, settings)
        username = str(body.get("username") or "").strip()
        password = str(body.get("password") or "")
        invite_code = str(body.get("invite_code") or "").strip().upper()
        email = mailer.normalize(body.get("email"))
        email_code = str(body.get("email_code") or "").strip()
        require_verify = bool(settings.get("register_email_verify"))
        _validate_username(username)
        _validate_password(password, False)
        # 邮箱：开启验证则必填并校验验证码；否则只填邮箱（可选）不验证
        if email and not mailer.valid_email(email):
            raise ApiError("邮箱格式不正确", 400, "bad_email")
        if require_verify:
            if not email:
                raise ApiError("请填写邮箱", 400, "email_required")
            if not email_code:
                raise ApiError("请输入邮箱验证码", 400, "code_required")
            if not mailer.domain_allowed(settings, email):
                raise ApiError("该邮箱后缀不在允许名单内", 400, "domain_blocked")
            ok, message = mailer.verify_code(email, email_code, "login")
            if not ok:
                raise ApiError(message or "验证码不正确", 401, "bad_code")
        # 不验证时只检查格式，不限制后缀（不验证就不发验证码）
        if email:
            with db.db() as conn:
                dup = conn.execute("SELECT 1 FROM users WHERE email=? COLLATE NOCASE",
                                   (email,)).fetchone()
            if dup:
                raise ApiError("该邮箱已被注册", 409, "email_taken")
        preset: dict[str, Any] = {}
        invite = None
        if mode == "invite":
            if not invite_code:
                raise ApiError("请输入邀请码", 400, "invite_required")
            invite = self._get_invite(invite_code)
            if not invite:
                raise ApiError("邀请码无效或已用完", 400, "invite_invalid")
            preset = services.json_field(invite["config"], {})
        elif mode == "open":
            if invite_code:
                invite = self._get_invite(invite_code)
                if not invite:
                    raise ApiError("邀请码无效或已用完", 400, "invite_invalid")
                preset = services.json_field(invite["config"], {})
        if self._user_by_name(username):
            raise ApiError("用户名已被占用", 409, "username_taken")
        defaults = {
            "allowed_providers": self._default_providers(settings),
            "quota_bytes": int(settings.get("default_quota_bytes") or 0),
            "egress_bytes": int(settings.get("default_egress_bytes") or 0),
            "quota_days": int(settings.get("default_quota_days") or 0),
            "speed_kbps": int(settings.get("default_speed_kbps") or 0),
            "max_tasks": int(settings.get("default_max_tasks") or 2),
            "retention_days": int(settings.get("default_retention_days") or 7),
        }
        defaults.update({k: v for k, v in preset.items() if v is not None})
        now = int(time.time())
        password_hash = hash_password(password)
        try:
            with db.db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                legal_version = self._registration_consent(body, db.all_settings(conn))
                cur = conn.execute(
                    "INSERT INTO users(username,password_hash,role,created_at,allowed_providers,"
                    "quota_bytes,egress_bytes,quota_days,quota_anchor_at,speed_kbps,max_tasks,"
                    "retention_days,note,email,email_verified) VALUES (?,?,'user',?,?,?,?,?,?,?,?,?,?,?,?)",
                    (username, password_hash, now,
                     json.dumps(defaults["allowed_providers"], ensure_ascii=False),
                     int(defaults["quota_bytes"]), int(defaults["egress_bytes"]),
                     int(defaults["quota_days"]), now,
                     int(defaults["speed_kbps"]), int(defaults["max_tasks"]),
                     int(defaults["retention_days"]), "", email, 1 if require_verify else 0),
                )
                user_id = cur.lastrowid
                if invite:
                    conn.execute("UPDATE invites SET used=used+1 WHERE code=?", (invite["code"],))
                if legal_version is not None:
                    conn.execute(
                        "INSERT INTO legal_acceptances(user_id,version,at) VALUES (?,?,?)",
                        (user_id, legal_version, now))
                conn.commit()
        except Exception as exc:
            if "UNIQUE" in str(exc).upper():
                raise ApiError("用户名已被占用", 409, "username_taken")
            raise
        user = self._user_by_id(user_id)
        token = self._new_session(user_id, ctx["ip"], ctx["ua"])
        self.extra_headers.append(("Set-Cookie", self._session_cookie(token)))
        db.audit("auth.register", username, actor_id=user_id, actor_name=username, ip=ctx["ip"])
        if legal_version is not None:
            db.audit("legal.accept", f"v{legal_version}", actor_id=user_id, actor_name=username, ip=ctx["ip"])
        return {"ok": True, "data": self._me_payload(user)}

    @route("POST", r"/api/auth/email/bind")
    def bind_email(self, ctx):
        """已登录用户补充绑定邮箱（注册时未填的情况）。绑定后需再验证。"""
        settings = db.all_settings()
        addr = mailer.normalize(ctx["body"].get("email"))
        if not mailer.valid_email(addr):
            raise ApiError("邮箱格式不正确", 400, "bad_email")
        if not mailer.domain_allowed(settings, addr):
            raise ApiError("该邮箱后缀不在允许名单内", 400, "domain_blocked")
        with db.db() as conn:
            dup = conn.execute("SELECT id FROM users WHERE email=? COLLATE NOCASE",
                               (addr,)).fetchone()
        if dup and int(dup[0]) != int(self.user["id"]):
            raise ApiError("该邮箱已被其他账号绑定", 409, "email_taken")
        with db.db() as conn:
            conn.execute("UPDATE users SET email=?, email_verified=0 WHERE id=?",
                         (addr, int(self.user["id"])))
        db.audit("auth.email_bind", addr, actor_id=self.user["id"],
                 actor_name=self.user["username"], ip=ctx.get("ip") or "")
        return {"ok": True, "data": {"email": addr, "verified": False}}

    @route("POST", r"/api/auth/email/verify-code", auth=False)
    def email_verify_code(self, ctx):
        settings = db.all_settings()
        addr = mailer.normalize(ctx["body"].get("email"))
        if not mailer.valid_email(addr) or not mailer.domain_allowed(settings, addr):
            raise ApiError("邮箱格式或后缀不正确", 400, "bad_email")
        ip_key = ctx.get("ip_key") or ctx.get("ip") or "unknown"
        window = max(1, int(settings.get("limit_window_minutes") or 60)) * 60
        if int(settings.get("limit_ip_emails") or 0) > 0 and ratelimit.count("email-ip", ip_key, window) >= int(settings.get("limit_ip_emails") or 0):
            raise ApiError("该网络获取验证码过于频繁，请稍后再试", 429, "ip_limited")
        interval = max(30, int(settings.get("email_send_interval") or 60))
        wait = ratelimit.block("email-interval", addr, interval)
        if wait > 0:
            raise ApiError(f"请 {wait} 秒后再获取验证码", 429, "email_cooldown")
        code = mailer.issue_code(addr, ctx.get("ip") or "", "verify", int(settings.get("email_code_ttl") or 300))
        site = str(settings.get("site_name") or "云盘共享")
        ttl_min = max(1, int(settings.get("email_code_ttl") or 300) // 60)
        try:
            mailer.send_mail(settings, addr, f"{site} 邮箱验证",
                             mailer.code_body(site, code, ttl_min, "验证你的邮箱"))
        except mailer.MailError as exc:
            raise ApiError(f"发送失败：{exc}", 502, "mail_failed")
        ratelimit.record("email-interval", addr)
        ratelimit.record("email-ip", ip_key)
        return {"ok": True, "data": {"sent": True, "interval": interval,
                                     "expires_in": int(settings.get("email_code_ttl") or 300)}}

    @route("POST", r"/api/auth/email/verify")
    def email_verify(self, ctx):
        addr = mailer.normalize(ctx["body"].get("email"))
        code = str(ctx["body"].get("code") or "").strip()
        if not mailer.valid_email(addr):
            raise ApiError("邮箱格式不正确", 400, "bad_email")
        with db.db() as conn:
            row = conn.execute("SELECT * FROM users WHERE email=? COLLATE NOCASE",
                               (addr,)).fetchone()
        if not row:
            raise ApiError("该邮箱未绑定账号", 404, "email_missing")
        ok, message = mailer.verify_code(addr, code, "verify")
        if not ok:
            raise ApiError(message or "验证码不正确", 401, "bad_code")
        already_verified = bool(row["email_verified"])
        with db.db() as conn:
            conn.execute("UPDATE users SET email_verified=1 WHERE id=?", (row["id"],))
        # 首次验证邮箱发放奖励（容量券）
        reward = int(db.get_setting("email_verify_reward_bytes", 0) or 0)
        reward_egress = int(db.get_setting("email_verify_reward_egress_bytes", 0) or 0)
        if not already_verified and reward > 0:
            grants.create_grant(
                int(row["id"]), "quota",
                title="邮箱验证奖励",
                note="验证邮箱赠送的转存容量，点击「使用」后生效。",
                bytes_total=reward, speed_kbps=0, expires_at=0, created_by=0)
        if not already_verified and reward_egress > 0:
            grants.create_grant(
                int(row["id"]), "egress",
                title="邮箱验证奖励",
                note="验证邮箱赠送的下载流量，点击「使用」后生效。",
                bytes_total=reward_egress, speed_kbps=0, expires_at=0, created_by=0)
        return {"ok": True}

    @route("GET", r"/api/setup/status", auth=False, csrf=False)
    def setup_status(self, ctx):
        return {"ok": True, "data": {
            "needs_setup": not db.has_admin(),
            "token_required": True,
            "site_name": db.get_setting("site_name", "云盘共享"),
        }}

    @route("POST", r"/api/setup", auth=False)
    def setup(self, ctx):
        if db.has_admin():
            raise ApiError("系统已初始化", 400, "already_setup")
        token = str(ctx["body"].get("token") or "")
        if not hmac.compare_digest(token, cfg().setup_token()):
            raise ApiError("安装口令不正确", 403, "bad_token")
        username = str(ctx["body"].get("username") or "admin").strip()
        password = str(ctx["body"].get("password") or "")
        _validate_username(username)
        _validate_password(password, True)
        db.init(username, hash_password(password))
        try:
            cfg().setup_token_path.unlink(missing_ok=True)
        except OSError:
            pass
        user = self._user_by_name(username)
        token_value = self._new_session(user["id"], ctx["ip"], ctx["ua"])
        self.extra_headers.append(("Set-Cookie", self._session_cookie(token_value)))
        db.audit("setup", username, actor_id=user["id"], actor_name=username, ip=ctx["ip"])
        return {"ok": True, "data": self._me_payload(user)}

    # ------------------------------------------------------------------
    # user endpoints
    # ------------------------------------------------------------------
    @route("GET", r"/api/overview")
    def overview(self, ctx):
        user = self.user
        tasks = db.tasks_for_user(user["id"], limit=6)
        usage = services.usage_summary(user)
        with db.db() as conn:
            count_row = conn.execute(
                "SELECT COUNT(*) AS n, COALESCE(SUM(total_bytes),0) AS b FROM tasks "
                "WHERE user_id=? AND status='ready' AND (expires_at IS NULL OR expires_at>?)",
                (user["id"], int(time.time())),
            ).fetchone()
        # 每个网盘各自的额度（套餐可能只覆盖部分网盘）
        per_provider = {}
        for prov in services.user_providers(user):
            key = "baidu" if prov == "baidu_fnos" else prov
            try:
                s2 = services.usage_summary(user, provider=key)
            except Exception:
                continue
            per_provider[prov] = {
                "quota_bytes": s2["quota_bytes"], "used_bytes": s2["used_bytes"],
                "remaining_bytes": s2["remaining_bytes"], "percent": s2["percent"],
                "quota_text": s2["quota_text"], "remaining_text": s2["remaining_text"],
                "plan_quota_bytes": s2["plan_quota_bytes"],
                "voucher_quota_bytes": s2["voucher_quota_bytes"],
                "egress_quota_bytes": s2["egress_quota_bytes"],
                "egress_used_bytes": s2["egress_used_bytes"],
                "egress_remaining_bytes": s2["egress_remaining_bytes"],
                "egress_percent": s2["egress_percent"],
                "egress_quota_text": s2["egress_quota_text"],
                "egress_remaining_text": s2["egress_remaining_text"],
                "plan_covers": bool(s2["plan_quota_bytes"] > 0),
            }
        return {"ok": True, "data": {
            "usage": usage,
            "providers": services.available_providers(user),
            "allowed_providers": services.user_providers(user),
            "per_provider": per_provider,
            "webdav_accounts": services.webdav_accounts_for(user),
            "recent_tasks": [services.task_json(t) for t in tasks],
            "ready_count": int(count_row["n"] or 0),
            "plans_enabled": bool(db.get_setting("plans_enabled", False)),
            "plan": plans.plan_status(user),
            "ready_bytes": int(count_row["b"] or 0),
            "announcement": db.get_setting("announcement", ""),
        }}

    @route("GET", r"/api/providers")
    def providers(self, ctx):
        return {"ok": True, "data": {
            "providers": services.available_providers(self.user),
            "meta": PROVIDER_META,
            "webdav_accounts": services.webdav_accounts_for(self.user),
        }}

    @route("GET", r"/api/tasks")
    def list_tasks(self, ctx):
        status = ctx["query"].get("status", "")
        limit = clamp_int(ctx["query"].get("limit"), 1, 200, 100)
        offset = clamp_int(ctx["query"].get("offset"), 0, 1000000, 0)
        tasks = db.tasks_for_user(self.user["id"], limit=limit, offset=offset)
        if status:
            tasks = [t for t in tasks if t["status"] == status]
        return {"ok": True, "data": [services.task_json(t) for t in tasks]}

    @route("GET", r"/api/tasks/([A-Za-z0-9]+)")
    def task_detail(self, ctx, task_id):
        task = self._owned_task(task_id)
        return {"ok": True, "data": services.task_json(task, include_files=True)}

    @route("POST", r"/api/tasks")
    def create_task(self, ctx):
        body = ctx["body"]
        provider = str(body.get("provider") or "").strip().lower()
        url = str(body.get("url") or "").strip()
        if not provider:
            provider = detect_provider(url) or ""
        if provider not in ("quark", "baidu", "webdav", "pan123", "baidu_fnos"):
            raise ApiError("请选择或粘贴受支持的分享链接", 400, "bad_provider")
        # A pasted link is more reliable than a previously selected provider
        # tab.  This also handles the new random-prefix 123Pan share URLs.
        detected = detect_provider(url)
        if detected and detected in ("quark", "baidu", "pan123"):
            if not (detected == "baidu" and provider == "baidu_fnos"):
                provider = detected
        allowed_providers = services.user_providers(self.user)
        if (provider == "baidu" and "baidu_fnos" in allowed_providers
                and ("baidu" not in allowed_providers or not db.first_account("baidu"))
                and db.first_account("baidu_fnos")):
            provider = "baidu_fnos"
        if provider not in allowed_providers:
            raise ApiError("你当前没有使用该网盘的权限", 403, "provider_forbidden")
        active = self._active_task_count()
        max_tasks = int(services.effective_limits(self.user)["max_tasks"] or 0)
        if max_tasks > 0 and active >= max_tasks:
            raise ApiError(f"同时进行的任务不能超过 {max_tasks} 个", 429, "too_many_tasks")
        quota_provider = "baidu" if provider == "baidu_fnos" else provider
        usage = services.usage_summary(self.user, provider=quota_provider)
        if usage["quota_bytes"] > 0 and usage["remaining_bytes"] <= usage["reserved_bytes"]:
            raise ApiError(
                f"该网盘的转存容量已用完（剩余 {usage['remaining_text']}），请联系管理员或等待额度重置",
                403, "quota_exhausted")

        account = None
        account_id = None
        passcode = str(body.get("passcode") or "")
        title = str(body.get("title") or "").strip()[:100]
        if provider == "webdav":
            try:
                account_id = int(body.get("account_id") or 0)
            except (TypeError, ValueError):
                account_id = 0
            account = db.account_by_id(account_id)
            if not account or account["type"] != "webdav" or not account["enabled"]:
                raise ApiError("请选择可用的 WebDAV 账号", 400, "bad_account")
            url = str(body.get("path") or body.get("url") or "").strip()
            if not url:
                raise ApiError("请选择 WebDAV 文件或目录", 400, "bad_path")
        else:
            account = db.first_account(provider)
            if not account or not account["enabled"]:
                raise ApiError("管理员尚未配置可用的网盘账号", 400, "no_account")
            account_id = account["id"]
            if not url:
                raise ApiError("请粘贴分享链接", 400, "bad_url")

        # Count only submissions that pass validation, so rejected attempts do
        # not burn the caller's per-IP quota.
        self._enforce_ip_limit(ctx, "submit", "limit_ip_submits", "提交任务")
        task_id = secrets.token_hex(6)
        now = int(time.time())
        storage = str(worker.storage_base() / "tasks" / task_id)
        if not title:
            title = (url.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1] or "新任务")[:100]
        with db.db() as conn:
            conn.execute(
                "INSERT INTO tasks(id,user_id,account_id,provider,source,passcode,title,status,"
                "storage_path,created_at,updated_at) VALUES (?,?,?,?,?,?,?,'pending',?,?,?)",
                (task_id, self.user["id"], account_id, provider, url[:2000], passcode[:64],
                 title, storage, now, now),
            )
        worker.submit(task_id)
        db.audit("task.create", f"{provider} {url.split('?', 1)[0][:200]}", actor_id=self.user["id"],
                 actor_name=self.user["username"], ip=ctx["ip"])
        return {"ok": True, "data": services.task_json(db.task_by_id(task_id) or {})}

    @route("POST", r"/api/tasks/([A-Za-z0-9]+)/cancel")
    def cancel_task(self, ctx, task_id):
        task = self._owned_task(task_id)
        if task["status"] not in ("pending", "resolving", "transferring", "downloading"):
            raise ApiError("当前状态无法取消", 400, "bad_status")
        db.update_task(task_id, status="canceled", message="已取消", speed_bps=0)
        worker.cleanup_task(task_id)
        with db.db() as conn:
            conn.execute("DELETE FROM files WHERE task_id=?", (task_id,))
        db.audit("task.cancel", task["title"], actor_id=self.user["id"], actor_name=self.user["username"])
        return {"ok": True}

    @route("DELETE", r"/api/tasks/([A-Za-z0-9]+)")
    def delete_task(self, ctx, task_id):
        task = self._owned_task(task_id)
        if not bool(db.get_setting("allow_user_delete", True)):
            raise ApiError("管理员已关闭删除功能", 403, "forbidden")
        db.update_task(task_id, status="canceled", message="已删除", speed_bps=0)
        worker.cleanup_task(task_id)
        with db.db() as conn:
            conn.execute("DELETE FROM files WHERE task_id=?", (task_id,))
            conn.execute("DELETE FROM tasks WHERE id=?", (task_id,))
        db.audit("task.delete", task["title"], actor_id=self.user["id"], actor_name=self.user["username"])
        return {"ok": True}

    @route("GET", r"/api/webdav/browse")
    def webdav_browse(self, ctx):
        if "webdav" not in services.user_providers(self.user) and self.user["role"] != "admin":
            raise ApiError("没有 WebDAV 权限", 403, "forbidden")
        try:
            account_id = int(ctx["query"].get("account_id") or 0)
        except ValueError:
            account_id = 0
        account = db.account_by_id(account_id)
        if not account or account["type"] != "webdav" or not account["enabled"]:
            raise ApiError("WebDAV 账号不可用", 404, "not_found")
        path = ctx["query"].get("path", "")
        provider = build("webdav", services.decrypt_config(account))
        entries = provider._list(safe_relpath(path, "") if path else "")
        out = []
        for entry in entries:
            if entry["isdir"]:
                continue
            out.append({
                "name": entry["name"], "path": entry["relpath"],
                "size": entry["size"], "isdir": entry["isdir"],
                "mime": entry.get("mime", ""),
            })
        dirs = [{"name": e["name"], "path": e["relpath"], "isdir": True}
                for e in entries if e["isdir"]]
        return {"ok": True, "data": {"path": path, "dirs": dirs, "files": out}}

    @route("HEAD", r"/api/files/([A-Za-z0-9]+)/download")
    @route("GET", r"/api/files/([A-Za-z0-9]+)/download")
    def download_file(self, ctx, file_id):
        row = db.file_by_id(file_id)
        if not row:
            raise ApiError("文件不存在", 404, "not_found")
        task = db.task_by_id(row["task_id"])
        if not task or task["status"] != "ready":
            raise ApiError("文件尚未就绪或已过期", 404, "not_ready")
        if task["user_id"] != self.user["id"] and self.user["role"] != "admin":
            raise ApiError("无权访问该文件", 403, "forbidden")
        root = worker.task_directory(task)
        path = (root / row["relpath"]).resolve()
        if not within(root, path) or not path.is_file():
            raise ApiError("本地文件缺失，可能已被清理", 404, "missing")
        if ctx["handler"].command != "HEAD":
            self._enforce_ip_limit(ctx, "download", "limit_ip_downloads", "下载")
        self._send_file(ctx["handler"], task, row, path, self.user)
        return STREAMED

    @route("HEAD", r"/api/tasks/([A-Za-z0-9]+)/download")
    @route("GET", r"/api/tasks/([A-Za-z0-9]+)/download")
    def download_task(self, ctx, task_id):
        """Single-file tasks download the original file; folders fall back to ZIP."""
        task = self._owned_task(task_id)
        if task["status"] != "ready":
            raise ApiError("任务尚未就绪", 400, "not_ready")
        rows = [r for r in db.files_for_task(task_id) if r["status"] == "done"]
        if not rows:
            raise ApiError("没有可下载的文件", 404, "empty")
        if len(rows) == 1:
            row = rows[0]
            root = worker.task_directory(task)
            path = (root / row["relpath"]).resolve()
            if not within(root, path) or not path.is_file():
                raise ApiError("本地文件缺失，可能已被清理", 404, "missing")
            if ctx["handler"].command != "HEAD":
                self._enforce_ip_limit(ctx, "download", "limit_ip_downloads", "下载")
            self._send_file(ctx["handler"], task, row, path, self.user)
            return STREAMED
        # Multiple files: use the existing streaming ZIP endpoint.
        handler = ctx["handler"]
        handler.send_response(302)
        handler.send_header("Location", f"/api/tasks/{task_id}/zip")
        handler.send_header("Content-Length", "0")
        handler.end_headers()
        return STREAMED
    
    @route("HEAD", r"/api/tasks/([A-Za-z0-9]+)/zip")
    @route("GET", r"/api/tasks/([A-Za-z0-9]+)/zip")
    def download_zip(self, ctx, task_id):
        task = self._owned_task(task_id)
        if task["status"] != "ready":
            raise ApiError("任务尚未就绪", 400, "not_ready")
        rows = db.files_for_task(task_id)
        files = [r for r in rows if r["status"] == "done"]
        if not files:
            raise ApiError("没有可打包的文件", 404, "empty")
        zip_stream = ZipStream([dict(r) for r in files], worker.task_directory(task))
        if not zip_stream.file_count:
            raise ApiError("本地文件缺失，可能已被清理", 404, "missing")
        if ctx["handler"].command != "HEAD":
            self._check_egress(zip_stream.total_bytes, provider=task.get("provider") or "")
            self._enforce_ip_limit(ctx, "download", "limit_ip_downloads", "下载")
        archive = f"{safe_filename(task['title'])}.zip"
        handler = ctx["handler"]
        handler.send_response(200)
        handler.send_header("Content-Type", "application/zip")
        handler.send_header("Content-Disposition", _disposition(archive))
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.send_header("Content-Length", str(zip_stream.total_bytes))
        handler.send_header("Connection", "close")
        handler.end_headers()
        handler.close_connection = True
        if handler.command == "HEAD":
            return STREAMED
        _p = "baidu" if (task.get("provider") == "baidu_fnos") else (task.get("provider") or None)
        kbps = services.effective_speed(self.user, _p)
        sent = 0
        started = int(time.time())
        try:
            for chunk in zip_stream.generate():
                if not chunk:
                    continue
                services.THROTTLE.wait(self.user["id"], kbps, len(chunk))
                _sendall(handler, chunk)
                sent += len(chunk)
            handler.wfile.flush()
        except OSError as exc:
            log.warning("ZIP download interrupted after %s bytes: %s", sent, exc)
        finally:
            self._log_download(self.user, task, None, sent, ctx, started)
        return STREAMED

    @route("GET", r"/api/usage")
    def usage_history(self, ctx):
        days = clamp_int(ctx["query"].get("days"), 7, 60, 14)
        # 每个可用网盘各自的剩余额度（套餐可能只对特定网盘生效）
        per_provider = {}
        try:
            plan_row = plans.get_plan(int(self.user["plan_id"])) if self.user.get("plan_id") else None
            if plan_row is not None and not services.plan_active(self.user):
                plan_row = None
        except Exception:
            plan_row = None
        for prov in services.user_providers(self.user):
            key = "baidu" if prov == "baidu_fnos" else prov
            try:
                s2 = services.usage_summary(self.user, provider=key)
            except Exception:
                continue
            per_provider[prov] = {
                "quota_bytes": s2["quota_bytes"],
                "used_bytes": s2["used_bytes"],
                "remaining_bytes": s2["remaining_bytes"],
                "percent": s2["percent"],
                "quota_text": s2["quota_text"],
                "remaining_text": s2["remaining_text"],
                "plan_quota_bytes": s2["plan_quota_bytes"],
                "voucher_quota_bytes": s2["voucher_quota_bytes"],
                "egress_quota_bytes": s2["egress_quota_bytes"],
                "egress_used_bytes": s2["egress_used_bytes"],
                "egress_remaining_bytes": s2["egress_remaining_bytes"],
                "egress_percent": s2["egress_percent"],
                "egress_quota_text": s2["egress_quota_text"],
                "egress_remaining_text": s2["egress_remaining_text"],
                "plan_covers": bool(s2["plan_quota_bytes"] > 0),
            }
        return {"ok": True, "data": {
            "series": db.daily_usage(days),
            "summary": services.usage_summary(self.user),
            "providers": services.user_providers(self.user),
            "available": services.available_providers(self.user),
            "per_provider": per_provider,
        }}

    # ------------------------------------------------------------------
    # admin: overview / accounts
    # ------------------------------------------------------------------
    @route("GET", r"/api/admin/overview", admin=True)
    def admin_overview(self, ctx):
        with db.db() as conn:
            users = conn.execute(
                "SELECT COUNT(*) AS n, SUM(enabled) AS e FROM users WHERE deleted=0").fetchone()
            task_rows = conn.execute(
                "SELECT status, COUNT(*) AS n, COALESCE(SUM(total_bytes),0) AS b "
                "FROM tasks GROUP BY status"
            ).fetchall()
            recent = conn.execute(
                "SELECT t.*, u.username FROM tasks t LEFT JOIN users u ON u.id=t.user_id "
                "ORDER BY t.created_at DESC LIMIT 8"
            ).fetchall()
            pending_orders = conn.execute(
                "SELECT COUNT(*) FROM orders WHERE status='pending'").fetchone()[0]
            top = conn.execute(
                "SELECT u.username, u.id, COALESCE(SUM(l.bytes),0) AS bytes "
                "FROM usage_ledger l JOIN users u ON u.id=l.user_id "
                "GROUP BY l.user_id ORDER BY bytes DESC LIMIT 5"
            ).fetchall()
        try:
            free = shutil.disk_usage(worker.storage_base()).free
        except OSError:
            free = 0
        return {"ok": True, "data": {
            "users": int(users["n"] or 0),
            "users_enabled": int(users["e"] or 0),
            "accounts": len(db.list_accounts()),
            "accounts_ok": len([a for a in db.list_accounts() if a["status"] == "ok"]),
            "tasks": [dict(r) for r in task_rows],
            "storage_used": db.storage_used(),
            "storage_free": free,
            "today_bytes": self._today_bytes(),
            "series": db.daily_usage(14),
            "recent": [services.task_json(dict(r), admin=True) for r in recent],
            "top_users": [dict(r) for r in top],
            "pending_orders": int(pending_orders or 0),
        }}

    @route("GET", r"/api/admin/accounts", admin=True)
    def admin_accounts(self, ctx):
        return {"ok": True, "data": [services.account_json(a) for a in db.list_accounts()]}

    @route("POST", r"/api/admin/accounts", admin=True)
    def admin_create_account(self, ctx):
        body = ctx["body"]
        account_type = str(body.get("type") or "").strip()
        if account_type not in ("quark", "baidu", "webdav", "pan123", "baidu_fnos"):
            raise ApiError("不支持的网盘类型", 400, "bad_type")
        name = str(body.get("name") or "").strip()[:60] or PROVIDER_META[account_type]["label"]
        config = self._account_config_from_body(account_type, body)
        info = self._test_account(account_type, config)
        now = int(time.time())
        with db.db() as conn:
            cur = conn.execute(
                "INSERT INTO cloud_accounts(type,name,config,enabled,status,status_msg,details,"
                "created_at,last_check_at) VALUES (?,?,?,1,'ok',?,?,?,?)",
                (account_type, name, services.encrypt_config(config), "", 
                 json.dumps({**info.get("detail", {}), "nickname": info.get("nickname", "")},
                            ensure_ascii=False), now, now),
            )
            account_id = cur.lastrowid
        db.audit("account.create", f"{account_type} {name}", actor_id=self.user["id"],
                 actor_name=self.user["username"])
        return {"ok": True, "data": services.account_json(db.account_by_id(account_id))}

    @route("PUT", r"/api/admin/accounts/(\d+)", admin=True)
    def admin_update_account(self, ctx, account_id):
        account = db.account_by_id(int(account_id))
        if not account:
            raise ApiError("账号不存在", 404, "not_found")
        body = ctx["body"]
        fields: dict[str, Any] = {}
        if "name" in body:
            name = str(body.get("name") or "").strip()[:60]
            if name:
                fields["name"] = name
        if "enabled" in body:
            fields["enabled"] = 1 if body.get("enabled") else 0
        new_config = None
        if any(k in body for k in ("cookie", "cookies", "url", "username", "password", "root",
                                   "fnos_cookie", "fnos_url", "fnos_download_dir")):
            new_config = self._account_config_from_body(account["type"], body,
                                                        existing=services.decrypt_config(account))
            info = self._test_account(account["type"], new_config)
            fields["config"] = services.encrypt_config(new_config)
            fields["status"] = "ok"
            fields["status_msg"] = ""
            fields["details"] = json.dumps(
                {**info.get("detail", {}), "nickname": info.get("nickname", "")},
                ensure_ascii=False,
            )
            fields["last_check_at"] = int(time.time())
        if not fields:
            raise ApiError("没有需要更新的内容", 400, "empty")
        sets = ", ".join(f"{k}=?" for k in fields)
        with db.db() as conn:
            conn.execute(f"UPDATE cloud_accounts SET {sets} WHERE id=?",
                         list(fields.values()) + [account["id"]])
        db.audit("account.update", account["name"], actor_id=self.user["id"],
                 actor_name=self.user["username"])
        return {"ok": True, "data": services.account_json(db.account_by_id(account["id"]))}

    @route("DELETE", r"/api/admin/accounts/(\d+)", admin=True)
    def admin_delete_account(self, ctx, account_id):
        account = db.account_by_id(int(account_id))
        if not account:
            raise ApiError("账号不存在", 404, "not_found")
        with db.db() as conn:
            active = conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE account_id=? AND status IN "
                "('pending','resolving','transferring','downloading')", (account["id"],)
            ).fetchone()[0]
            if active:
                raise ApiError("该账号还有进行中的任务，暂不能删除", 409, "busy")
            conn.execute("DELETE FROM cloud_accounts WHERE id=?", (account["id"],))
        db.audit("account.delete", account["name"], actor_id=self.user["id"],
                 actor_name=self.user["username"])
        return {"ok": True}

    @route("POST", r"/api/admin/accounts/(\d+)/test", admin=True)
    def admin_test_account(self, ctx, account_id):
        account = db.account_by_id(int(account_id))
        if not account:
            raise ApiError("账号不存在", 404, "not_found")
        try:
            info = self._test_account(account["type"], services.decrypt_config(account))
            status, message = "ok", ""
        except ProviderError as exc:
            info = {"nickname": "", "detail": {}, "capacity": None}
            status, message = "error", str(exc)
        with db.db() as conn:
            conn.execute(
                "UPDATE cloud_accounts SET status=?,status_msg=?,details=?,last_check_at=? WHERE id=?",
                (status, message, json.dumps({**info.get("detail", {}),
                                              "nickname": info.get("nickname", "")},
                                             ensure_ascii=False),
                 int(time.time()), account["id"]),
            )
        if status != "ok":
            raise ApiError(message, 400, "test_failed")
        return {"ok": True, "data": services.account_json(db.account_by_id(account["id"]))}

    @route("POST", r"/api/admin/accounts/qr/start", admin=True)
    def admin_qr_start(self, ctx):
        account_type = str(ctx["body"].get("type") or "")
        if account_type not in ("quark", "baidu"):
            raise ApiError("该类型不支持扫码", 400, "bad_type")
        if account_type == "quark":
            from providers.quark import QuarkProvider
            info = QuarkProvider.qr_start()
            payload = {"sid": "", "type": account_type, "qr_url": info["url"]}
            state = {"token": info["token"]}
        else:
            from providers.baidu import BaiduProvider
            info = BaiduProvider.qr_start()
            payload = {"sid": "", "type": account_type, "image_url": info["image_url"]}
            try:
                image = http_request(info["image_url"], headers={"Referer": "https://pan.baidu.com/"},
                                     timeout=20).body
            except Exception:
                image = b""
            state = {"sign": info["sign"], "gid": info.get("gid", ""), "image": image}
        sid = secrets.token_urlsafe(12)
        state.update({"type": account_type, "created": time.time(),
                      "name": str(ctx["body"].get("name") or "").strip()[:60]})
        with _QR_LOCK:
            _QR[sid] = state
            self._qr_gc()
        payload["sid"] = sid
        if account_type == "baidu":
            payload["image_url"] = f"/api/admin/accounts/qr/{sid}/image"
        return {"ok": True, "data": payload}

    @route("GET", r"/api/admin/accounts/qr/([A-Za-z0-9_-]+)/image", admin=True)
    def admin_qr_image(self, ctx, sid):
        state = _QR.get(sid)
        if not state or state["type"] != "baidu":
            raise ApiError("二维码已失效", 404, "expired")
        image = state.get("image") or b""
        if not image:
            raise ApiError("二维码图片获取失败，请重新生成", 502, "qr_image")
        handler = ctx["handler"]
        handler.send_response(200)
        handler.send_header("Content-Type", "image/png")
        handler.send_header("Content-Length", str(len(image)))
        handler.send_header("Cache-Control", "no-store")
        handler.end_headers()
        _sendall(handler, image)
        return STREAMED

    @route("GET", r"/api/admin/accounts/qr/([A-Za-z0-9_-]+)", admin=True)
    def admin_qr_poll(self, ctx, sid):
        state = _QR.get(sid)
        if not state:
            raise ApiError("二维码已失效，请刷新", 404, "expired")
        if time.time() - state["created"] > 300:
            _QR.pop(sid, None)
            raise ApiError("二维码已过期，请刷新", 410, "expired")
        if state.get("status") == "ok" and state.get("account_id"):
            return {"ok": True, "data": {
                "status": "ok",
                "account": services.account_json(db.account_by_id(state["account_id"])),
            }}
        if state.get("polling"):
            return {"ok": True, "data": {"status": "waiting", "message": "处理中…"}}
        state["polling"] = True
        try:
            if state["type"] == "quark":
                from providers.quark import QuarkProvider
                result = QuarkProvider.qr_poll(state["token"])
            else:
                from providers.baidu import BaiduProvider
                result = BaiduProvider.qr_poll(state["sign"], state.get("gid", ""))
            if result.get("status") != "ok":
                return {"ok": True, "data": {"status": result.get("status", "waiting"),
                                             "message": result.get("message", "")}}
            cookies = result.get("cookies") or {}
            if state["type"] == "quark":
                from util import cookie_header
                config = {"cookie": cookie_header(cookies)}
            else:
                config = {"cookies": cookies}
            try:
                info = self._test_account(state["type"], config)
            except Exception as exc:
                state["status"] = "error"
                state["message"] = str(exc)
                return {"ok": True, "data": {"status": "error", "message": str(exc)}}
            name = state.get("name") or info.get("nickname") or PROVIDER_META[state["type"]]["label"]
            if state.get("account_id"):
                account_id = state["account_id"]
                with db.db() as conn:
                    conn.execute(
                        "UPDATE cloud_accounts SET config=?,status='ok',status_msg='',details=?,"
                        "last_check_at=? WHERE id=?",
                        (services.encrypt_config(config),
                         json.dumps({**info.get("detail", {}), "nickname": name},
                                    ensure_ascii=False),
                         int(time.time()), account_id),
                    )
            else:
                with db.db() as conn:
                    cur = conn.execute(
                        "INSERT INTO cloud_accounts(type,name,config,enabled,status,status_msg,"
                        "details,created_at,last_check_at) VALUES (?,?,?,1,'ok','',?,?,?)",
                        (state["type"], name[:60], services.encrypt_config(config),
                         json.dumps({**info.get("detail", {}), "nickname": name},
                                    ensure_ascii=False),
                         int(time.time()), int(time.time())),
                    )
                    account_id = cur.lastrowid
            state["account_id"] = account_id
            state["status"] = "ok"
            db.audit("account.qr_login", state["type"], actor_id=self.user["id"],
                     actor_name=self.user["username"])
            return {"ok": True, "data": {"status": "ok",
                                         "account": services.account_json(db.account_by_id(account_id))}}
        finally:
            state["polling"] = False

    # ------------------------------------------------------------------
    # admin: users / invites / settings / tasks / logs
    # ------------------------------------------------------------------
    @route("GET", r"/api/admin/users", admin=True)
    def admin_users(self, ctx):
        with db.db() as conn:
            rows = conn.execute(
                "SELECT * FROM users WHERE deleted=0 ORDER BY id").fetchall()
        out = []
        for row in rows:
            user = dict(row)
            item = services.public_user(user)
            item["usage"] = services.usage_summary(user)
            with db.db() as conn:
                item["task_count"] = conn.execute(
                    "SELECT COUNT(*) FROM tasks WHERE user_id=?", (user["id"],)
                ).fetchone()[0]
            out.append(item)
        return {"ok": True, "data": out}

    @route("POST", r"/api/admin/users", admin=True)
    def admin_create_user(self, ctx):
        body = ctx["body"]
        username = str(body.get("username") or "").strip()
        password = str(body.get("password") or "")
        _validate_username(username)
        _validate_password(password, bool(body.get("role") == "admin"))
        if self._user_by_name(username):
            raise ApiError("用户名已存在", 409, "username_taken")
        values = self._user_fields(body)
        now = int(time.time())
        with db.db() as conn:
            cur = conn.execute(
                "INSERT INTO users(username,password_hash,role,created_at,allowed_providers,"
                "quota_bytes,egress_bytes,quota_days,quota_anchor_at,speed_kbps,max_tasks,"
                "retention_days,note,enabled) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (username, hash_password(password), "admin" if body.get("role") == "admin" else "user",
                 now, json.dumps(values["allowed_providers"]),
                 values["quota_bytes"], values["egress_bytes"], values["quota_days"], now,
                 values["speed_kbps"],
                 values["max_tasks"], values["retention_days"], values["note"],
                 1 if body.get("enabled", True) else 0),
            )
            user_id = cur.lastrowid
        db.audit("user.create", username, actor_id=self.user["id"], actor_name=self.user["username"])
        return {"ok": True, "data": services.public_user(self._user_by_id(user_id))}

    @route("PUT", r"/api/admin/users/(\d+)", admin=True)
    def admin_update_user(self, ctx, user_id):
        user = self._user_by_id(int(user_id))
        if not user:
            raise ApiError("用户不存在", 404, "not_found")
        body = ctx["body"]
        fields = self._user_fields(body, existing=user)
        if "enabled" in body:
            enabled = bool(body.get("enabled"))
            if user["id"] == self.user["id"] and not enabled:
                raise ApiError("不能禁用自己", 400, "self")
            fields["enabled"] = 1 if enabled else 0
        if "role" in body:
            role = "admin" if body.get("role") == "admin" else "user"
            if user["id"] == self.user["id"] and role != "admin":
                raise ApiError("不能取消自己的管理员权限", 400, "self")
            fields["role"] = role
        if "username" in body:
            new_name = str(body.get("username") or "").strip()
            _validate_username(new_name)
            if new_name.lower() != user["username"].lower():
                if self._user_by_name(new_name):
                    raise ApiError("用户名已存在", 409, "username_taken")
                fields["username"] = new_name
        if body.get("password"):
            _validate_password(str(body["password"]), (fields.get("role", user["role"]) == "admin"))
            fields["password_hash"] = hash_password(str(body["password"]))
        if "allowed_providers" in fields:
            fields["allowed_providers"] = json.dumps(fields["allowed_providers"], ensure_ascii=False)
        if "quota_days" in body:
            # restart the cycle so the change takes effect immediately
            fields["quota_anchor_at"] = int(time.time())
        if not fields:
            raise ApiError("没有需要更新的内容", 400, "empty")
        sets = ", ".join(f"{k}=?" for k in fields)
        with db.db() as conn:
            conn.execute(f"UPDATE users SET {sets} WHERE id=?", list(fields.values()) + [user["id"]])
            if fields.get("enabled") == 0:
                conn.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
        db.audit("user.update", user["username"], actor_id=self.user["id"],
                 actor_name=self.user["username"])
        return {"ok": True, "data": services.public_user(self._user_by_id(user["id"]))}

    @route("DELETE", r"/api/admin/users/(\d+)", admin=True)
    def admin_delete_user(self, ctx, user_id):
        user = self._user_by_id(int(user_id))
        if not user:
            raise ApiError("用户不存在", 404, "not_found")
        if user["id"] == self.user["id"]:
            raise ApiError("不能删除自己", 400, "self")
        plans.expire_mixed_orders(user['id'])
        with db.write_transaction() as conn:
            self._check_pending_balance_orders(conn, user['id'])
            tickets.delete_user_data(conn, user["id"])
            conn.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
            conn.execute("DELETE FROM messages WHERE sender_id=? OR receiver_id=?", (user["id"], user["id"]))
            count = conn.execute("SELECT COUNT(*) FROM tasks WHERE user_id=?", (user["id"],)).fetchone()[0]
            if count:
                # Keep the row so历史任务 still resolve, but free the username
                # for re-registration and hide it from the user list.
                freed = f"{user['username']}（已删除{user['id']}）"
                conn.execute(
                    "UPDATE users SET enabled=0, deleted=1, username=?, plan_id=0,"
                    " plan_name='', plan_expires_at=0 WHERE id=?", (freed, user["id"]))
            else:
                conn.execute("DELETE FROM users WHERE id=?", (user["id"],))
        db.audit("user.delete", user["username"], actor_id=self.user["id"],
                 actor_name=self.user["username"])
        if count:
            return {"ok": True, "data": {"deleted": True, "renamed": freed,
                                         "message": "账号已删除；因存在历史任务，记录保留为「已删除」状态，用户名已释放"}}
        return {"ok": True}

    # ------------------------------------------------------------------
    # 用户工单（普通用户提交，管理员收消息并回复）
    # ------------------------------------------------------------------
    @route("POST", r"/api/tickets")
    def ticket_create(self, ctx):
        body = ctx["body"]
        try:
            item = tickets.create(self.user["id"], str(body.get("subject") or ""),
                                  str(body.get("body") or ""), str(body.get("category") or "other"))
        except ValueError as exc:
            raise ApiError(str(exc), 400, "bad_ticket")
        return {"ok": True, "data": item}

    @route("GET", r"/api/tickets")
    def ticket_list(self, ctx):
        return {"ok": True, "data": {"tickets": tickets.list_user(self.user["id"])}}

    @route("GET", r"/api/tickets/(\d+)")
    def ticket_detail(self, ctx, tid):
        item = tickets.get(int(tid), int(self.user["id"]))
        if not item:
            raise ApiError("工单不存在", 404, "not_found")
        return {"ok": True, "data": item}

    @route("POST", r"/api/tickets/(\d+)")
    def ticket_reply_by_user(self, ctx, tid):
        try:
            item = tickets.add_reply(int(tid), int(self.user["id"]), "user",
                                     str(ctx["body"].get("body") or ""))
        except tickets.TicketNotFound as exc:
            raise ApiError(str(exc), 404, "not_found")
        except ValueError as exc:
            raise ApiError(str(exc), 400, "bad_reply")
        return {"ok": True, "data": item}

    @route("POST", r"/api/tickets/(\d+)/read")
    def ticket_mark_read(self, ctx, tid):
        reply_id = ctx["body"].get("reply_id")
        if type(reply_id) is not int or not 0 <= reply_id < 2**63:
            raise ApiError("回复编号无效", 400, "bad_reply")
        if not tickets.mark_read(int(tid), int(self.user["id"]), reply_id):
            raise ApiError("工单不存在", 404, "not_found")
        return {"ok": True}

    @route("GET", r"/api/admin/tickets", admin=True)
    def admin_ticket_list(self, ctx):
        status = str(ctx["query"].get("status") or "")
        return {"ok": True, "data": {"tickets": tickets.list_admin(status)}}

    @route("GET", r"/api/admin/tickets/(\d+)", admin=True)
    def admin_ticket_detail(self, ctx, tid):
        item = tickets.get(int(tid))
        if not item:
            raise ApiError("工单不存在", 404, "not_found")
        return {"ok": True, "data": item}

    @route("POST", r"/api/admin/tickets/(\d+)/reply", admin=True)
    def admin_ticket_reply(self, ctx, tid):
        try:
            item = tickets.add_reply(int(tid), int(self.user["id"]), "admin",
                                     str(ctx["body"].get("body") or ""))
        except ValueError as exc:
            raise ApiError(str(exc), 400, "bad_reply")
        # 回复 + 给用户发站内消息提醒
        try:
            messages.send(self.user["id"], int(item["user_id"]), f"工单回复：{item['subject']}",
                          str(ctx["body"].get("body") or "")[:2000])
        except Exception:
            pass
        return {"ok": True, "data": item}

    @route("POST", r"/api/admin/tickets/(\d+)/close", admin=True)
    def admin_ticket_close(self, ctx, tid):
        try:
            item = tickets.close(int(tid), int(self.user["id"]))
        except ValueError as exc:
            raise ApiError(str(exc), 400, "bad_close")
        return {"ok": True, "data": item}

    @staticmethod
    def _check_pending_balance_orders(conn, user_id):
        if conn.execute("SELECT 1 FROM orders WHERE user_id=? AND status='pending' "
                        "AND balance_applied_cents>0 LIMIT 1", (user_id,)).fetchone():
            raise ApiError('有余额抵扣订单待确认，请先处理订单再注销账号', 409, 'pending_balance_order')

    @route("POST", r"/api/auth/delete")
    def delete_self(self, ctx):
        """用户主动注销账号：校验密码 + 二次确认，清理任务缓存后释放用户名。"""
        if self.user["role"] == "admin":
            raise ApiError("管理员账号不能自行注销，请先转移管理员权限", 400, "admin_protected")
        body = ctx["body"]
        password = str(body.get("password") or "")
        confirm = str(body.get("confirm") or "").strip()
        if confirm != "注销":
            raise ApiError("请输入「注销」两个字确认", 400, "bad_confirm")
        if not password or not verify_password(password, self.user["password_hash"]):
            raise ApiError("密码不正确", 401, "bad_password")

        uid = int(self.user["id"])
        uname = self.user["username"]
        plans.expire_mixed_orders(uid)
        balance = wallet.balance(uid)

        with db.write_transaction() as conn:
            self._check_pending_balance_orders(conn, uid)
            paths = [r[0] for r in conn.execute(
                "SELECT storage_path FROM tasks WHERE user_id=? AND storage_path<>''", (uid,))]
            task_count = conn.execute("SELECT COUNT(*) FROM tasks WHERE user_id=?", (uid,)).fetchone()[0]
            tickets.delete_user_data(conn, uid)
            # 清掉与账号强相关的数据（任务行保留以便历史可追溯）
            for table in ("usage_ledger", "usage_charges", "download_logs", "grants",
                          "checkins", "lottery_records", "user_plans", "legal_acceptances",
                          "refunds", "messages"):
                try:
                    if table == "messages":
                        conn.execute("DELETE FROM messages WHERE sender_id=? OR receiver_id=?", (uid, uid))
                    elif table == "refunds":
                        conn.execute("DELETE FROM refunds WHERE user_id=?", (uid,))
                    else:
                        conn.execute(f"DELETE FROM {table} WHERE user_id=?", (uid,))
                except Exception:
                    pass
            conn.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
            if task_count:
                # 有历史任务：保留行，重命名释放用户名
                freed = f"{uname}（已注销{uid}）"
                conn.execute(
                    "UPDATE users SET enabled=0, deleted=1, username=?, plan_id=0, plan_name='',"
                    " plan_quota_bytes=0, plan_egress_bytes=0, plan_expires_at=0,"
                    " plan_started_at=0, plan_cycle_start=0, plan_egress_start=0,"
                    " balance_cents=0, email='', email_verified=0 WHERE id=?", (freed, uid))
                renamed = freed
            else:
                conn.execute("DELETE FROM users WHERE id=?", (uid,))
                renamed = ""
        cleaned = 0
        for pth in paths:
            try:
                shutil.rmtree(pth)
                cleaned += 1
            except OSError:
                pass
        db.audit("user.self_delete",
                 f"{uname}（余额 ¥{balance / 100:.2f}，任务 {task_count}，清理缓存 {cleaned}）",
                 actor_id=uid, actor_name=uname, ip=ctx.get("ip") or "")
        return {"ok": True, "data": {"deleted": True, "renamed": renamed,
                                     "tasks": task_count, "cleaned": cleaned,
                                     "balance_cents": balance}}

    @route("GET", r"/api/admin/invites", admin=True)
    def admin_invites(self, ctx):
        with db.db() as conn:
            rows = conn.execute("SELECT * FROM invites ORDER BY created_at DESC").fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["config"] = services.json_field(item["config"], {})
            item["expired"] = bool(item["expires_at"] and item["expires_at"] < time.time())
            out.append(item)
        return {"ok": True, "data": out}

    @route("POST", r"/api/admin/invites", admin=True)
    def admin_create_invite(self, ctx):
        body = ctx["body"]
        code = str(body.get("code") or "").strip().upper()
        if not code:
            code = secrets.token_hex(4).upper()
        if not re.fullmatch(r"[A-Z0-9]{4,20}", code):
            raise ApiError("邀请码只能包含字母和数字（4-20 位）", 400, "bad_code")
        max_uses = clamp_int(body.get("max_uses"), 1, 9999, 1)
        hours = clamp_int(body.get("expires_hours"), 0, 8760, 0)
        config = {}
        for key in ("allowed_providers", "quota_bytes", "egress_bytes", "quota_days",
                    "speed_kbps", "max_tasks", "retention_days"):
            value = body.get(key)
            if value in (None, "", []):
                continue
            if key == "allowed_providers":
                value = [str(p) for p in value
                         if p in ("quark", "baidu", "webdav", "pan123", "baidu_fnos")]
                if not value:
                    continue
            config[key] = value
        for key in ("quota_bytes", "egress_bytes"):
            if key in config:
                config[key] = parse_bytes(config[key])
        now = int(time.time())
        try:
            with db.db() as conn:
                conn.execute(
                    "INSERT INTO invites(code,created_by,max_uses,used,expires_at,enabled,config,created_at) "
                    "VALUES (?,?,?,0,?,1,?,?)",
                    (code, self.user["id"], max_uses,
                     now + hours * 3600 if hours else None,
                     json.dumps(config, ensure_ascii=False), now),
                )
        except Exception:
            raise ApiError("邀请码已存在", 409, "exists")
        db.audit("invite.create", code, actor_id=self.user["id"], actor_name=self.user["username"])
        return {"ok": True, "data": {"code": code, "max_uses": max_uses,
                                     "expires_at": now + hours * 3600 if hours else None}}

    @route("DELETE", r"/api/admin/invites/([A-Za-z0-9]+)", admin=True)
    def admin_delete_invite(self, ctx, code):
        with db.db() as conn:
            conn.execute("DELETE FROM invites WHERE code=?", (code.upper(),))
        db.audit("invite.delete", code, actor_id=self.user["id"], actor_name=self.user["username"])
        return {"ok": True}

    @route("GET", r"/api/admin/tasks", admin=True)
    def admin_tasks(self, ctx):
        status = ctx["query"].get("status", "")
        query = ctx["query"].get("q", "").strip()
        limit = clamp_int(ctx["query"].get("limit"), 1, 300, 100)
        offset = clamp_int(ctx["query"].get("offset"), 0, 1000000, 0)
        sql = ("SELECT t.*, u.username FROM tasks t LEFT JOIN users u ON u.id=t.user_id WHERE 1=1")
        args: list[Any] = []
        if status:
            sql += " AND t.status=?"
            args.append(status)
        if query:
            sql += " AND (t.title LIKE ? OR u.username LIKE ? OR t.source LIKE ?)"
            args.extend([f"%{query}%"] * 3)
        sql += " ORDER BY t.created_at DESC LIMIT ? OFFSET ?"
        args.extend([limit, offset])
        with db.db() as conn:
            rows = conn.execute(sql, args).fetchall()
        return {"ok": True, "data": [services.task_json(dict(r), admin=True) for r in rows]}

    @route("POST", r"/api/admin/tasks/([A-Za-z0-9]+)/retry", admin=True)
    def admin_retry_task(self, ctx, task_id):
        task = db.task_by_id(task_id)
        if not task:
            raise ApiError("任务不存在", 404, "not_found")
        if task["status"] in ("pending", "resolving", "transferring", "downloading", "ready"):
            raise ApiError("任务仍在进行或已就绪", 400, "bad_status")
        worker.cleanup_task(task_id)
        with db.db() as conn:
            conn.execute("DELETE FROM files WHERE task_id=?", (task_id,))
        db.update_task(task_id, status="pending", error="", error_code="", message="重新排队",
                       downloaded_bytes=0, total_bytes=0, file_count=0, speed_bps=0,
                       ready_at=None, expires_at=None)
        worker.submit(task_id)
        db.audit("task.retry", task["title"], actor_id=self.user["id"], actor_name=self.user["username"])
        return {"ok": True}

    @route("DELETE", r"/api/admin/tasks/([A-Za-z0-9]+)", admin=True)
    def admin_delete_task(self, ctx, task_id):
        task = db.task_by_id(task_id)
        if not task:
            raise ApiError("任务不存在", 404, "not_found")
        db.update_task(task_id, status="canceled", message="管理员删除", speed_bps=0)
        worker.cleanup_task(task_id)
        with db.db() as conn:
            conn.execute("DELETE FROM files WHERE task_id=?", (task_id,))
            conn.execute("DELETE FROM tasks WHERE id=?", (task_id,))
        db.audit("task.delete", task["title"], actor_id=self.user["id"],
                 actor_name=self.user["username"])
        return {"ok": True}

    @route("GET", r"/api/admin/update", admin=True)
    def admin_update_status(self, ctx):
        return {"ok": True, "data": updater.status()}

    @route("POST", r"/api/admin/update/install", admin=True)
    def admin_update_install(self, ctx):
        result = updater.install()
        if not result.get("ok"):
            raise ApiError(str(result.get("error") or "更新失败"), 502, "update_failed")
        db.audit("update.install", f"安装 v{result.get('version', '')}",
                 actor_id=self.user["id"], actor_name=self.user["username"], ip=ctx["ip"])
        return {"ok": True, "data": result}

    @route("GET", r"/api/admin/settings", admin=True)
    def admin_settings(self, ctx):
        return {"ok": True, "data": self._settings_payload()}

    @route("PUT", r"/api/admin/settings", admin=True)
    def admin_save_settings(self, ctx):
        body = ctx["body"]
        current = db.all_settings()
        updates: dict[str, Any] = {}
        string_fields = ("site_name", "announcement", "register_mode")
        for key in ("site_name", "announcement"):
            if key in body:
                updates[key] = str(body[key])[:200]
        if "register_mode" in body:
            mode = str(body["register_mode"])
            if mode not in ("closed", "invite", "open"):
                raise ApiError("注册模式无效", 400, "bad_mode")
            updates["register_mode"] = mode
        for key in ("default_quota_bytes", "default_speed_kbps", "max_storage_bytes",
                    "global_speed_kbps", "max_task_bytes"):
            if key in body:
                updates[key] = max(0, parse_bytes(body[key]))
        for key in ("default_max_tasks", "default_retention_days", "worker_concurrency"):
            if key in body:
                updates[key] = clamp_int(body[key], 0, 3650, int(current.get(key, 0) or 0))
        if "default_egress_bytes" in body:
            updates["default_egress_bytes"] = max(0, parse_bytes(body.get("default_egress_bytes")))
        if "default_allowed_providers" in body:
            raw = body.get("default_allowed_providers")
            if isinstance(raw, str):
                raw = [x for x in raw.replace(",", " ").split() if x]
            allowed = [str(p) for p in (raw or [])
                       if p in ("quark", "baidu", "webdav", "pan123", "baidu_fnos")]
            if not allowed:
                raise ApiError("默认可用网盘至少要选一个", 400, "bad_providers")
            updates["default_allowed_providers"] = allowed
        if "default_quota_days" in body:
            updates["default_quota_days"] = clamp_int(body.get("default_quota_days"), 0, 3650, 30)
        if "allow_user_delete" in body:
            updates["allow_user_delete"] = bool(body["allow_user_delete"])
        if "auto_update" in body:
            updates["auto_update"] = bool(body["auto_update"])
        for key in ("plans_enabled", "pay_manual_enabled", "pay_alipay_enabled",
                    "pay_wxpay_enabled"):
            if key in body:
                updates[key] = bool(body[key])
        for key in ("pay_currency", "pay_alipay_mode", "plan_default_days"):
            if key in body:
                updates[key] = str(body[key])[:32]
        for key in ("pay_alipay_app_id", "pay_alipay_gateway", "pay_wxpay_app_id",
                    "pay_wxpay_mch_id", "pay_notify_base"):
            if key in body:
                updates[key] = str(body[key] or "").strip()[:300]
        if "pay_manual_note" in body:
            updates["pay_manual_note"] = str(body["pay_manual_note"] or "")[:400]
        for key in ("pay_alipay_private_key", "pay_alipay_public_key", "pay_wxpay_api_key"):
            if key in body:
                value = str(body[key] or "").strip()
                if value and not value.startswith("****"):
                    updates[key] = value[:8000]
        for key in ("email_login_enabled", "email_use_default_whitelist", "register_email_verify"):
            if key in body:
                updates[key] = bool(body[key])
        if "email_verify_reward_bytes" in body:
            updates["email_verify_reward_bytes"] = max(0, parse_bytes(body.get("email_verify_reward_bytes")))
        if "email_verify_reward_egress_bytes" in body:
            updates["email_verify_reward_egress_bytes"] = max(0, parse_bytes(body.get("email_verify_reward_egress_bytes")))
        if "checkin_reward_min_bytes" in body:
            updates["checkin_reward_min_bytes"] = max(0, parse_bytes(body.get("checkin_reward_min_bytes")))
        if "checkin_reward_max_bytes" in body:
            updates["checkin_reward_max_bytes"] = max(0, parse_bytes(body.get("checkin_reward_max_bytes")))
        if "checkin_egress_min_bytes" in body:
            updates["checkin_egress_min_bytes"] = max(0, parse_bytes(body.get("checkin_egress_min_bytes")))
        if "checkin_egress_max_bytes" in body:
            updates["checkin_egress_max_bytes"] = max(0, parse_bytes(body.get("checkin_egress_max_bytes")))
        for key in ("checkin_enabled", "lottery_enabled"):
            if key in body:
                updates[key] = bool(body[key])
        for key in ("smtp_host", "smtp_user", "smtp_from", "smtp_from_name"):
            if key in body:
                updates[key] = str(body[key] or "").strip()[:200]
        if "smtp_security" in body:
            security = str(body["smtp_security"])
            if security not in ("ssl", "starttls", "none"):
                raise ApiError("SMTP 加密方式无效", 400, "bad_smtp")
            updates["smtp_security"] = security
        if "smtp_port" in body:
            updates["smtp_port"] = clamp_int(body.get("smtp_port"), 1, 65535, 465)
        if "smtp_password" in body:
            value = str(body["smtp_password"] or "")
            if value and not value.startswith("****"):
                updates["smtp_password"] = value[:200]
        if "email_domain_whitelist" in body:
            updates["email_domain_whitelist"] = str(body["email_domain_whitelist"] or "")[:4000]
        for key in ("email_code_ttl", "email_send_interval", "email_hour_limit",
                    "limit_ip_downloads", "limit_ip_submits", "limit_ip_emails",
                    "limit_window_minutes"):
            if key in body:
                updates[key] = clamp_int(body.get(key), 0, 100000, int(current.get(key, 0) or 0))
        if "storage_root" in body:
            path = str(body["storage_root"] or "").strip()
            if path:
                p = Path(path)
                if not p.is_absolute():
                    raise ApiError("存储目录必须是绝对路径", 400, "bad_path")
                try:
                    p.mkdir(parents=True, exist_ok=True)
                    probe = p / f".cs-write-{secrets.token_hex(4)}"
                    probe.write_bytes(b"ok")
                    probe.unlink()
                except OSError as exc:
                    raise ApiError(f"存储目录不可写: {exc}", 400, "bad_path")
            updates["storage_root"] = path
        for key, value in updates.items():
            db.set_setting(key, value)
        db.audit("settings.update", ",".join(updates.keys()), actor_id=self.user["id"],
                 actor_name=self.user["username"])
        note = ""
        if "worker_concurrency" in updates:
            note = "并发数修改将在应用重启后生效"
        return {"ok": True, "data": {**self._settings_payload(), "note": note}}

    @route("GET", r"/api/admin/logs", admin=True)
    def admin_logs(self, ctx):
        limit = clamp_int(ctx["query"].get("limit"), 1, 500, 200)
        with db.db() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_logs ORDER BY at DESC LIMIT ?", (limit,)
            ).fetchall()
        return {"ok": True, "data": [dict(r) for r in rows]}

    @route("POST", r"/api/admin/maintenance/cleanup", admin=True)
    def admin_cleanup(self, ctx):
        now = int(time.time())
        with db.db() as conn:
            rows = conn.execute(
                "SELECT * FROM tasks WHERE status='ready' AND expires_at IS NOT NULL AND expires_at<?",
                (now,),
            ).fetchall()
        count = 0
        for row in rows:
            task = dict(row)
            worker.cleanup_task(task["id"])
            db.update_task(task["id"], status="expired", message="已过期清理")
            count += 1
        db.audit("maintenance.cleanup", f"{count} tasks", actor_id=self.user["id"],
                 actor_name=self.user["username"])
        return {"ok": True, "data": {"cleaned": count}}

    # ------------------------------------------------------------------
    # internal helpers
    # ------------------------------------------------------------------
    @route("GET", r"/api/legal/registration", auth=False)
    def registration_legal_docs(self, ctx):
        docs = legal.documents()
        return {"ok": True, "data": docs if docs["enabled"] else {"enabled": False}}

    @route("GET", r"/api/legal")
    def legal_docs(self, ctx):
        return {"ok": True, "data": legal.status(self.user)}

    @route("POST", r"/api/legal/accept")
    def legal_accept(self, ctx):
        docs = legal.documents()
        if not docs["enabled"]:
            return {"ok": True, "data": {"accepted": True}}
        try:
            version = int(ctx["body"].get("version") or docs["version"])
        except (TypeError, ValueError):
            version = docs["version"]
        if version != docs["version"]:
            raise ApiError("协议已更新，请刷新后重新阅读", 409, "version_changed")
        legal.accept(self.user["id"], version, ctx["ip"])
        return {"ok": True, "data": {"accepted": True, "version": version}}

    @route("GET", r"/api/admin/legal", admin=True)
    def admin_legal(self, ctx):
        return {"ok": True, "data": legal.documents()}

    @route("PUT", r"/api/admin/legal", admin=True)
    def admin_legal_save(self, ctx):
        docs = legal.save(ctx["body"])
        db.audit("legal.update", f"v{docs['version']}", actor_id=self.user["id"],
                 actor_name=self.user["username"])
        return {"ok": True, "data": docs}

    # ------------------------------------------------------------------
    # vouchers (grants) & announcements
    # ------------------------------------------------------------------
    @route("GET", r"/api/grants")
    def my_grants(self, ctx):
        limits = services.effective_limits(self.user)
        return {"ok": True, "data": {
            "grants": grants.list_user_grants(self.user["id"]),
            "vouchers": limits["vouchers"],
            "voucher_total_bytes": limits["voucher_quota_bytes"],
            "voucher_used_bytes": limits["voucher_used_bytes"],
        }}

    @route("POST", r"/api/grants/(\d+)/claim")
    def grant_claim(self, ctx, gid):
        try:
            item = grants.claim(int(gid), self.user["id"])
        except ValueError as exc:
            raise ApiError(str(exc), 400, "bad_grant")
        return {"ok": True, "data": item}

    @route("POST", r"/api/grants/(\d+)/activate")
    def activate_grant(self, ctx, grant_id):
        try:
            item = grants.activate(int(grant_id), self.user["id"])
        except ValueError as exc:
            raise ApiError(str(exc), 400, "grant_error")
        db.audit("grant.activate", f"grant {grant_id}", actor_id=self.user["id"],
                 actor_name=self.user["username"], ip=ctx["ip"])
        return {"ok": True, "data": item}

    @route("GET", r"/api/announcements")
    def my_announcements(self, ctx):
        return {"ok": True, "data": grants.announcements_for(self.user["id"])}

    @route("GET", r"/api/announcements/all")
    def all_announcements(self, ctx):
        return {"ok": True, "data": grants.announcements_all(self.user["id"])}

    @route("POST", r"/api/announcements/(\d+)/dismiss")
    def dismiss_announcement(self, ctx, ann_id):
        try:
            grants.dismiss(self.user["id"], int(ann_id))
        except ValueError as exc:
            raise ApiError(str(exc), 404, "not_found")
        return {"ok": True}

    @route("GET", r"/api/admin/grants", admin=True)
    def admin_grants(self, ctx):
        return {"ok": True, "data": grants.list_grants(200)}

    @route("POST", r"/api/admin/users/(\d+)/grants", admin=True)
    def admin_grant_create(self, ctx, user_id):
        body = ctx["body"]
        user = self._user_by_id(int(user_id))
        if not user:
            raise ApiError("用户不存在", 404, "not_found")
        kind = str(body.get("kind") or "quota")
        if kind not in grants.KINDS:
            raise ApiError("券类型无效", 400, "bad_kind")
        bytes_total = max(0, parse_bytes(body.get("bytes")))
        amount_cents = max(0, int(round(float(body.get("amount") or 0) * 100)))
        speed_kbps = max(0, clamp_int(body.get("speed_kbps"), 0, 10 ** 7, 0))
        if kind == "speed" and not speed_kbps:
            raise ApiError("高速券请填写速度（KB/s）", 400, "bad_speed")
        if kind == "cash" and not amount_cents:
            raise ApiError("余额券请填写金额（元）", 400, "bad_amount")
        if kind != "cash" and not bytes_total:
            raise ApiError("请填写券的容量", 400, "bad_bytes")
        claim_days = clamp_int(body.get("claim_days"), 0, 3650, 0)
        active_days = clamp_int(body.get("active_days"), 0, 3650, 0)
        claim_until = int(time.time()) + claim_days * 86400 if claim_days else 0
        item = grants.create_grant(
            int(user_id), kind,
            title=str(body.get("title") or "").strip(),
            note=str(body.get("note") or "").strip(),
            bytes_total=bytes_total, speed_kbps=speed_kbps,
            amount_cents=amount_cents, claim_until=claim_until,
            active_days=active_days, created_by=self.user["id"])
        db.audit("grant.create", f"{user['username']} {kind}",
                 actor_id=self.user["id"], actor_name=self.user["username"])
        return {"ok": True, "data": item}

    @route("DELETE", r"/api/admin/grants/(\d+)", admin=True)
    def admin_grant_delete(self, ctx, grant_id):
        grants.delete_grant(int(grant_id), self.user["id"])
        return {"ok": True}

    @route("GET", r"/api/admin/announcements", admin=True)
    def admin_announcements(self, ctx):
        return {"ok": True, "data": grants.list_announcements(admin=True)}

    @route("POST", r"/api/admin/announcements", admin=True)
    def admin_announcement_create(self, ctx):
        try:
            item = grants.save_announcement(ctx["body"])
        except ValueError as exc:
            raise ApiError(str(exc), 400, "bad_announcement")
        db.audit("announcement.create", item["title"], actor_id=self.user["id"],
                 actor_name=self.user["username"])
        return {"ok": True, "data": item}

    @route("PUT", r"/api/admin/announcements/(\d+)", admin=True)
    def admin_announcement_update(self, ctx, ann_id):
        try:
            item = grants.save_announcement(ctx["body"], int(ann_id))
        except ValueError as exc:
            raise ApiError(str(exc), 400, "bad_announcement")
        return {"ok": True, "data": item}

    @route("DELETE", r"/api/admin/announcements/(\d+)", admin=True)
    def admin_announcement_delete(self, ctx, ann_id):
        grants.delete_announcement(int(ann_id))
        return {"ok": True}

    # ------------------------------------------------------------------
    # plans & payments
    # ------------------------------------------------------------------
    def _pay_channels(self, *, topup=False, settings=None) -> list[str]:
        settings = settings if settings is not None else db.all_settings()
        if not topup and not settings.get("plans_enabled"):
            return []
        channels = []
        if settings.get("pay_manual_enabled", True):
            channels.append("manual")
        if settings.get("pay_alipay_enabled") and settings.get("pay_alipay_app_id") \
                and settings.get("pay_alipay_private_key"):
            channels.append("alipay")
        if settings.get("pay_wxpay_enabled") and settings.get("pay_wxpay_app_id") \
                and settings.get("pay_wxpay_mch_id") and settings.get("pay_wxpay_api_key"):
            channels.append("wxpay")
        if not topup and wallet.balance(self.user["id"]) > 0:
            channels.append("balance")
        return channels

    def _notify_base(self, ctx) -> str:
        settings = db.all_settings()
        base = str(settings.get("pay_notify_base") or "").strip().rstrip("/")
        if base:
            return base
        host = ctx["handler"].headers.get("Host") or "127.0.0.1:19021"
        proto = ctx["handler"].headers.get("X-Forwarded-Proto") or "http"
        return f"{proto}://{host}"

    @route("GET", r"/api/plans")
    def plan_catalog(self, ctx):
        plans.expire_mixed_orders(self.user['id'])
        settings = db.all_settings()
        if not settings.get("plans_enabled"):
            return {"ok": True, "data": {"enabled": False, "plans": [], "channels": [],
                                         "currency": settings.get("pay_currency", "CNY"),
                                         "plan": plans.plan_status(self.user),
                                         "orders": plans.user_orders(self.user["id"], 5),
                                         "pending_orders": len([o for o in plans.user_orders(self.user["id"], 20)
                                                                if o["status"] == "pending"])}}
        rows = plans.list_plans(enabled_only=True)
        return {"ok": True, "data": {
            "enabled": True,
            "plans": [plans.plan_json(r) for r in rows],
            "channels": self._pay_channels(),
            "balance_cents": wallet.balance(self.user['id']),
            "currency": settings.get("pay_currency", "CNY"),
            "manual_note": settings.get("pay_manual_note", ""),
            "pending_orders": len([o for o in plans.user_orders(self.user["id"], 20)
                                   if o["status"] == "pending"]),
            "plan": plans.plan_status(self.user),
            "usage": services.usage_summary(self.user),
            "orders": plans.user_orders(self.user["id"], 5),
        }}

    # ------------------------------------------------------------------
    # wallet (余额) & refunds (退款)
    # ------------------------------------------------------------------
    @route("GET", r"/api/wallet")
    def my_wallet(self, ctx):
        plans.expire_mixed_orders(self.user['id'])
        pending = [o for o in wallet.pending_topups(200)
                   if int(o["user_id"]) == int(self.user["id"]) and o["status"] == "pending"]
        return {"ok": True, "data": {
            "balance_cents": wallet.balance(self.user["id"]),
            "balance": payments.money(wallet.balance(self.user["id"])),
            "txns": wallet.txns(self.user["id"], 50),
            "pending_topups": [plans.order_json(o) for o in pending],
            "channels": self._pay_channels(topup=True),
        }}

    @route("POST", r"/api/wallet/topup")
    def wallet_topup(self, ctx):
        settings = db.all_settings()
        body = ctx["body"]
        try:
            cents = int(round(float(body.get("amount") or 0) * 100))
        except (TypeError, ValueError):
            raise ApiError("金额格式不正确", 400, "bad_amount")
        channel = str(body.get("channel") or "manual")
        if channel not in self._pay_channels(topup=True, settings=settings):
            raise ApiError("该充值方式暂不可用", 400, "channel_unavailable")
        try:
            order = wallet.create_topup(self.user["id"], cents, channel)
        except ValueError as exc:
            raise ApiError(str(exc), 400, "bad_amount")
        if channel == "manual":
            qrs = []
            for kind in ("wechat", "alipay"):
                if str(settings.get(f"pay_qr_{kind}") or ""):
                    qrs.append({"kind": kind, "url": f"/api/pay-qr/{kind}",
                                "label": "微信收款码" if kind == "wechat" else "支付宝收款码"})
            out = plans.order_json(order)
            out["qrs"] = qrs
            out["message"] = payments.manual_instructions(settings.get("pay_manual_note", ""))
            return {"ok": True, "data": out}
        subject = f"余额充值 {payments.money(cents)}"
        try:
            out = self._start_payment(order, channel, subject, settings,
                                      self._notify_base(ctx), ctx["ip"])
        except (payments.AlipayError, payments.WxpayError, RuntimeError) as exc:
            plans.close_order(order["order_no"])
            raise ApiError(f"创建支付失败：{exc}", 502, "pay_failed")
        return {"ok": True, "data": out}

    # ------------------------------------------------------------------
    # 每日签到 / 每日抽奖
    # ------------------------------------------------------------------
    @route("GET", r"/api/checkin")
    def checkin(self, ctx):
        settings = db.all_settings()
        return {"ok": True, "data": {
            "enabled": bool(settings.get("checkin_enabled", True)),
            **daily.checkin_status(self.user["id"]),
        }}

    @route("POST", r"/api/checkin")
    def checkin_do(self, ctx):
        settings = db.all_settings()
        if not settings.get("checkin_enabled", True):
            raise ApiError("签到功能未开放", 403, "disabled")
        try:
            item = daily.do_checkin(self.user["id"])
        except ValueError as exc:
            raise ApiError(str(exc), 400, "already")
        return {"ok": True, "data": item}

    @route("GET", r"/api/lottery")
    def lottery(self, ctx):
        settings = db.all_settings()
        return {"ok": True, "data": {
            "enabled": bool(settings.get("lottery_enabled", True)),
            **daily.lottery_status(self.user["id"]),
        }}

    @route("POST", r"/api/lottery")
    def lottery_do(self, ctx):
        settings = db.all_settings()
        if not settings.get("lottery_enabled", True):
            raise ApiError("抽奖功能未开放", 403, "disabled")
        try:
            item = daily.do_lottery(self.user["id"])
        except ValueError as exc:
            raise ApiError(str(exc), 400, "already")
        return {"ok": True, "data": item}

    @route("GET", r"/api/admin/lottery-prizes", admin=True)
    def admin_lottery_prizes(self, ctx):
        return {"ok": True, "data": daily.list_prizes(False)}

    @route("PUT", r"/api/admin/lottery-prizes", admin=True)
    def admin_lottery_prizes_save(self, ctx):
        items = ctx["body"].get("prizes") if isinstance(ctx["body"], dict) else ctx["body"]
        if not isinstance(items, list):
            raise ApiError("奖项格式不正确", 400, "bad_prizes")
        return {"ok": True, "data": daily.save_prizes(items)}

    # ------------------------------------------------------------------
    # 站内私信
    # ------------------------------------------------------------------
    @route("GET", r"/api/messages")
    def my_messages(self, ctx):
        return {"ok": True, "data": {
            "messages": messages.inbox(self.user["id"], 100),
            "unread": messages.unread_count(self.user["id"]),
        }}

    @route("POST", r"/api/messages/(\d+)/read")
    def message_read(self, ctx, mid):
        messages.mark_read(self.user["id"], int(mid))
        return {"ok": True}

    @route("POST", r"/api/messages/read-all")
    def messages_read_all(self, ctx):
        messages.mark_all_read(self.user["id"])
        return {"ok": True}

    @route("POST", r"/api/admin/users/(\d+)/message", admin=True)
    def admin_send_message(self, ctx, user_id):
        user = self._user_by_id(int(user_id))
        if not user:
            raise ApiError("用户不存在", 404, "not_found")
        body = ctx["body"]
        gift = None
        balance = body.get("gift_balance")
        quota = body.get("gift_quota")
        egress = body.get("gift_egress")
        voucher = body.get("gift_voucher")
        if balance or quota or egress or voucher:
            gift = {
                "balance_cents": int(round(float(balance or 0) * 100)),
                "bytes": int(round(float(quota or 0) * 1073741824)),
                "egress_bytes": int(round(float(egress or 0) * 1073741824)),
                "voucher": voucher if isinstance(voucher, dict) else None,
            }
        try:
            item = messages.send(self.user["id"], int(user_id),
                                 str(body.get("title") or ""),
                                 str(body.get("body") or ""), gift=gift)
        except ValueError as exc:
            raise ApiError(str(exc), 400, "bad_message")
        return {"ok": True, "data": item}

    @route("POST", r"/api/refunds")
    def create_refund(self, ctx):
        try:
            item = wallet.request_refund(
                self.user["id"], str(ctx["body"].get("order_no") or ""),
                str(ctx["body"].get("reason") or ""),
                str(ctx["body"].get("refund_method") or "balance"),
                str(ctx["body"].get("qr_account") or ""))
        except ValueError as exc:
            raise ApiError(str(exc), 400, "bad_refund")
        return {"ok": True, "data": item}

    @route("GET", r"/api/refunds")
    def my_refunds(self, ctx):
        return {"ok": True, "data": wallet.list_refunds(self.user["id"], 50)}

    @route("POST", r"/api/admin/users/(\d+)/balance", admin=True)
    def admin_balance_adjust(self, ctx, user_id):
        user = self._user_by_id(int(user_id))
        if not user:
            raise ApiError("用户不存在", 404, "not_found")
        try:
            cents = int(round(float(ctx["body"].get("amount") or 0) * 100))
        except (TypeError, ValueError):
            raise ApiError("金额格式不正确", 400, "bad_amount")
        note = str(ctx["body"].get("note") or "").strip()
        if cents == 0:
            raise ApiError("金额不能为 0", 400, "bad_amount")
        try:
            if cents > 0:
                wallet.credit(int(user_id), cents, "adjust", note or "管理员增加余额",
                              ref=f"admin:{self.user['id']}")
            else:
                wallet.debit(int(user_id), -cents, "adjust", note or "管理员扣减余额",
                             ref=f"admin:{self.user['id']}")
        except ValueError as exc:
            raise ApiError(str(exc), 400, "bad_amount")
        return {"ok": True, "data": {"balance_cents": wallet.balance(int(user_id)),
                                     "balance": payments.money(wallet.balance(int(user_id)))}}

    @route("GET", r"/api/admin/refunds", admin=True)
    def admin_refunds(self, ctx):
        return {"ok": True, "data": wallet.list_refunds(None, 200)}

    @route("POST", r"/api/admin/refunds/(\d+)/(approve|reject|confirm)", admin=True)
    def admin_refund_handle(self, ctx, refund_id, action):
        note = str(ctx["body"].get("note") or "")
        try:
            item = wallet.handle_refund(int(refund_id), action != "reject", note, self.user["id"],
                                        confirm_external=(action == "confirm"))
        except ValueError as exc:
            raise ApiError(str(exc), 400, "bad_refund")
        try:
            if item["status"] in ("approved", "rejected"):
                messages.send_refund_notice(int(item["user_id"]), item["order_no"],
                                            item["amount"], item["status"], note)
        except Exception:
            pass
        return {"ok": True, "data": item}

    @route("GET", r"/api/admin/topups", admin=True)
    def admin_topups(self, ctx):
        return {"ok": True, "data": wallet.pending_topups(200)}

    @route("POST", r"/api/admin/topups/([A-Za-z0-9]+)/(paid|cancel)", admin=True)
    def admin_topup_handle(self, ctx, order_no, action):
        row = plans.get_order(order_no)
        if not row or row.get("kind") != "topup":
            raise ApiError("充值订单不存在", 404, "not_found")
        if action == "cancel":
            plans.close_order(order_no)
            return {"ok": True}
        try:
            result = plans.mark_paid(order_no, trade_no=f"admin:{self.user['id']}")
        except ValueError as exc:
            raise ApiError(str(exc), 409, "settlement_failed")
        if not result or result["status"] != "paid":
            raise ApiError("该订单无法确认到账", 409, "settlement_failed")
        return {"ok": True, "data": result}

    @route("POST", r"/api/orders")
    def create_order(self, ctx):
        settings = db.all_settings()
        if not settings.get("plans_enabled"):
            raise ApiError("本站暂未开放套餐购买", 403, "plans_disabled")
        body = ctx["body"]
        try:
            plan_id = int(body.get("plan_id") or 0)
        except (TypeError, ValueError):
            plan_id = 0
        row = plans.get_plan(plan_id)
        if not row or not row["enabled"]:
            raise ApiError("套餐不存在或已下架", 404, "plan_missing")
        channel = str(body.get("channel") or "").strip()
        plans.expire_mixed_orders(self.user['id'])
        available = self._pay_channels(settings=settings)
        if channel not in available:
            raise ApiError("该支付方式暂不可用", 400, "channel_unavailable")
        try:
            quantity = int(body.get("quantity") or 1)
        except (TypeError, ValueError):
            quantity = 1
        quantity = max(1, min(99, quantity))
        plan = plans.plan_json(row)
        applied = body.get('balance_applied_cents', 0)
        if type(applied) is not int or applied < 0 or (applied and channel != 'manual'):
            raise ApiError('余额抵扣仅支持扫码转账，且金额必须有效', 400, 'bad_balance_amount')
        if channel == "balance":
            try:
                order = plans.purchase_with_balance(self.user, row, quantity=quantity)
            except ValueError as exc:
                raise ApiError(str(exc), 400, "purchase_failed")
            return {"ok": True, "data": order}
        try:
            order = plans.create_order(self.user, row, channel, quantity=quantity,
                                       balance_applied_cents=applied)
        except ValueError as exc:
            raise ApiError(str(exc), 400, 'purchase_failed')
        notify_base = self._notify_base(ctx)
        try:
            if channel == "manual":
                order["message"] = payments.manual_instructions(settings.get("pay_manual_note", ""))
                qrs = []
                for kind in ("wechat", "alipay"):
                    if str(settings.get(f"pay_qr_{kind}") or ""):
                        qrs.append({"kind": kind, "url": f"/api/pay-qr/{kind}",
                                    "label": "微信收款码" if kind == "wechat" else "支付宝收款码"})
                order["qrs"] = qrs
            elif channel == "alipay":
                mode = str(settings.get("pay_alipay_mode") or "page")
                order["pay_url"] = payments.alipay_pay_url(
                    {"app_id": settings.get("pay_alipay_app_id"),
                     "private_key": settings.get("pay_alipay_private_key"),
                     "gateway": settings.get("pay_alipay_gateway")},
                    order_no=order["order_no"],
                    subject=f"{settings.get('site_name', '云盘共享')} · {plan['name']}",
                    amount_cents=order["amount_cents"],
                    notify_url=f"{notify_base}/api/pay/alipay/notify",
                    return_url=f"{notify_base}/api/pay/return",
                    mode=mode)
                self._set_order_pay_url(order["order_no"], pay_url=order["pay_url"])
            elif channel == "wxpay":
                code_url = payments.wxpay_native(
                    {"app_id": settings.get("pay_wxpay_app_id"),
                     "mch_id": settings.get("pay_wxpay_mch_id"),
                     "api_key": settings.get("pay_wxpay_api_key")},
                    order_no=order["order_no"],
                    description=f"{settings.get('site_name', '云盘共享')}-{plan['name']}",
                    amount_cents=order["amount_cents"],
                    notify_url=f"{notify_base}/api/pay/wxpay/notify",
                    client_ip=ctx["ip"])
                order["code_url"] = code_url
                self._set_order_pay_url(order["order_no"], code_url=code_url)
        except (payments.AlipayError, payments.WxpayError, RuntimeError) as exc:
            plans.close_order(order["order_no"])
            raise ApiError(f"创建支付失败：{exc}", 502, "pay_failed")
        db.audit("order.create", f"{plan['name']} {order['channel']}", actor_id=self.user["id"],
                 actor_name=self.user["username"], ip=ctx["ip"])
        return {"ok": True, "data": order}

    def _start_payment(self, order: dict[str, Any], channel: str, subject: str,
                       settings: dict[str, Any], notify_base: str, client_ip: str = "") -> dict[str, Any]:
        """Build the alipay / wxpay payload for an existing pending order."""
        if channel == "alipay":
            mode = str(settings.get("pay_alipay_mode") or "page")
            pay_url = payments.alipay_pay_url(
                {"app_id": settings.get("pay_alipay_app_id"),
                 "private_key": settings.get("pay_alipay_private_key"),
                 "gateway": settings.get("pay_alipay_gateway")},
                order_no=order["order_no"], subject=subject,
                amount_cents=int(order["amount_cents"]),
                notify_url=f"{notify_base}/api/pay/alipay/notify",
                return_url=f"{notify_base}/api/pay/return", mode=mode)
            self._set_order_pay_url(order["order_no"], pay_url=pay_url)
            order["pay_url"] = pay_url
        elif channel == "wxpay":
            code_url = payments.wxpay_native(
                {"app_id": settings.get("pay_wxpay_app_id"),
                 "mch_id": settings.get("pay_wxpay_mch_id"),
                 "api_key": settings.get("pay_wxpay_api_key")},
                order_no=order["order_no"], description=subject,
                amount_cents=int(order["amount_cents"]),
                notify_url=f"{notify_base}/api/pay/wxpay/notify", client_ip=client_ip)
            self._set_order_pay_url(order["order_no"], code_url=code_url)
            order["code_url"] = code_url
        return plans.order_json(wallet.get_order(order["order_no"])) | {
            k: order[k] for k in ("pay_url", "code_url") if order.get(k)}

    def _set_order_pay_url(self, order_no: str, pay_url: str = "", code_url: str = "") -> None:
        with db.db() as conn:
            if pay_url:
                conn.execute("UPDATE orders SET pay_url=? WHERE order_no=?", (pay_url, order_no))
            if code_url:
                conn.execute("UPDATE orders SET code_url=? WHERE order_no=?", (code_url, order_no))

    @route("GET", r"/api/orders")
    def list_orders(self, ctx):
        plans.expire_mixed_orders(self.user['id'])
        settings = db.all_settings()
        items = plans.user_orders(self.user["id"], 20)
        for it in items:
            # 按订单渠道 + 商户配置给出可用退款方式
            it["refund_methods"] = wallet.refund_methods(it, settings)
        return {"ok": True, "data": items}

    @route("POST", r"/api/orders/([A-Za-z0-9]+)/cancel")
    def cancel_order(self, ctx, order_no):
        row = plans.get_order(order_no)
        if not row or int(row["user_id"]) != int(self.user["id"]):
            raise ApiError("订单不存在", 404, "not_found")
        if not plans.close_order(order_no, status='canceled', user_id=int(self.user['id'])):
            raise ApiError("该订单不能取消", 400, "bad_status")
        db.audit("order.cancel", order_no, actor_id=self.user["id"],
                 actor_name=self.user["username"])
        return {"ok": True}

    @route("GET", r"/api/orders/([A-Za-z0-9]+)")
    def order_status(self, ctx, order_no):
        row = plans.get_order(order_no)
        if not row or (int(row["user_id"]) != int(self.user["id"])
                       and self.user["role"] != "admin"):
            raise ApiError("订单不存在", 404, "not_found")
        if row['status'] == 'pending' and row['balance_applied_cents'] and row['expires_at'] <= int(time.time()):
            plans.close_order(order_no, status='expired')
            row = plans.get_order(order_no)
        data = plans.order_json(row)
        if row["status"] == "pending" and row["channel"] == "manual":
            settings = db.all_settings()
            qrs = []
            for kind in ("wechat", "alipay"):
                if str(settings.get(f"pay_qr_{kind}") or ""):
                    qrs.append({"kind": kind, "url": f"/api/pay-qr/{kind}",
                                "label": "微信收款码" if kind == "wechat" else "支付宝收款码"})
            data["qrs"] = qrs
            data["message"] = payments.manual_instructions(settings.get("pay_manual_note", ""))
        if row["status"] == "paid":
            user = self._user_by_id(self.user["id"])
            data["plan"] = plans.plan_status(user or self.user)
        return {"ok": True, "data": data}

    @route("POST", r"/api/pay/alipay/notify", auth=False, csrf=False)
    def alipay_notify(self, ctx):
        raw = self._read_raw(ctx["handler"])
        form = {k: v[-1] for k, v in urllib.parse.parse_qs(raw.decode("utf-8", "replace"),
                                                           keep_blank_values=True).items()}
        settings = db.all_settings()
        ok = payments.alipay_verify_notify(
            {"public_key": settings.get("pay_alipay_public_key")}, form)
        if ok:
            plans.mark_paid(str(form.get("out_trade_no") or ""),
                            trade_no=str(form.get("trade_no") or ""), raw=raw[:4000])
        return self._raw_reply(ctx["handler"], "success" if ok else "fail")

    @route("POST", r"/api/pay/wxpay/notify", auth=False, csrf=False)
    def wxpay_notify(self, ctx):
        raw = self._read_raw(ctx["handler"])
        settings = db.all_settings()
        ok, data = payments.wxpay_verify_notify(
            {"api_key": settings.get("pay_wxpay_api_key")},
            raw.decode("utf-8", "replace"))
        if ok:
            plans.mark_paid(str(data.get("out_trade_no") or ""),
                            trade_no=str(data.get("transaction_id") or ""), raw=raw[:4000])
        reply = ("<xml><return_code><![CDATA[SUCCESS]]></return_code>"
                 "<return_msg><![CDATA[OK]]></return_msg></xml>" if ok else
                 "<xml><return_code><![CDATA[FAIL]]></return_code></xml>")
        return self._raw_reply(ctx["handler"], reply, ctype="application/xml; charset=utf-8")

    @route("GET", r"/api/pay/return", auth=False, csrf=False)
    def pay_return(self, ctx):
        handler = ctx["handler"]
        handler.send_response(302)
        handler.send_header("Location", "/#/plans?paid=1")
        handler.send_header("Content-Length", "0")
        handler.end_headers()
        return STREAMED

    @route("POST", r"/api/admin/pay-qr", admin=True)
    def admin_pay_qr_upload(self, ctx):
        body = ctx["body"]
        kind = str(body.get("kind") or "").strip()
        if kind not in ("wechat", "alipay"):
            raise ApiError("不支持的收款码类型", 400, "bad_kind")
        raw = str(body.get("data") or "")
        if not raw.startswith("data:image/"):
            raise ApiError("请上传图片文件", 400, "bad_image")
        try:
            head, payload = raw.split(",", 1)
            mime = head[5:].split(";")[0].lower()
            data = base64.b64decode(payload, validate=True)
        except Exception:
            raise ApiError("图片解析失败", 400, "bad_image")
        if mime not in ("image/png", "image/jpeg", "image/webp"):
            raise ApiError("只支持 PNG / JPEG / WebP", 400, "bad_image")
        if len(data) > 3 * 1024 * 1024:
            raise ApiError("图片不能超过 3 MB", 400, "too_large")
        if not (data.startswith(b"\x89PNG") or data.startswith(b"\xff\xd8")
                or data.startswith(b"RIFF")):
            raise ApiError("图片内容不合法", 400, "bad_image")
        ext = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}[mime]
        folder = Path(cfg().data_dir) / "payqr"
        folder.mkdir(parents=True, exist_ok=True)
        name = f"{kind}-{secrets.token_hex(6)}.{ext}"
        target = folder / name
        target.write_bytes(data)
        os.chmod(target, 0o644)
        old = str(db.get_setting(f"pay_qr_{kind}", "") or "")
        db.set_setting(f"pay_qr_{kind}", name)
        if old and old != name:
            (folder / old).unlink(missing_ok=True)
        db.audit("payqr.upload", kind, actor_id=self.user["id"],
                 actor_name=self.user["username"])
        return {"ok": True, "data": {"kind": kind, "url": f"/api/pay-qr/{kind}"}}

    @route("DELETE", r"/api/admin/pay-qr/(wechat|alipay)", admin=True)
    def admin_pay_qr_delete(self, ctx, kind):
        old = str(db.get_setting(f"pay_qr_{kind}", "") or "")
        db.set_setting(f"pay_qr_{kind}", "")
        if old:
            (Path(cfg().data_dir) / "payqr" / old).unlink(missing_ok=True)
        return {"ok": True}

    @route("GET", r"/api/pay-qr/(wechat|alipay)")
    def pay_qr(self, ctx, kind):
        path = self._pay_qr_path(kind)
        data = path.read_bytes()
        ctype = "image/png" if data.startswith(b"\x89PNG") else \
            "image/jpeg" if data.startswith(b"\xff\xd8") else "image/webp"
        handler = ctx["handler"]
        handler.send_response(200)
        handler.send_header("Content-Type", ctype)
        handler.send_header("Content-Length", str(len(data)))
        handler.send_header("Cache-Control", "private, max-age=300")
        handler.end_headers()
        handler.wfile.write(data)
        return STREAMED

    @route("GET", r"/api/admin/plans", admin=True)
    def admin_plans(self, ctx):
        return {"ok": True, "data": [plans.plan_json(r, admin=True)
                                     for r in plans.list_plans()]}

    def _plan_from_body(self, body: dict) -> dict[str, Any]:
        name = str(body.get("name") or "").strip()[:60]
        if not name:
            raise ApiError("请填写套餐名称", 400, "bad_plan")
        try:
            price_cents = int(round(float(body.get("price") or 0) * 100))
        except (TypeError, ValueError):
            raise ApiError("价格格式不正确", 400, "bad_plan")
        if price_cents < 0:
            raise ApiError("价格不能为负", 400, "bad_plan")
        providers = [str(p) for p in (body.get("allowed_providers") or [])
                     if p in ("quark", "baidu", "webdav", "pan123", "baidu_fnos")]
        features = [str(x).strip()[:80] for x in (body.get("features") or []) if str(x).strip()][:8]
        return {
            "name": name,
            "subtitle": str(body.get("subtitle") or "").strip()[:100],
            "price_cents": price_cents,
            "duration_days": clamp_int(body.get("duration_days"), 0, 36500, 30),
            "quota_bytes": max(0, parse_bytes(body.get("quota_bytes"))),
            "quota_days": clamp_int(body.get("quota_days"), -1, 3650, 0),
            "egress_bytes": max(0, parse_bytes(body.get("egress_bytes"))),
            "egress_days": clamp_int(body.get("egress_days"), -1, 3650, 0),
            "speed_kbps": max(0, clamp_int(body.get("speed_kbps"), 0, 10 ** 7, 0)),
            "max_tasks": clamp_int(body.get("max_tasks"), 0, 100, 0),
            "retention_days": clamp_int(body.get("retention_days"), 1, 3650, 7),
            "allowed_providers": providers,
            "features": features,
            "badge": str(body.get("badge") or "").strip()[:20],
            "category": str(body.get("category") or "").strip()[:30],
            "enabled": bool(body.get("enabled", True)),
            "sort": clamp_int(body.get("sort"), 0, 9999, 0),
        }

    @route("POST", r"/api/admin/plans", admin=True)
    def admin_plan_create(self, ctx):
        values = self._plan_from_body(ctx["body"])
        now = int(time.time())
        with db.db() as conn:
            cur = conn.execute(
                "INSERT INTO plans(name,subtitle,price_cents,duration_days,quota_bytes,"
                "quota_days,egress_bytes,egress_days,speed_kbps,max_tasks,retention_days,"
                "allowed_providers,features,badge,category,enabled,sort,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (values["name"], values["subtitle"], values["price_cents"],
                 values["duration_days"], values["quota_bytes"], values["quota_days"],
                 values["egress_bytes"], values["egress_days"], values["speed_kbps"],
                 values["max_tasks"], values["retention_days"],
                 json.dumps(values["allowed_providers"], ensure_ascii=False),
                  json.dumps(values["features"], ensure_ascii=False), values["badge"], values["category"],
                 int(values["enabled"]), values["sort"], now, now))
            plan_id = cur.lastrowid
        db.audit("plan.create", values["name"], actor_id=self.user["id"],
                 actor_name=self.user["username"])
        return {"ok": True, "data": plans.plan_json(plans.get_plan(plan_id), admin=True)}

    @route("PUT", r"/api/admin/plans/(\d+)", admin=True)
    def admin_plan_update(self, ctx, plan_id):
        if not plans.get_plan(int(plan_id)):
            raise ApiError("套餐不存在", 404, "not_found")
        body = ctx["body"]
        fields: dict[str, Any] = {}
        if len(body) == 1 and "enabled" in body:
            fields["enabled"] = int(bool(body["enabled"]))
        else:
            values = self._plan_from_body(body)
            fields = {
                "name": values["name"], "subtitle": values["subtitle"],
                "price_cents": values["price_cents"],
                "duration_days": values["duration_days"],
                "quota_bytes": values["quota_bytes"],
                "quota_days": values["quota_days"],
                "egress_bytes": values["egress_bytes"],
                "egress_days": values["egress_days"],
                "speed_kbps": values["speed_kbps"],
                "max_tasks": values["max_tasks"],
                "retention_days": values["retention_days"],
                "allowed_providers": json.dumps(values["allowed_providers"], ensure_ascii=False),
                "features": json.dumps(values["features"], ensure_ascii=False),
                "badge": values["badge"], "category": values["category"],
                "enabled": int(values["enabled"]),
                "sort": values["sort"],
            }
        fields["updated_at"] = int(time.time())
        assignments = ", ".join(f"{k}=?" for k in fields)
        with db.db() as conn:
            conn.execute(f"UPDATE plans SET {assignments} WHERE id=?",
                         (*fields.values(), int(plan_id)))
        db.audit("plan.update", str(plan_id), actor_id=self.user["id"],
                 actor_name=self.user["username"])
        return {"ok": True, "data": plans.plan_json(plans.get_plan(int(plan_id)), admin=True)}

    @route("DELETE", r"/api/admin/plans/(\d+)", admin=True)
    def admin_plan_delete(self, ctx, plan_id):
        with db.db() as conn:
            conn.execute("DELETE FROM plans WHERE id=?", (int(plan_id),))
        db.audit("plan.delete", str(plan_id), actor_id=self.user["id"],
                 actor_name=self.user["username"])
        return {"ok": True}

    @route("GET", r"/api/admin/orders", admin=True)
    def admin_orders(self, ctx):
        plans.expire_mixed_orders()
        with db.db() as conn:
            rows = conn.execute(
                "SELECT o.*, u.username FROM orders o LEFT JOIN users u ON u.id=o.user_id "
                "ORDER BY o.id DESC LIMIT 200").fetchall()
        data = []
        for r in rows:
            item = plans.order_json(r)
            item["username"] = r["username"] or ""
            data.append(item)
        return {"ok": True, "data": data}

    @route("POST", r"/api/admin/orders/([A-Za-z0-9]+)/paid", admin=True)
    def admin_order_paid(self, ctx, order_no):
        order = plans.get_order(order_no)
        if not order:
            raise ApiError("订单不存在", 404, "not_found")
        try:
            result = plans.mark_paid(order_no, trade_no="MANUAL", raw="marked by admin",
                                     manual_received_cents=ctx['body'].get('external_amount_cents'))
        except ValueError as exc:
            raise ApiError(str(exc), 409, "settlement_failed")
        if not result or result["status"] != "paid":
            raise ApiError("该订单无法确认收款", 409, "settlement_failed")
        db.audit("order.manual_paid", order_no, actor_id=self.user["id"],
                 actor_name=self.user["username"])
        return {"ok": True, "data": result}

    @route("POST", r"/api/admin/orders/([A-Za-z0-9]+)/close", admin=True)
    def admin_order_close(self, ctx, order_no):
        if not plans.close_order(order_no):
            raise ApiError('该订单不能关闭', 400, 'bad_status')
        return {"ok": True}

    def _read_raw(self, handler) -> bytes:
        try:
            length = int(handler.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        return handler.rfile.read(min(length, 1024 * 1024)) if length else b""

    def _raw_reply(self, handler, text: str, status: int = 200,
                   ctype: str = "text/plain; charset=utf-8"):
        raw = text.encode("utf-8")
        handler.send_response(status)
        handler.send_header("Content-Type", ctype)
        handler.send_header("Content-Length", str(len(raw)))
        handler.end_headers()
        handler.wfile.write(raw)
        return STREAMED

    def _pending_order_count(self, user: dict) -> tuple[int, int]:
        """(自己待支付的在线订单, 全站待审核订单[仅管理员])."""
        with db.db() as conn:
            own = conn.execute(
                "SELECT COUNT(*) FROM orders WHERE status='pending' AND user_id=? "
                "AND channel IN ('alipay','wxpay')", (user["id"],)).fetchone()
            review = 0
            if user["role"] == "admin":
                review = conn.execute(
                    "SELECT COUNT(*) FROM orders WHERE status='pending'").fetchone()[0]
        return int(own[0] or 0), int(review or 0)

    def _me_payload(self, user: dict) -> dict[str, Any]:
        plans.expire_mixed_orders(user['id'])
        settings = db.all_settings()
        usage = services.usage_summary(user)
        docs = legal.status(user, settings)
        pending_own, pending_review = self._pending_order_count(user)
        return {
            "user": services.public_user(user),
            "usage": usage,
            "is_admin": user["role"] == "admin",
            "site_name": settings.get("site_name", "云盘共享"),
            "announcement": settings.get("announcement", ""),
            "providers": services.available_providers(user),
            "provider_meta": PROVIDER_META,
            "webdav_accounts": services.webdav_accounts_for(user),
            "allow_user_delete": bool(settings.get("allow_user_delete", True)),
            "plans_enabled": bool(settings.get("plans_enabled", False)),
            "email_login_enabled": bool(settings.get("email_login_enabled")),
            "email": user.get("email") or "",
            "limits": {
                "downloads": int(settings.get("limit_ip_downloads") or 0),
                "submits": int(settings.get("limit_ip_submits") or 0),
                "window_minutes": int(settings.get("limit_window_minutes") or 60),
            },
            "plan": plans.plan_status(user),
            "legal": {"enabled": bool(docs["enabled"]), "version": docs["version"],
                      "accepted": bool(docs["accepted"])},
            "balance_cents": wallet.balance(user["id"]),
            "balance": payments.money(wallet.balance(user["id"])),
            "pending_orders": pending_own,
            "unread_messages": messages.unread_count(user["id"]),
            "pending_tickets": tickets.pending_count() if user.get("role") == "admin" else 0,
            "ticket_replies": tickets.unread_for_user(user["id"]),
            "pending_orders_review": pending_review,
            "voucher_count": grants.count_owned(user["id"]),
            "voucher_total": grants.count_all(user["id"]),
            "voucher_total_bytes": int(usage.get("voucher_quota_bytes") or 0),
            "voucher_used_bytes": int(usage.get("voucher_used_bytes") or 0),
        }

    def _user_by_name(self, username: str) -> dict | None:
        with db.db() as conn:
            row = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        return dict(row) if row else None

    def _user_by_id(self, user_id: int) -> dict | None:
        with db.db() as conn:
            row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        return dict(row) if row else None

    def _active_task_count(self) -> int:
        with db.db() as conn:
            return int(conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE user_id=? AND status IN "
                "('pending','resolving','transferring','downloading')",
                (self.user["id"],),
            ).fetchone()[0] or 0)

    def _owned_task(self, task_id: str) -> dict:
        task = db.task_by_id(task_id)
        if not task or (task["user_id"] != self.user["id"] and self.user["role"] != "admin"):
            raise ApiError("任务不存在", 404, "not_found")
        return task

    def _get_invite(self, code: str) -> dict | None:
        now = int(time.time())
        with db.db() as conn:
            row = conn.execute("SELECT * FROM invites WHERE code=?", (code,)).fetchone()
        if not row:
            return None
        invite = dict(row)
        if not invite["enabled"] or invite["used"] >= invite["max_uses"]:
            return None
        if invite["expires_at"] and invite["expires_at"] < now:
            return None
        return invite

    def _default_providers(self, settings: dict[str, Any] | None = None) -> list[str]:
        settings = settings or db.all_settings()
        allowed = services.json_field(
            settings.get("default_allowed_providers"),
            ["quark", "baidu", "webdav", "pan123", "baidu_fnos"])
        allowed = [p for p in allowed if p in ("quark", "baidu", "webdav", "pan123", "baidu_fnos")]
        return allowed or ["quark"]

    def _user_fields(self, body: dict, existing: dict | None = None) -> dict[str, Any]:
        existing = existing or {}
        allowed = body.get("allowed_providers", None)
        if allowed is None:
            allowed = services.json_field(existing.get("allowed_providers"),
                                          self._default_providers())
        allowed = [p for p in allowed if p in ("quark", "baidu", "webdav", "pan123", "baidu_fnos")]
        days = clamp_int(body.get("quota_days", existing.get("quota_days", 30)), 0, 3650, 30)
        return {
            "allowed_providers": allowed,
            "quota_bytes": max(0, parse_bytes(body.get("quota_bytes", existing.get("quota_bytes", 0)))),
            "egress_bytes": max(0, parse_bytes(body.get("egress_bytes", existing.get("egress_bytes", 0)))),
            "quota_days": days,
            "speed_kbps": clamp_int(body.get("speed_kbps", existing.get("speed_kbps", 0)),
                                    0, 10_000_000, 0),
            "max_tasks": clamp_int(body.get("max_tasks", existing.get("max_tasks", 2)), 0, 100, 2),
            "retention_days": clamp_int(body.get("retention_days", existing.get("retention_days", 7)), 1, 3650, 7),
            "note": str(body.get("note", existing.get("note", "")))[:200],
        }

    def _account_config_from_body(self, account_type: str, body: dict,
                                  existing: dict | None = None) -> dict[str, Any]:
        existing = existing or {}
        if account_type == "baidu_fnos":
            cookie = str(body.get("fnos_cookie") or body.get("cookie")
                         or existing.get("fnos_cookie") or "").strip()
            if not cookie:
                raise ApiError("请填写飞牛 fnOS 登录 Cookie", 400, "bad_config")
            return {
                "fnos_url": str(body.get("fnos_url") or existing.get("fnos_url")
                                or "http://127.0.0.1:1000").strip().rstrip("/"),
                "fnos_cookie": cookie,
                "fnos_download_dir": str(body.get("fnos_download_dir") or existing.get("fnos_download_dir")
                                         or "/vol1/1000/下载/暂存").strip(),
            }
        if account_type == "pan123":
            username = str(body.get("username") or existing.get("username", "")).strip()
            password = str(body.get("password") or existing.get("password", ""))
            if not username or (not password and not existing.get("password")):
                raise ApiError("请填写 123 云盘账号和密码", 400, "bad_config")
            return {"username": username,
                    "password": password or str(existing.get("password") or "")}
        if account_type == "webdav":
            config = {
                "url": str(body.get("url") or existing.get("url", "")).strip().rstrip("/"),
                "username": str(body.get("username") or existing.get("username", "")),
                "password": str(body.get("password") or existing.get("password", "")),
                "root": str(body.get("root") if body.get("root") is not None else existing.get("root", "")),
            }
            if not config["url"]:
                raise ApiError("请填写 WebDAV 地址", 400, "bad_config")
            return config
        raw = body.get("cookies", body.get("cookie", None))
        if raw is None:
            raw = existing.get("cookie") or existing.get("cookies") or ""
        if isinstance(raw, dict):
            cookie_value: Any = raw
        else:
            text = str(raw or "").strip()
            if not text:
                raise ApiError("请粘贴 Cookie 或使用扫码登录", 400, "bad_config")
            cookie_value = text
        if account_type == "quark":
            return {"cookie": cookie_value}
        return {"cookies": cookie_value}

    def _test_account(self, account_type: str, config: dict[str, Any]) -> dict[str, Any]:
        provider = build(account_type, config)
        return provider.test()

    def _today_bytes(self) -> int:
        start = db.period_start("day")
        with db.db() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(bytes),0) FROM usage_ledger WHERE created_at>=?", (start,)
            ).fetchone()
        return int(row[0] or 0)

    def _pay_qr_path(self, kind: str) -> Path:
        name = str(db.get_setting(f"pay_qr_{kind}", "") or "")
        if not name or "/" in name or ".." in name:
            raise ApiError("未配置收款二维码", 404, "no_qr")
        path = Path(cfg().data_dir) / "payqr" / name
        if not path.is_file():
            raise ApiError("收款二维码文件缺失", 404, "no_qr")
        return path

    def _enforce_ip_limit(self, ctx, scope: str, setting: str, label: str) -> None:
        settings = db.all_settings()
        limit = int(settings.get(setting) or 0)
        window = max(1, int(settings.get("limit_window_minutes") or 60)) * 60
        key = ctx.get("ip_key") or ctx.get("ip") or "unknown"
        ok, retry = ratelimit.allow(scope, key, limit, window)
        if not ok:
            minutes = max(1, retry // 60)
            raise ApiError(f"{label}过于频繁，请约 {minutes} 分钟后再试", 429, "ip_limited")

    def _settings_payload(self) -> dict[str, Any]:
        settings = db.all_settings()
        try:
            free = shutil.disk_usage(worker.storage_base()).free
        except OSError:
            free = 0
        settings["storage_free"] = free
        settings["storage_effective"] = str(worker.storage_base())
        settings["version"] = API_VERSION
        # Never expose payment secrets; only report whether they are set.
        for key in ("pay_alipay_private_key", "pay_wxpay_api_key", "smtp_password"):
            value = str(settings.get(key) or "")
            settings[f"{key}_set"] = bool(value)
            settings[key] = "****set" if value else ""
        for kind in ("wechat", "alipay"):
            settings[f"pay_qr_{kind}_set"] = bool(settings.get(f"pay_qr_{kind}"))
        public_key = str(settings.get("pay_alipay_public_key") or "")
        settings["pay_alipay_public_key_set"] = bool(public_key)
        if public_key:
            settings["pay_alipay_public_key"] = "****set"
        return settings

    def _qr_gc(self) -> None:
        now = time.time()
        for key in [k for k, v in _QR.items() if now - v.get("created", 0) > 600]:
            _QR.pop(key, None)

    def _check_egress(self, need: int, provider: str = "") -> None:
        """Download (NAS→user) quota gate."""
        if need <= 0:
            return
        prov = "baidu" if provider == "baidu_fnos" else (provider or None)
        limits = services.effective_limits(self.user, provider=prov)
        quota = int(limits["egress_quota_bytes"] or 0)
        if quota <= 0:
            return
        used = int(limits["egress_used_bytes"] or 0)
        remaining = int(limits["egress_remaining_bytes"] or 0)
        if remaining <= 0 or (need > 0 and need > remaining):
            remain = remaining
            raise ApiError(
                f"下载容量已用完：本文件 {human_size(need)}，剩余 {human_size(remain)}。"
                "请联系管理员或等待周期重置。", 403, "egress_exhausted")

    def _send_file(self, handler, task: dict, row: dict, path: Path, user: dict) -> None:
        size = path.stat().st_size
        start, end = 0, size - 1
        status = 200
        range_header = handler.headers.get("Range", "")
        if handler.command != "HEAD" and range_header:
            parsed = parse_range(range_header, size)
            if parsed:
                start, end = parsed
                status = 206
        length = max(0, end - start + 1)
        if handler.command != "HEAD":
            self._check_egress(length, provider=(task.get("provider") or "") if task else "")
        handler.send_response(status)
        handler.send_header("Content-Type", row["mime"] or "application/octet-stream")
        handler.send_header("Content-Length", str(length))
        handler.send_header("Accept-Ranges", "bytes")
        if status == 206:
            handler.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        handler.send_header("Content-Disposition", _disposition(row["relpath"].rsplit("/", 1)[-1]))
        handler.send_header("Cache-Control", "private, no-store")
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.end_headers()
        if handler.command == "HEAD":
            return
        prov0 = task.get("provider") or "" if task else ""
        kbps = services.effective_speed(user, "baidu" if prov0 == "baidu_fnos" else (prov0 or None))
        sent = 0
        started = int(time.time())
        try:
            with open(path, "rb") as fh:
                fh.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = fh.read(min(1024 * 1024, remaining))
                    if not chunk:
                        break
                    services.THROTTLE.wait(user["id"], kbps, len(chunk))
                    _sendall(handler, chunk)
                    sent += len(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError) as exc:
            log.warning("download aborted sent=%s length=%s: %s", sent, length, exc)
        except Exception:
            log.exception("download failed sent=%s length=%s", sent, length)
            raise
        finally:
            self._log_download(user, task, row, sent, {"ip": self.request_ip,
                                                       "ua": self.request_ua}, started)

    def _log_download(self, user: dict, task: dict, row: dict | None, sent: int,
                      ctx: dict, started: int) -> None:
        try:
            now = int(time.time())
            with db.db() as conn:
                services.record_download(conn, user["id"], task["id"], row["id"] if row else "",
                                         int(sent), provider=task.get("provider") or "",
                                         ip=ctx.get("ip", "")[:64], ua=ctx.get("ua", "")[:200],
                                         now=now, started=started)
        except Exception:
            log.exception("Unable to account for download task %s", task["id"])

    def dispatch_ok(self, handler, data: Any) -> None:
        self._json(handler, {"ok": True, "data": data})


def _disposition(name: str) -> str:
    ascii_name = re.sub(r'[^A-Za-z0-9._ -]', "_", name) or "download"
    return (f"attachment; filename=\"{ascii_name}\"; "
            f"filename*=UTF-8''{urllib.parse.quote(name)}")


def _validate_username(username: str) -> None:
    if not re.fullmatch(r"[\w\u4e00-\u9fa5-]{2,24}", username or "", re.UNICODE):
        raise ApiError("用户名需为 2-24 位中英文、数字、下划线或短横线", 400, "bad_username")


def _validate_password(password: str, admin: bool) -> None:
    lower = 8 if admin else 6
    if len(password or "") < lower:
        raise ApiError(f"密码至少 {lower} 位", 400, "weak_password")
    if len(password) > 128:
        raise ApiError("密码过长", 400, "bad_password")


def login_required_placeholder() -> None:
    return None
