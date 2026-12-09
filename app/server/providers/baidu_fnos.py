"""百度网盘（飞牛 fnOS 官方应用联动）.

The official ``baidu.netdisk`` fnOS app keeps the OAuth access token in its
private SQLite database.  Two conditions make the token usable here:

* the fnOS package has granted this app's OS user read ACL on that database
  (done at install/upgrade, and when the administrator enables the link);
* the official app is logged in and refreshes the token.

Only the token is read; the app's tasks, cookies, files and device data are
never modified.  Downloads use Baidu's share API (the same ``apaas`` API the
official app calls) rather than copying a browser cookie.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any

from httpclient import HTTPError, open_stream, request
from providers.base import Prepared, Provider, ProviderError, RemoteFile
from util import parse_baidu_share, safe_relpath

APP_ID = "116623829"                 # fnOS 百度网盘 app id
TOKEN_DB = "/usr/local/apps/@appdata/baidu.netdisk/db/main.db"
UA = "pan.baidu.com"
SHARE_API = "https://pan.baidu.com/apaas/1.0/share"
MAX_PAGE = 100


class BaiduFnosProvider(Provider):
    type = "baidu_fnos"
    label = "百度网盘（飞牛联动）"

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        self._cached_login: dict[str, str] | None = None

    # -- official app login ---------------------------------------------

    def _read_login(self) -> dict[str, str]:
        if self._cached_login:
            return self._cached_login
        try:
            conn = sqlite3.connect(f"file:{TOKEN_DB}?mode=ro", uri=True, timeout=8)
            conn.row_factory = sqlite3.Row
            with conn:
                row = conn.execute(
                    "SELECT access_token, device_id, uk, expires_in "
                    "FROM nas_bd_user WHERE deleted_at=0 "
                    "ORDER BY updated_at DESC LIMIT 1"
                ).fetchone()
            conn.close()
        except PermissionError:
            raise ProviderError(
                "没有读取飞牛百度网盘登录态的权限。请重新安装/升级云盘共享，"
                "或在应用中重新启用百度联动。", "permission")
        except sqlite3.Error as exc:
            raise ProviderError(f"无法读取飞牛百度网盘登录态: {exc}", "no_app") from exc
        if not row:
            raise ProviderError("飞牛百度网盘应用尚未登录，请先打开百度网盘应用完成登录", "auth")
        data = {k: str(row[k] or "") for k in row.keys()}
        if not data.get("access_token"):
            raise ProviderError("飞牛百度网盘登录态为空，请重新登录百度网盘应用", "auth")
        expires = int(data.get("expires_in") or 0)
        if expires and expires < int(time.time() * 1000) - 60_000:
            raise ProviderError("飞牛百度网盘登录态已过期，请打开百度网盘应用刷新后重试", "auth")
        self._cached_login = data
        return data

    def _token(self) -> str:
        return self._read_login()["access_token"]

    # -- low level -------------------------------------------------------

    @staticmethod
    def _multipart(fields: dict[str, str]) -> tuple[str, bytes]:
        boundary = "----CloudShare" + uuid.uuid4().hex
        chunks: list[bytes] = []
        for key, value in fields.items():
            chunks.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n"
                f"{value}\r\n".encode("utf-8")
            )
        chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
        return f"multipart/form-data; boundary={boundary}", b"".join(chunks)

    def _post_share(self, action: str, params: dict[str, str],
                    fields: dict[str, str]) -> dict[str, Any]:
        login = self._read_login()
        query = {
            "product": "netdisk",
            "appid": APP_ID,
            "access_token": login["access_token"],
            **params,
        }
        url = SHARE_API + "/" + action + "?" + urllib.parse.urlencode(query)
        ctype, body = self._multipart(fields)
        req = urllib.request.Request(url, data=body, method="POST",
                                     headers={"Content-Type": ctype,
                                              "User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                raw = resp.read(8 * 1024 * 1024)
        except urllib.error.HTTPError as exc:
            raw = exc.read(16 * 1024)
            try:
                data = json.loads(raw.decode("utf-8", "replace"))
                msg = data.get("show_msg") or data.get("errmsg") or f"HTTP {exc.code}"
            except Exception:
                msg = f"HTTP {exc.code}"
            raise ProviderError(f"百度网盘请求失败: {msg}", "http") from exc
        except Exception as exc:
            raise ProviderError(f"百度网盘请求失败: {exc}", "http") from exc
        try:
            data = json.loads(raw.decode("utf-8", "replace"))
        except Exception as exc:
            raise ProviderError("百度网盘返回了无法解析的响应", "bad_response") from exc
        errno = data.get("errno")
        if errno not in (0, "0", None):
            msg = str(data.get("show_msg") or data.get("errmsg") or "请求失败")
            code = "passcode" if errno in (13003, -9) else "api"
            raise ProviderError(f"百度网盘错误 {errno}: {msg}", code)
        return data

    def _verify(self, short_url: str, pwd: str) -> str:
        try:
            data = self._post_share("verify", {"short_url": short_url}, {"pwd": pwd})
        except ProviderError as exc:
            if "提取码" in str(exc) or "pwd" in str(exc).lower():
                raise ProviderError("百度网盘分享提取码错误或缺失", "passcode") from exc
            raise
        spwd = str((data.get("data") or {}).get("spwd") or "")
        if not spwd:
            raise ProviderError("百度网盘提取码验证失败", "passcode")
        return spwd

    def _list(self, short_url: str, spwd: str, directory: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        page = 1
        while page <= 20:
            data = self._post_share("list", {"short_url": short_url}, {
                "spwd": spwd, "dir": directory, "page": str(page),
                "page_size": str(MAX_PAGE), "order_by": "name", "desc_order": "0",
            })
            block = data.get("data") or {}
            rows = block.get("list") or []
            out.extend(rows)
            if len(rows) < MAX_PAGE:
                break
            page += 1
        return out

    def _walk(self, short_url: str, spwd: str, directory: str, prefix: str,
              out: list[RemoteFile], depth: int = 0) -> None:
        if depth > 20:
            return
        for item in self._list(short_url, spwd, directory):
            name = str(item.get("server_filename") or "").strip()
            if not name:
                continue
            rel = safe_relpath((prefix + "/" + name) if prefix else name, "")
            if not rel:
                continue
            if int(item.get("isdir") or 0) == 1:
                self._walk(short_url, spwd, str(item.get("path") or (directory.rstrip("/") + "/" + name)),
                           rel, out, depth + 1)
            else:
                out.append(RemoteFile(
                    relpath=rel, size=int(item.get("size") or 0),
                    file_id=str(item.get("fsid") or ""),
                    remote_path=str(item.get("path") or ""),
                    extra={"short_url": short_url, "spwd": spwd,
                           "md5": str(item.get("md5") or "")},
                ))

    # -- interface -------------------------------------------------------

    def test(self) -> dict[str, Any]:
        login = self._read_login()
        try:
            resp = request(
                "https://pan.baidu.com/rest/2.0/xpan/nas",
                params={"method": "uinfo", "access_token": login["access_token"]},
                headers={"User-Agent": UA}, timeout=30,
            )
            data = resp.json()
        except HTTPError as exc:
            raise ProviderError(f"百度网盘登录态验证失败: HTTP {exc.status}", "auth") from exc
        if data.get("errno") not in (0, None):
            raise ProviderError(f"百度网盘登录态无效: {data.get('errmsg') or data.get('errno')}", "auth")
        nick = str(data.get("baidu_name") or data.get("netdisk_name") or "百度网盘账号")
        return {"nickname": nick,
                "detail": {"nickname": nick, "uk": str(login.get("uk") or ""),
                           "source": "飞牛百度网盘应用"},
                "capacity": None}

    def prepare(self, source: str, passcode: str, task_id: str,
                progress=None) -> Prepared:
        short_url, url_pwd, _ = parse_baidu_share(source)
        if not short_url:
            raise ProviderError("无法识别百度网盘分享链接，请粘贴 https://pan.baidu.com/s/... 格式",
                                "bad_source")
        pwd = passcode or url_pwd
        self._tick(progress, "正在验证百度网盘分享…")
        if pwd:
            spwd = self._verify(short_url, pwd)
        else:
            # Public shares have no password.  Some still return a spwd from
            # the verify endpoint; if not, the list endpoint accepts empty.
            try:
                spwd = self._verify(short_url, "")
            except ProviderError:
                spwd = ""
        self._tick(progress, "正在读取百度网盘分享文件…")
        files: list[RemoteFile] = []
        self._walk(short_url, spwd, "/", "", files)
        if not files:
            raise ProviderError("百度网盘分享为空或已失效", "empty")
        title = files[0].relpath.split("/", 1)[0]
        if len(files) == 1:
            title = files[0].relpath.rsplit("/", 1)[-1]
        return Prepared(title=(title.strip()[:100] or f"百度分享 {short_url[:6]}"),
                        files=files, remote_tmp="", meta={"short_url": short_url})

    def _download_url(self, remote: RemoteFile) -> str:
        login = self._read_login()
        extra = remote.extra or {}
        short_url = str(extra.get("short_url") or "")
        spwd = str(extra.get("spwd") or "")
        fsid = str(remote.file_id or "")
        timestamp = str(int(time.time()))
        sign = hashlib.sha256(
            f"{APP_ID}-{short_url}-{fsid}-{timestamp}".encode("utf-8")
        ).hexdigest()
        query = {
            "appid": APP_ID, "short_url": short_url,
            "access_token": login["access_token"], "product": "netdisk",
            "sign": sign,
        }
        form = urllib.parse.urlencode({
            "spwd": spwd,
            "fsid_list": json.dumps([fsid], separators=(",", ":")),
            "timestamp": timestamp,
        }).encode("utf-8")
        url = SHARE_API + "/download?" + urllib.parse.urlencode(query)
        req = urllib.request.Request(
            url, data=form, method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded",
                     "User-Agent": UA},
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = json.loads(resp.read(256 * 1024).decode("utf-8", "replace"))
        except urllib.error.HTTPError as exc:
            raise ProviderError(f"百度网盘获取下载地址失败: HTTP {exc.code}", "http") from exc
        except Exception as exc:
            raise ProviderError(f"百度网盘获取下载地址失败: {exc}", "http") from exc
        if data.get("errno") not in (0, None):
            raise ProviderError(
                f"百度网盘下载失败 {data.get('errno')}: "
                f"{data.get('show_msg') or data.get('errmsg') or '请求失败'}", "api")
        dlink = str((data.get("data") or {}).get("dlink") or "")
        if not dlink:
            raise ProviderError("百度网盘未返回下载地址", "api")
        return dlink

    def open(self, remote: RemoteFile, offset: int = 0):
        url = self._download_url(remote)
        headers = {"User-Agent": UA, "Referer": "https://pan.baidu.com/"}
        if offset > 0:
            headers["Range"] = f"bytes={offset}-"
        stream = open_stream(url, headers=headers, timeout=120)
        if offset > 0 and stream.status == 200:
            skipped = 0
            while skipped < offset:
                chunk = stream.read(min(256 * 1024, offset - skipped))
                if not chunk:
                    break
                skipped += len(chunk)
        return stream
