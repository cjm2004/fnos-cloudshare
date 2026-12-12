"""SMTP sending and email-code login helpers (stdlib only)."""
from __future__ import annotations

import email.message
import email.utils
import hashlib
import hmac
import re
import secrets
import smtplib
import ssl
import time
from typing import Any

import db
from config import cfg

DEFAULT_DOMAINS = [
    "qq.com", "foxmail.com", "vip.qq.com", "163.com", "126.com", "yeah.net",
    "sina.com", "sina.cn", "sohu.com", "139.com", "189.cn", "wo.cn",
    "aliyun.com", "gmail.com", "outlook.com", "hotmail.com", "live.com",
    "icloud.com", "me.com", "yahoo.com", "protonmail.com", "proton.me",
    "dingtalk.com", "foxmail.com.cn", "exmail.qq.com", "qq.cn",
]

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


class MailError(RuntimeError):
    pass


def normalize(value: str) -> str:
    return str(value or "").strip().lower()


def valid_email(value: str) -> bool:
    addr = normalize(value)
    return bool(addr and len(addr) <= 200 and EMAIL_RE.match(addr))


def domain_of(addr: str) -> str:
    return normalize(addr).rsplit("@", 1)[-1]


def allowed_domains(settings: dict[str, Any]) -> list[str]:
    domains: list[str] = []
    if settings.get("email_use_default_whitelist", True):
        domains.extend(DEFAULT_DOMAINS)
    for line in str(settings.get("email_domain_whitelist") or "").replace(",", "\n").split("\n"):
        item = line.strip().lower().lstrip("@")
        if item:
            domains.append(item)
    seen: set[str] = set()
    out: list[str] = []
    for item in domains:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def domain_allowed(settings: dict[str, Any], addr: str) -> bool:
    domain = domain_of(addr)
    if not domain:
        return False
    for item in allowed_domains(settings):
        if domain == item or domain.endswith("." + item):
            return True
    return False


def _secret() -> bytes:
    return hashlib.sha256(cfg().secret() + b"cloudshare-email-code").digest()


def smtp_config(settings: dict[str, Any]) -> dict[str, Any]:
    return {
        "host": str(settings.get("smtp_host") or "").strip(),
        "port": int(settings.get("smtp_port") or 465),
        "security": str(settings.get("smtp_security") or "ssl"),
        "user": str(settings.get("smtp_user") or "").strip(),
        "password": str(settings.get("smtp_password") or ""),
        "from_addr": str(settings.get("smtp_from") or settings.get("smtp_user") or "").strip(),
        "from_name": str(settings.get("smtp_from_name") or "云盘共享").strip(),
    }


def send_mail(settings: dict[str, Any], to_addr: str, subject: str, body: str,
              timeout: int = 20) -> None:
    cfg = smtp_config(settings)
    if not cfg["host"] or not cfg["from_addr"]:
        raise MailError("SMTP 服务器或发件人未配置")
    if not valid_email(to_addr):
        raise MailError("收件邮箱格式不正确")
    msg = email.message.EmailMessage()
    msg["From"] = email.utils.formataddr((cfg["from_name"], cfg["from_addr"]))
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg["Message-ID"] = email.utils.make_msgid(domain=domain_of(cfg["from_addr"]) or "cloudshare")
    msg.set_content(body)
    try:
        if cfg["security"] == "ssl":
            context = ssl.create_default_context()
            server = smtplib.SMTP_SSL(cfg["host"], cfg["port"], timeout=timeout,
                                      context=context)
        else:
            server = smtplib.SMTP(cfg["host"], cfg["port"], timeout=timeout)
        try:
            server.ehlo()
            if cfg["security"] == "starttls":
                server.starttls(context=ssl.create_default_context())
                server.ehlo()
            if cfg["user"]:
                server.login(cfg["user"], cfg["password"])
            server.send_message(msg)
        finally:
            try:
                server.quit()
            except Exception:
                pass
    except smtplib.SMTPAuthenticationError as exc:
        raise MailError(f"SMTP 认证失败：{exc.smtp_code} {exc.smtp_error!r}") from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise MailError(f"发送失败：{exc}") from exc


def issue_code(email_addr: str, ip: str = "", purpose: str = "login",
               ttl: int = 300) -> str:
    code = f"{secrets.randbelow(1000000):06d}"
    digest = hmac.new(_secret(), f"{email_addr}|{code}".encode(), hashlib.sha256).hexdigest()
    now = int(time.time())
    with db.db() as conn:
        conn.execute("UPDATE email_codes SET used=1 WHERE email=? AND purpose=? AND used=0",
                     (email_addr, purpose))
        conn.execute(
            "INSERT INTO email_codes(email,code_hash,purpose,ip,created_at,expires_at) "
            "VALUES (?,?,?,?,?,?)",
            (email_addr, digest, purpose, ip[:64], now, now + max(60, int(ttl))))
    return code


def verify_code(email_addr: str, code: str, purpose: str = "login") -> tuple[bool, str]:
    code = str(code or "").strip()
    if not code:
        return False, "请输入验证码"
    now = int(time.time())
    with db.db() as conn:
        row = conn.execute(
            "SELECT * FROM email_codes WHERE email=? AND purpose=? AND used=0 "
            "ORDER BY id DESC LIMIT 1", (email_addr, purpose)).fetchone()
        if not row:
            return False, "请先获取验证码"
        if int(row["expires_at"] or 0) < now:
            return False, "验证码已过期，请重新获取"
        if int(row["attempts"] or 0) >= 5:
            conn.execute("UPDATE email_codes SET used=1 WHERE id=?", (row["id"],))
            return False, "尝试次数过多，请重新获取验证码"
        digest = hmac.new(_secret(), f"{email_addr}|{code}".encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(digest, row["code_hash"]):
            conn.execute("UPDATE email_codes SET attempts=attempts+1 WHERE id=?", (row["id"],))
            return False, "验证码不正确"
        conn.execute("UPDATE email_codes SET used=1 WHERE id=?", (row["id"],))
    return True, ""


def code_body(site: str, code: str, minutes: int, action: str = "登录") -> str:
    return (f"你正在{action} {site}，验证码：{code}\n\n"
            f"验证码 {minutes} 分钟内有效，请勿泄露给他人。\n"
            f"如果这不是你本人的操作，请忽略本邮件。\n")
