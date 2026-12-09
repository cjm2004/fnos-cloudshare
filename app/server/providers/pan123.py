"""123 云盘（123Pan）分享链接 provider.

Unlike Quark/Baidu this provider does not transfer the share into an own-drive
folder: 123Pan exposes a share-scoped download-info endpoint, so a task can
stream the shared file directly to the NAS.  A 123Pan account is still needed
for the download-info endpoint (the public share page is not enough for large
or protected files); the account is only used to obtain an access token.
"""
from __future__ import annotations

import base64
import json
import random
import re
import time
import urllib.parse
import zlib
from datetime import datetime, timedelta, timezone
from typing import Any

from httpclient import HTTPError, open_stream, request
from providers.base import Prepared, Provider, ProviderError, RemoteFile
from util import safe_relpath

APP_ID = "web"
APP_VERSION = "3"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) openlist-client"
LOGIN_URL = "https://login.123pan.com/api/user/sign_in"
API_BASE = "https://yun.123pan.com"
SIGN_TABLE = b"adefghlmyijnopkqrstubcvwsz"
SHARE_RE = re.compile(
    r"(?:(?:123pan\.com|123pan\.cn|123684\.com|123865\.com)/s/"
    r"|(?:[A-Za-z0-9-]+\.)?share\.123pan\.cn/123pan/"
    r"|123pan\.cn/123pan/)([A-Za-z0-9_-]+)"
)
PWD_RE = re.compile(r"[?&#]pwd=([A-Za-z0-9]{4,12})")


def parse_123_share(text: str) -> tuple[str | None, str]:
    """Return (shareKey, passcode) from a 123Pan share URL or text."""
    raw = str(text or "").strip()
    m = SHARE_RE.search(raw)
    if not m:
        return None, ""
    pwd = ""
    pm = PWD_RE.search(raw)
    if pm:
        pwd = pm.group(1)
    return m.group(1), pwd


def _crc32(text: str) -> int:
    return zlib.crc32(text.encode("utf-8")) & 0xFFFFFFFF


def _signed_url(path: str, params: dict[str, Any] | None = None) -> str:
    """Replicate OpenList's 123Pan web signature (app-version 3)."""
    now = datetime.now(timezone(timedelta(hours=8)))
    timestamp = str(int(time.time()))
    digits = now.strftime("%Y%m%d%H%M")
    mapped = "".join(chr(SIGN_TABLE[int(ch)]) for ch in digits)
    time_sign = str(_crc32(mapped))
    rnd = str(round(1e7 * random.random()))
    data = "|".join((timestamp, rnd, path, APP_ID, APP_VERSION, time_sign))
    data_sign = str(_crc32(data))
    payload = dict(params or {})
    payload[time_sign] = f"{timestamp}-{rnd}-{data_sign}"
    return API_BASE + path + "?" + urllib.parse.urlencode(payload)


