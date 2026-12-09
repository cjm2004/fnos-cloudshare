"""Baidu Netdisk (百度网盘) provider.

The admin's cookie jar is used to transfer a share into a temporary folder in
their own drive, then the NAS downloads that folder once through the PCS
endpoint (which needs no signed ``dlink``).  The temporary folder is removed
when the task finishes.
"""
from __future__ import annotations

import http.cookiejar
import json
import re
import time
import urllib.parse
import urllib.request
import uuid
from typing import Any

from httpclient import HTTPError, Response, open_stream, request
from providers.base import Prepared, Provider, ProviderError, RemoteFile
from util import cookie_header, parse_baidu_share, parse_cookie_header, safe_relpath

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
DOWNLOAD_UA = "pan.baidu.com"
BASE_PARAMS = {"channel": "chunlei", "web": "1", "clienttype": "0"}
IMPORTANT_COOKIES = [
    "BDUSS", "BDUSS_BFESS", "STOKEN", "PTOKEN", "BAIDUID", "BAIDUID_BFESS",
    "PSTM", "BIDUPSID", "H_PS_PSSID", "PSINO", "ndut_fmt", "PANWEB", "PANPSC",
]


class BaiduProvider(Provider):
    type = "baidu"
    label = "百度网盘"

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        raw = config.get("cookies") or config.get("cookie") or ""
        self.cookies = parse_cookie_header(raw) if not isinstance(raw, dict) else {
            str(k): str(v) for k, v in raw.items()
        }
        if not self.cookies:
            raise ProviderError("百度网盘 Cookie 为空", "bad_config")
        self._bdstoken = ""

    # -- low level -------------------------------------------------------

    def _absorb(self, resp: Response) -> None:
        for header in resp.headers.get_all("Set-Cookie") or []:
            pair = header.split(";", 1)[0]
            if "=" in pair:
                key, val = pair.split("=", 1)
                self.cookies[key.strip()] = val.strip()

    def _send(self, url: str, method: str = "GET", params: dict | None = None,
              form: dict | None = None, timeout: int = 40) -> dict[str, Any]:
        query = dict(BASE_PARAMS)
        if params:
            query.update(params)
        headers = {
            "Cookie": cookie_header(self.cookies),
            "User-Agent": BROWSER_UA,
            "Referer": "https://pan.baidu.com/disk/home",
            "Accept": "application/json, text/plain, */*",
        }
        try:
            resp = request(url, method=method, headers=headers, params=query,
                           form_data=form, timeout=timeout)
        except HTTPError as exc:
            if exc.status in (401, 403):
                raise ProviderError("百度网盘登录已失效，请重新扫码或更新 Cookie", "auth") from exc
            raise ProviderError(f"百度网盘请求失败: HTTP {exc.status}", "http") from exc
        self._absorb(resp)
        text = resp.text()
        if text.lstrip().startswith(("callback", "tangram_guid_callback")):
            text = text[text.find("(") + 1:text.rfind(")")]
        try:
            data = json.loads(text)
        except ValueError:
            raise ProviderError("百度网盘返回了无法解析的响应（可能需要验证码）", "bad_response")
        errno = data.get("errno")
        if errno not in (0, None):
            msg = str(data.get("errmsg") or data.get("show_msg") or data.get("info") or "")
            if errno in (-6, 111, 31045, 31064, 31066):
                raise ProviderError("百度网盘登录已失效，请重新扫码或更新 Cookie", "auth")
            raise ProviderError(f"百度网盘错误 {errno}: {msg or '请求失败'}", "api")
        return data

    def bdstoken(self) -> str:
        if self._bdstoken:
            return self._bdstoken
        data = self._send(
            "https://pan.baidu.com/api/gettemplatevariable",
            params={"fields": '["bdstoken","username","loginstate"]'},
        )
        result = data.get("result") or {}
        if result.get("loginstate") not in (1, "1"):
            raise ProviderError("百度网盘 Cookie 无效或未登录", "auth")
        self._bdstoken = str(result.get("bdstoken") or "")
        if not self._bdstoken:
            raise ProviderError("百度网盘 bdstoken 获取失败", "auth")
        return self._bdstoken

    # -- interface -------------------------------------------------------

    def test(self) -> dict[str, Any]:
        token = self.bdstoken()
        username = ""
        try:
            info = self._send(
                "https://pan.baidu.com/api/gettemplatevariable",
                params={"fields": '["bdstoken","username","loginstate"]'},
            )
            username = str((info.get("result") or {}).get("username") or "")
        except Exception:
            pass
        quota = self._send(
            "https://pan.baidu.com/api/quota",
            params={"checkfree": 1, "checkexpire": 1, "bdstoken": token},
        )
        total = int(quota.get("total") or 0)
        used = int(quota.get("used") or 0)
        return {
            "nickname": username or "百度网盘账号",
            "detail": {"username": username, "vip": "", "total": total, "used": used},
            "capacity": {"total": total, "used": used},
        }

    def _verify_share(self, surl: str, pwd: str) -> None:
        data = self._send(
            "https://pan.baidu.com/share/verify",
            method="POST",
            params={"surl": surl, "t": int(time.time() * 1000)},
            form={"pwd": pwd or "", "vcode": "", "vcode_str": ""},
        )
        errno = data.get("errno")
        if errno not in (0, None):
            if errno in (2, -9, -12):
                raise ProviderError("分享提取码错误", "passcode")
            raise ProviderError(f"百度分享校验失败: {data.get('errmsg') or errno}", "passcode")

    def _share_page(self, surl: str, pwd: str) -> dict[str, Any]:
        self._verify_share(surl, pwd)
        url = f"https://pan.baidu.com/s/1{surl}"
        headers = {
            "Cookie": cookie_header(self.cookies),
            "User-Agent": BROWSER_UA,
            "Referer": "https://pan.baidu.com/",
            "Accept": "text/html,application/xhtml+xml",
        }
        try:
            resp = request(url, headers=headers, params={"pwd": pwd} if pwd else None, timeout=40)
        except HTTPError as exc:
            if exc.status in (401, 403):
                raise ProviderError("百度网盘登录已失效，请重新扫码或更新 Cookie", "auth") from exc
            raise ProviderError(f"百度分享页打开失败: HTTP {exc.status}", "http") from exc
        self._absorb(resp)
        html = resp.text()
        match = re.search(r"locals\.mset\((\{.*?\})\);", html, re.S)
        if not match:
            if "验证码" in html or "wappass" in html:
                raise ProviderError("百度要求验证码，请先在浏览器打开该分享完成验证", "captcha")
            if "分享的文件已经被取消" in html or "不存在" in html:
                raise ProviderError("分享不存在或已失效", "empty")
            raise ProviderError("无法解析百度分享页（页面结构可能变化）", "bad_response")
        try:
            return json.loads(match.group(1))
        except ValueError as exc:
            raise ProviderError("百度分享页数据解析失败", "bad_response") from exc

    def _create_dir(self, path: str) -> None:
        try:
            self._send(
                "https://pan.baidu.com/api/create",
                params={"a": "commit", "bdstoken": self.bdstoken()},
                form={"path": path, "isdir": "1", "size": "0", "block_list": "[]"},
            )
        except ProviderError as exc:
            if "已存在" not in str(exc):
                raise

    def _list_dir(self, path: str) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        start = 0
        while True:
            data = self._send(
                "https://pan.baidu.com/api/list",
                params={"dir": path, "order": "name", "start": start, "num": 1000,
                        "bdstoken": self.bdstoken()},
            )
            page = data.get("list") or []
            entries.extend(page)
            if len(page) < 1000:
                break
            start += len(page)
            if start > 100000:
                break
        return entries

    def _walk(self, root: str) -> list[RemoteFile]:
        out: list[RemoteFile] = []

        def walk(path: str, prefix: str, depth: int) -> None:
            if depth > 10:
                return
            for item in self._list_dir(path):
                name = str(item.get("server_filename") or item.get("path", "").rsplit("/", 1)[-1])
                child = f"{prefix}/{name}" if prefix else name
                if str(item.get("isdir")) == "1":
                    walk(str(item.get("path")), child, depth + 1)
                else:
                    out.append(RemoteFile(
                        relpath=safe_relpath(child),
                        size=int(item.get("size") or 0),
                        remote_path=str(item.get("path") or ""),
                        file_id=str(item.get("fs_id") or ""),
                        extra={"md5": item.get("md5")},
                    ))

        walk(root, "", 0)
        return out

    def prepare(self, source: str, passcode: str, task_id: str,
                progress=None) -> Prepared:
        surl, url_pwd, _ = parse_baidu_share(source)
        if not surl:
            raise ProviderError("无法识别百度分享链接，请粘贴 https://pan.baidu.com/s/... 格式", "bad_source")
        pwd = passcode or url_pwd
        self._tick(progress, "正在校验百度分享…")
        page = self._share_page(surl, pwd)
        shareid = page.get("shareid")
        share_uk = page.get("share_uk")
        file_list = page.get("file_list") or []
        if not shareid or not share_uk or not file_list:
            raise ProviderError("百度分享信息不完整或分享已失效", "empty")
        title = str(page.get("title") or file_list[0].get("server_filename")
                    or f"百度分享 {surl[:6]}").strip() or "百度分享"

        remote_dir = f"/CloudShare-{task_id[:10]}"
        self._tick(progress, "正在创建百度中转目录…")
        self._create_dir(remote_dir)
        try:
            fsids = [int(f.get("fs_id")) for f in file_list if f.get("fs_id") is not None]
            self._tick(progress, "正在转存到百度中转目录…")
            self._send(
                "https://pan.baidu.com/share/transfer",
                method="POST",
                params={"shareid": shareid, "from": share_uk, "bdstoken": self.bdstoken(),
                        "ondup": "newcopy", "async": "2"},
                form={"fsidlist": json.dumps(fsids), "path": remote_dir},
                timeout=90,
            )
        except Exception:
            self._delete_dir(remote_dir)
            raise

        self._tick(progress, "等待百度转存完成…")
        files: list[RemoteFile] = []
        last_count = -1
        stable = 0
        deadline = time.time() + 600
        while time.time() < deadline:
            time.sleep(2.5)
            files = self._walk(remote_dir)
            count = len(files)
            if count > 0 and count == last_count:
                stable += 1
                if stable >= 2:
                    break
            else:
                stable = 0
            last_count = count
            self._tick(progress, f"转存中，已发现 {count} 个文件…")
        if not files:
            self._delete_dir(remote_dir)
            raise ProviderError("转存后未找到文件（分享可能禁止转存或账号空间不足）", "empty")

        if len(files) > 1:
            prefix = files[0].relpath.split("/", 1)[0] + "/"
            if all(f.relpath.startswith(prefix) for f in files) and len({f.relpath.split("/", 1)[0] for f in files}) == 1:
                for f in files:
                    f.relpath = f.relpath[len(prefix):]
        return Prepared(title=title, files=files, remote_tmp=remote_dir,
                        meta={"shareid": shareid, "dir": remote_dir})

    def _delete_dir(self, path: str) -> None:
        try:
            self._send(
                "https://pan.baidu.com/api/filemanager",
                params={"opera": "delete", "bdstoken": self.bdstoken(), "async": 0, "onnest": "fail"},
                form={"filelist": json.dumps([{"path": path}])},
            )
        except Exception:
            pass

    def cleanup(self, prepared: Prepared) -> None:
        path = prepared.remote_tmp or (prepared.meta or {}).get("dir")
        if path:
            self._delete_dir(str(path))

    def open(self, remote: RemoteFile, offset: int = 0):
        quoted = urllib.parse.quote(remote.remote_path, safe="")
        url = (f"https://d.pcs.baidu.com/rest/2.0/pcs/file?method=download"
               f"&app_id=250528&path={quoted}")
        headers = {
            "User-Agent": DOWNLOAD_UA,
            "Cookie": cookie_header(self.cookies),
            "Referer": "https://pan.baidu.com/",
        }
        if offset > 0:
            headers["Range"] = f"bytes={offset}-"
        stream = open_stream(url, headers=headers, timeout=180)
        if offset > 0 and stream.status == 200:
            skipped = 0
            while skipped < offset:
                chunk = stream.read(min(256 * 1024, offset - skipped))
                if not chunk:
                    break
                skipped += len(chunk)
        return stream

    # -- QR login --------------------------------------------------------

    @staticmethod
    def qr_start() -> dict[str, str]:
        gid = uuid.uuid4().hex.upper()
        data = _passport_json(
            "https://passport.baidu.com/v2/api/getqrcode",
            {"lp": "pc", "qrloginfrom": "pc", "gid": gid,
             "callback": "tangram_guid_callback", "apiver": "v3",
             "tt": int(time.time() * 1000), "tpl": "netdisk"},
        )
        sign = str(data.get("sign") or "")
        img = str(data.get("imgurl") or "")
        if not sign or not img:
            raise ProviderError("百度二维码获取失败", "qr")
        if img.startswith("//"):
            img = "https:" + img
        elif not img.startswith("http"):
            img = "https://" + img
        return {"sign": sign, "image_url": img, "gid": gid}

    @staticmethod
    def qr_poll(sign: str, gid: str = "") -> dict[str, Any]:
        try:
            data = _passport_json(
                "https://passport.baidu.com/channel/unicast",
                {"channel_id": sign, "tpl": "netdisk", "apiver": "v3",
                 "tt": int(time.time() * 1000), "gid": gid,
                 "callback": "tangram_guid_callback"},
                timeout=18,
            )
        except (OSError, TimeoutError):
            return {"status": "waiting"}
        except Exception as exc:
            message = str(exc)
            if "timeout" in message.lower() or "timed out" in message.lower() or "404" in message:
                return {"status": "waiting"}
            return {"status": "waiting", "message": message}
        channel = data.get("channel_v")
        if not channel:
            errno = data.get("errno")
            if errno == 1:
                return {"status": "waiting"}
            return {"status": "waiting"}
        try:
            payload = json.loads(channel) if isinstance(channel, str) else channel
        except ValueError:
            return {"status": "waiting"}
        status = payload.get("status")
        if status != 0:
            # -1 scanned, -2 cancelled etc.
            return {"status": "waiting", "message": payload.get("msg") or "已扫码，请在手机上确认"}
        v = str(payload.get("v") or "")
        if not v:
            return {"status": "error", "message": "百度登录未返回凭证"}
        cookies = _baidu_cookie_from_v(v)
        if not cookies.get("BDUSS"):
            return {"status": "error", "message": "扫码成功但未获取到 BDUSS"}
        return {"status": "ok", "cookies": cookies}


def _passport_json(url: str, params: dict[str, Any], timeout: int = 30) -> dict:
    resp = request(url, params=params, headers={
        "User-Agent": BROWSER_UA,
        "Referer": "https://pan.baidu.com/",
        "Accept": "*/*",
    }, timeout=timeout)
    text = resp.text()
    if "(" in text and text.rstrip().endswith(")"):
        text = text[text.find("(") + 1:text.rfind(")")]
    return json.loads(text)


def _baidu_cookie_from_v(v: str) -> dict[str, str]:
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    try:
        if v.startswith("http"):
            req = urllib.request.Request(v, headers={"User-Agent": BROWSER_UA,
                                                     "Referer": "https://pan.baidu.com/"})
            with opener.open(req, timeout=30) as resp:
                resp.read(1024 * 1024)
        else:
            return {"BDUSS": v}
    except Exception:
        pass
    return {c.name: c.value for c in jar if c.domain and "baidu.com" in c.domain}
