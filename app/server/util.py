"""Small shared helpers."""
from __future__ import annotations

import ipaddress
import mimetypes
import re
import time
import unicodedata
from pathlib import Path

_BYTES_UNITS = {"b": 1, "k": 1024, "kb": 1024, "m": 1024 ** 2, "mb": 1024 ** 2,
                "g": 1024 ** 3, "gb": 1024 ** 3, "t": 1024 ** 4, "tb": 1024 ** 4}


def now() -> int:
    return int(time.time())


def parse_bytes(value, default: int = 0) -> int:
    """Parse 10GB / 500MB / 1024 into bytes."""
    if value is None or value == "":
        return default
    if isinstance(value, (int, float)):
        return max(0, int(value))
    text = str(value).strip().lower().replace(" ", "")
    m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)([a-z]*)", text)
    if not m:
        return default
    number = float(m.group(1))
    unit = m.group(2) or "b"
    return max(0, int(number * _BYTES_UNITS.get(unit, 1)))


def human_size(num: int | float | None) -> str:
    num = float(num or 0)
    if num < 1024:
        return f"{int(num)} B"
    units = ("KB", "MB", "GB", "TB", "PB")
    idx = -1
    while num >= 1024 and idx < len(units) - 1:
        num /= 1024.0
        idx += 1
    return f"{num:.1f} {units[idx]}"


def human_speed(num: int | float | None) -> str:
    if not num:
        return "-"
    return human_size(num) + "/s"


def clamp_int(value, low: int, high: int, default: int) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, n))


def safe_filename(name: str, fallback: str = "file") -> str:
    name = unicodedata.normalize("NFC", str(name or "")).replace("\\", "/")
    name = name.rsplit("/", 1)[-1]
    name = "".join(ch for ch in name if ch >= " " and ch != "\x7f")
    name = name.strip().strip(".")
    if not name or name in {".", ".."}:
        name = fallback
    if len(name) > 180:
        stem, dot, ext = name.rpartition(".")
        if dot and len(ext) <= 12:
            name = stem[: 180 - len(ext) - 1] + "." + ext
        else:
            name = name[:180]
    return name


def safe_relpath(path: str, fallback: str = "file") -> str:
    raw = str(path or "").replace("\\", "/")
    parts: list[str] = []
    for seg in raw.split("/"):
        seg = seg.strip()
        if not seg or seg == ".":
            continue
        if seg == "..":
            continue
        seg = "".join(ch for ch in seg if ch >= " " and ch != "\x7f")
        if not seg:
            continue
        if len(seg) > 180:
            seg = safe_filename(seg)
        parts.append(seg)
    if not parts:
        parts = [fallback]
    return "/".join(parts)


def within(root: Path, candidate: Path) -> bool:
    try:
        root_r = root.resolve()
        cand_r = candidate.resolve()
        return cand_r == root_r or root_r in cand_r.parents
    except OSError:
        return False


def mime_for(name: str) -> str:
    mime, _ = mimetypes.guess_type(name)
    return mime or "application/octet-stream"


def detect_provider(text: str) -> str | None:
    low = (text or "").lower()
    if "pan.quark.cn" in low or "drive.quark.cn" in low:
        return "quark"
    if "pan.baidu.com" in low or "yun.baidu.com" in low:
        return "baidu"
    if any(host in low for host in ("123pan.com", "123684.com", "123865.com", "123pan.cn")):
        return "pan123"
    return None


def parse_quark_share(text: str) -> tuple[str | None, str]:
    text = str(text or "")
    m = re.search(r"(?:pan|drive)\.quark\.cn/s/([A-Za-z0-9]+)", text)
    share_id = m.group(1) if m else None
    pwd = ""
    m2 = re.search(r"[?&#](?:pwd|passcode)=([A-Za-z0-9]{1,16})", text)
    if m2:
        pwd = m2.group(1)
    return share_id, pwd


def parse_baidu_share(text: str) -> tuple[str | None, str, str | None]:
    """Return (surl, pwd, full_url). surl is without the leading 1."""
    text = str(text or "").strip()
    m = re.search(r"pan\.baidu\.com/s/(1[\w-]+)", text)
    if m:
        surl = m.group(1)[1:]
    else:
        m = re.search(r"[?&]surl=([\w-]+)", text)
        surl = m.group(1) if m else None
    pwd = ""
    m2 = re.search(r"[?&#]pwd=([A-Za-z0-9]{4,8})", text)
    if m2:
        pwd = m2.group(1)
    return surl, pwd, (m.group(0) if m else None)


def is_private_addr(addr: str) -> bool:
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local


def mask_secret(value: str, head: int = 6, tail: int = 4) -> str:
    value = str(value or "")
    if len(value) <= head + tail + 3:
        return "******"
    return f"{value[:head]}…{value[-tail:]}"


def parse_cookie_header(text: str) -> dict[str, str]:
    """Accept a Cookie: header, JSON object, or a captured URL with cookies."""
    import json as _json

    text = str(text or "").strip()
    if not text:
        return {}
    if text.startswith("{"):
        try:
            obj = _json.loads(text)
            if isinstance(obj, dict):
                return {str(k): str(v) for k, v in obj.items() if v is not None}
        except ValueError:
            pass
    if text.lower().startswith("cookie:"):
        text = text[7:].strip()
    cookies: dict[str, str] = {}
    for part in re.split(r"[;\n]", text):
        part = part.strip()
        if not part or "=" not in part:
            continue
        key, val = part.split("=", 1)
        key, val = key.strip(), val.strip().strip('"')
        if key and len(key) < 80:
            cookies[key] = val
    return cookies


def cookie_header(cookies: dict[str, str]) -> str:
    return "; ".join(f"{k}={v}" for k, v in cookies.items() if v)


def is_json_content(headers) -> bool:
    ctype = (headers.get("Content-Type") or headers.get("content-type") or "").lower()
    return "json" in ctype or "text/" in ctype