class Pan123Provider(Provider):
    type = "pan123"
    label = "123 云盘"

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        self.username = str(config.get("username") or "").strip()
        self.password = str(config.get("password") or "")
        self._token = str(config.get("access_token") or "").strip()
        if not self._token and (not self.username or not self.password):
            raise ProviderError("请填写 123 云盘账号和密码", "bad_config")

    # -- auth ------------------------------------------------------------

    def _login(self) -> str:
        if self._token:
            return self._token
        if "@" in self.username:
            body = {"mail": self.username, "password": self.password, "type": 2}
        else:
            body = {"passport": self.username, "password": self.password,
                    "remember": True}
        try:
            resp = request(LOGIN_URL, method="POST", json_data=body, timeout=30,
                           headers={"origin": "https://yun.123pan.com",
                                    "referer": "https://yun.123pan.com/",
                                    "user-agent": "Dart/2.19(dart:io)-openlist",
                                    "platform": APP_ID, "app-version": APP_VERSION})
            data = resp.json()
        except HTTPError as exc:
            raise ProviderError(f"123 云盘登录请求失败: HTTP {exc.status}", "http") from exc
        except Exception as exc:
            raise ProviderError(f"123 云盘登录失败: {exc}", "auth") from exc
        code = data.get("code")
        token = str((data.get("data") or {}).get("token") or "")
        if code not in (200, "200") or not token:
            msg = str(data.get("message") or data.get("msg") or "账号或密码错误")
            raise ProviderError(f"123 云盘登录失败: {msg}", "auth")
        self._token = token
        return token

    def _api(self, path: str, method: str = "GET",
             params: dict[str, Any] | None = None,
             body: dict[str, Any] | None = None,
             retry_auth: bool = True) -> dict[str, Any]:
        token = self._login()
        headers = {
            "origin": "https://yun.123pan.com",
            "referer": "https://yun.123pan.com/",
            "authorization": "Bearer " + token,
            "user-agent": USER_AGENT,
            "platform": APP_ID,
            "app-version": APP_VERSION,
        }
        try:
            resp = request(_signed_url(path, params), method=method, headers=headers,
                           json_data=body, timeout=45)
            data = resp.json()
        except HTTPError as exc:
            if exc.status == 401 and retry_auth:
                self._token = ""
                return self._api(path, method, params, body, False)
            raise ProviderError(f"123 云盘请求失败: HTTP {exc.status}", "http") from exc
        except Exception as exc:
            raise ProviderError(f"123 云盘请求失败: {exc}", "http") from exc
        code = data.get("code")
        if code not in (0, "0", 200, "200"):
            if str(code) == "401" and retry_auth:
                self._token = ""
                return self._api(path, method, params, body, False)
            msg = str(data.get("message") or data.get("msg") or "请求失败")
            if code == 5112:
                msg = "该分享需要 123 云盘登录或付费账号，请检查账号权限"
            raise ProviderError(f"123 云盘错误 {code}: {msg}", "api")
        return data

    # -- interface -------------------------------------------------------

    def test(self) -> dict[str, Any]:
        data = self._api("/b/api/user/info")
        info = data.get("data") or {}
        nickname = str(info.get("nickname") or info.get("nickName")
                       or info.get("passport") or "123 云盘账号")
        return {"nickname": nickname,
                "detail": {"nickname": nickname, "username": self.username,
                           "vip": str(info.get("vip") or "")},
                "capacity": None}

    def _share_files(self, share_key: str, pwd: str, parent: str,
                     progress=None) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        page = 1
        while page <= 50:
            data = self._api("/b/api/share/get", params={
                "limit": "100", "next": "0", "orderBy": "file_id",
                "orderDirection": "desc", "parentFileId": str(parent),
                "Page": str(page), "shareKey": share_key, "SharePwd": pwd or "",
            })
            block = data.get("data") or {}
            items = block.get("InfoList") or []
            rows.extend(items)
            if len(items) < 100 or str(block.get("Next")) == "-1":
                break
            page += 1
        return rows

    def _walk(self, share_key: str, pwd: str, parent: str, prefix: str,
              out: list[RemoteFile], depth: int = 0) -> None:
        if depth > 20:
            return
        rows = self._share_files(share_key, pwd, parent)
        for item in rows:
            name = str(item.get("FileName") or "").strip()
            if not name:
                continue
            rel = safe_relpath((prefix + "/" + name) if prefix else name, "")
            if not rel:
                continue
            if int(item.get("Type") or 0) == 1:
                self._walk(share_key, pwd, str(item.get("FileId") or ""), rel, out, depth + 1)
            else:
                out.append(RemoteFile(
                    relpath=rel, size=int(item.get("Size") or 0),
                    file_id=str(item.get("FileId") or ""),
                    remote_path=str(item.get("FileName") or ""),
                    extra={"share_key": share_key, "pwd": pwd,
                           "etag": str(item.get("Etag") or ""),
                           "s3key_flag": str(item.get("S3KeyFlag") or "")},
                ))

    def prepare(self, source: str, passcode: str, task_id: str,
                progress=None) -> Prepared:
        share_key, url_pwd = parse_123_share(source)
        if not share_key:
            raise ProviderError(
                "无法识别 123 云盘分享链接。支持 "
                "https://www.123pan.com/s/...、https://www.123865.com/s/... "
                "以及 https://随机数字.share.123pan.cn/123pan/... 格式",
                "bad_source")
        pwd = passcode or url_pwd
        self._tick(progress, "正在读取 123 云盘分享…")
        files: list[RemoteFile] = []
        try:
            self._walk(share_key, pwd, "0", "", files)
        except ProviderError:
            raise
        if not files:
            raise ProviderError("123 云盘分享为空或已失效", "empty")
        title = files[0].relpath.split("/", 1)[0] if files else "123 云盘分享"
        if len(files) == 1 and "/" in files[0].relpath:
            title = files[0].relpath.rsplit("/", 1)[-1]
        title = title.strip()[:100] or f"123 分享 {share_key[:6]}"
        return Prepared(title=title, files=files, remote_tmp="",
                        meta={"share_key": share_key})

    def _download_url(self, remote: RemoteFile) -> str:
        extra = remote.extra or {}
        share_key = str(extra.get("share_key") or "")
        pwd = str(extra.get("pwd") or "")
        payload = {
            "shareKey": share_key,
            "SharePwd": pwd,
            "etag": str(extra.get("etag") or ""),
            "fileId": int(remote.file_id or 0),
            "s3keyFlag": str(extra.get("s3key_flag") or ""),
            "size": int(remote.size or 0),
        }
        data = self._api("/b/api/share/download/info", method="POST", body=payload)
        url = str((data.get("data") or {}).get("DownloadURL") or "")
        if not url:
            raise ProviderError("123 云盘未返回下载地址", "api")
        parsed = urllib.parse.urlsplit(url)
        params = urllib.parse.parse_qs(parsed.query).get("params", [""])[0]
        if params:
            try:
                decoded = base64.b64decode(params).decode("utf-8")
                if decoded.startswith(("http://", "https://")):
                    url = decoded
            except Exception:
                pass
        return url

    def open(self, remote: RemoteFile, offset: int = 0):
        url = self._download_url(remote)
        headers = {
            "Referer": "https://yun.123pan.com/",
            "User-Agent": USER_AGENT,
        }
        if offset > 0:
            headers["Range"] = f"bytes={offset}-"
        stream = open_stream(url, headers=headers, timeout=120)
        ctype = (stream.header("Content-Type") or "").lower()
        if "application/json" in ctype:
            body = stream.read(256 * 1024)
            stream.close()
            try:
                data = json.loads(body.decode("utf-8", "replace"))
                redirect = str((data.get("data") or {}).get("redirect_url") or "")
            except Exception:
                redirect = ""
            if redirect:
                stream = open_stream(redirect, headers=headers, timeout=120)
        if offset > 0 and stream.status == 200:
            skipped = 0
            while skipped < offset:
                chunk = stream.read(min(256 * 1024, offset - skipped))
                if not chunk:
                    break
                skipped += len(chunk)
        return stream
