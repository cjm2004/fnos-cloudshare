"""Quark (夸克网盘) provider.

Share links are resolved, saved into a short-lived folder of the admin's own
drive, downloaded once from the NAS, and the folder is removed afterwards.
"""
from __future__ import annotations

import http.cookiejar
import json
import os
import re
import time
import urllib.parse
import urllib.request
import uuid
from typing import Any

from httpclient import HTTPError, Response, open_stream, request
from providers.base import Prepared, Provider, ProviderError, RemoteFile
from util import cookie_header, detect_provider, parse_cookie_header, parse_quark_share, safe_relpath

API = os.environ.get("CS_QUARK_API", "https://drive.quark.cn/1/clouddrive")
SHARE_API = os.environ.get("CS_QUARK_SHARE_API", API)
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) quark-cloud-drive/2.5.20 Chrome/100.0.4896.160 "
    "Electron/18.3.5.4-b478491100 Safari/537.36 Channel/pckk_other_ch"
)
REFERER = "https://pan.quark.cn"


class QuarkProvider(Provider):
    type = "quark"
    label = "夸克网盘"

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        raw = config.get("cookie") or config.get("cookies") or ""
        if isinstance(raw, dict):
            self.cookies = {str(k): str(v) for k, v in raw.items()}
        else:
            self.cookies = parse_cookie_header(str(raw))
        if not self.cookies:
            raise ProviderError("夸克 Cookie 为空", "bad_config")
        self.api = API
        self.share_api = SHARE_API
        self._last_error = ""
        self._member_type_cache: str | None = None

    # -- low level -------------------------------------------------------

    def _absorb(self, resp: Response) -> None:
        for header in resp.headers.get_all("Set-Cookie") or []:
            pair = header.split(";", 1)[0]
            if "=" in pair:
                key, val = pair.split("=", 1)
                key = key.strip()
                if key in ("__puus", "__pus", "__kp", "__uid"):
                    self.cookies[key] = val.strip()

    def _request(self, base: str, path: str, method: str = "GET",
                 params: dict[str, Any] | None = None,
                 json_data: Any = None, timeout: int = 40,
                 raise_auth: bool = True) -> dict[str, Any]:
        query = {"pr": "ucpro", "fr": "pc", "uc_param_str": ""}
        if params:
            query.update(params)
        headers = {
            "Cookie": cookie_header(self.cookies),
            "Referer": REFERER,
            "User-Agent": UA,
            "Origin": "https://pan.quark.cn",
            "Accept": "application/json, text/plain, */*",
        }
        try:
            resp = request(base.rstrip("/") + "/" + path.lstrip("/"), method=method,
                           headers=headers, params=query, json_data=json_data, timeout=timeout)
        except HTTPError as exc:
            message = ""
            qcode = None
            try:
                err = json.loads(exc.body.decode("utf-8", "replace"))
                message = str(err.get("message") or err.get("msg") or "")
                qcode = err.get("code")
            except Exception:
                message = exc.body[:120].decode("utf-8", "replace").strip()
            if exc.status in (401, 403) or qcode in (31001, 31002, 31003, 31004):
                raise ProviderError("夸克登录已失效，请重新扫码或更新 Cookie", "auth") from exc
            if message:
                raise ProviderError(f"夸克: {message}", f"quark_{qcode or exc.status}") from exc
            raise ProviderError(f"夸克接口请求失败: HTTP {exc.status}", "http") from exc
        self._absorb(resp)
        try:
            data = resp.json()
        except ValueError:
            raise ProviderError("夸克返回了无法解析的响应", "bad_response")
        status = data.get("status")
        code = data.get("code")
        if (isinstance(status, int) and status >= 400) or (isinstance(code, int) and code != 0):
            message = str(data.get("message") or data.get("msg") or f"错误码 {code or status}")
            low = message.lower()
            if any(x in low for x in ("login", "登录", "token", "auth", "unauthorized")) or code in (31001, 31002, 31003, 31004):
                raise ProviderError("夸克登录已失效，请重新扫码或更新 Cookie", "auth")
            raise ProviderError(f"夸克: {message}", "api")
        return data

    def _post(self, path: str, body: Any, base: str | None = None, timeout: int = 45) -> dict:
        return self._request(base or self.api, path, "POST", json_data=body, timeout=timeout)

    def _get(self, path: str, params: dict | None = None, base: str | None = None,
             timeout: int = 45) -> dict:
        return self._request(base or self.api, path, "GET", params=params, timeout=timeout)

    # -- interface -------------------------------------------------------

    def _member_type(self) -> str:
        """当前账号的会员类型（缓存）；SVIP 类可走高速通道。"""
        if self._member_type_cache is not None:
            return self._member_type_cache
        try:
            data = self._get("/member", {
                "fetch_subscribe": "false", "_ch": "home", "fetch_identity": "false",
            })
            self._member_type_cache = str((data.get("data") or {}).get("member_type") or "").upper()
        except Exception:
            self._member_type_cache = ""
        return self._member_type_cache

    def test(self) -> dict[str, Any]:
        data = self._get("/member", {
            "fetch_subscribe": "false", "_ch": "home", "fetch_identity": "false",
        })
        member = data.get("data") or {}
        nickname = ""
        try:
            info = self._get("/account/info", {"fr": "pc", "platform": "pc"},
                             base="https://pan.quark.cn", timeout=20)
            block = info.get("data") or {}
            nickname = block.get("nickname") or block.get("nick_name") or block.get("nickname", "")
        except Exception:
            pass
        member_type = str(member.get("member_type") or "").upper()
        vip = "会员" if member_type and member_type != "NORMAL" else "普通用户"
        detail = {
            "nickname": nickname or "夸克账号",
            "member_type": member_type or "NORMAL",
            "vip": vip,
            "total": int(member.get("total_capacity") or 0),
            "used": int(member.get("use_capacity") or 0),
        }
        return {"nickname": detail["nickname"], "detail": detail,
                "capacity": {"total": detail["total"], "used": detail["used"]}}

    def _folder(self, name: str) -> str:
        data = self._post("/file", {
            "dir_init_lock": False,
            "dir_path": "",
            "file_name": name,
            "pdir_fid": "0",
        })
        fid = str((data.get("data") or {}).get("fid") or "")
        if not fid:
            raise ProviderError("夸克创建中转目录失败", "api")
        return fid

    def _wait_task(self, task_id: str, progress=None, timeout: int = 600) -> None:
        if not task_id:
            return
        started = time.time()
        index = 0
        while time.time() - started < timeout:
            data = self._get("/task", {"task_id": task_id, "retry_index": index})
            block = data.get("data") or {}
            status = block.get("status")
            if status == 2:
                return
            if status == 3:
                raise ProviderError(f"夸克转存失败: {block.get('message') or '任务失败'}", "transfer")
            index += 1
            if progress:
                progress("正在转存到夸克中转目录…", 0, 0)
            time.sleep(1.2)
        raise ProviderError("夸克转存超时", "timeout")

    def _list_own(self, fid: str) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        page = 1
        while True:
            data = self._get("/file/sort", {
                "pdir_fid": fid, "_page": page, "_size": 100,
                "_fetch_total": "1", "fetch_all_file": "1",
                "fetch_risk_file_name": "1",
                "_sort": "file_type:asc,file_name:asc",
            })
            block = data.get("data") or {}
            entries.extend(block.get("list") or [])
            total = int((data.get("metadata") or {}).get("_total") or 0)
            if page * 100 >= total:
                break
            page += 1
            if page > 200:
                break
        return entries

    def _walk_own(self, fid: str, prefix: str = "", depth: int = 0) -> list[RemoteFile]:
        if depth > 8:
            return []
        out: list[RemoteFile] = []
        for item in self._list_own(fid):
            name = str(item.get("file_name") or "file")
            child = safe_relpath(f"{prefix}/{name}") if prefix else safe_relpath(name)
            is_dir = not bool(item.get("file", True))
            if is_dir:
                out.extend(self._walk_own(str(item.get("fid")), child, depth + 1))
            else:
                out.append(RemoteFile(
                    relpath=child,
                    size=int(item.get("size") or 0),
                    file_id=str(item.get("fid") or ""),
                    remote_path=child,
                    extra={"category": item.get("category"), "updated": item.get("updated_at")},
                ))
        return out

    def _share_detail(self, share_id: str, stoken: str, pdir_fid: str = "0",
                      page: int = 1, size: int = 100) -> dict[str, Any]:
        return self._get("/share/sharepage/detail", {
            "pwd_id": share_id, "stoken": stoken, "pdir_fid": pdir_fid, "force": "0",
            "_page": page, "_size": size, "_fetch_banner": 1, "_fetch_share": 1,
            "_fetch_total": 1, "_sort": "file_type:asc,file_name:asc",
        }, base=self.share_api)

    def _walk_share(self, share_id: str, stoken: str, pdir_fid: str = "0",
                    prefix: str = "", depth: int = 0,
                    progress=None) -> list[RemoteFile]:
        """List share entries.  For the owner, each fid is a normal own-drive fid."""
        if depth > 8:
            return []
        out: list[RemoteFile] = []
        page = 1
        while True:
            data = self._share_detail(share_id, stoken, pdir_fid, page)
            block = data.get("data") or {}
            items = block.get("list") or []
            total = int((data.get("metadata") or {}).get("_total") or 0)
            for item in items:
                name = str(item.get("file_name") or "file")
                child = safe_relpath(f"{prefix}/{name}") if prefix else safe_relpath(name)
                is_dir = bool(item.get("dir")) or (item.get("file") is False)
                if is_dir:
                    out.extend(self._walk_share(share_id, stoken, str(item.get("fid")),
                                                child, depth + 1, progress))
                else:
                    out.append(RemoteFile(
                        relpath=child,
                        size=int(item.get("size") or 0),
                        file_id=str(item.get("fid") or ""),
                        remote_path=child,
                        extra={"direct": True, "category": item.get("category")},
                    ))
                self._tick(progress, f"已发现 {len(out)} 个文件…")
            if page * 100 >= total or len(items) < 100:
                break
            page += 1
            if page > 100:
                break
        return out

    def prepare(self, source: str, passcode: str, task_id: str,
                progress=None) -> Prepared:
        share_id, url_pwd = parse_quark_share(source)
        if not share_id:
            raise ProviderError("无法识别夸克分享链接，请粘贴 https://pan.quark.cn/s/... 格式", "bad_source")
        pwd = passcode or url_pwd
        self._tick(progress, "正在获取夸克分享信息…")
        try:
            token_resp = self._post("/share/sharepage/token", {
                "pwd_id": share_id,
                "passcode": pwd or "",
                "support_visit_limit_private_share": True,
            }, base=self.share_api)
        except ProviderError as exc:
            if "提取" in str(exc) or "passcode" in str(exc).lower():
                raise ProviderError("分享提取码错误或缺失", "passcode") from exc
            raise
        stoken = str((token_resp.get("data") or {}).get("stoken") or "")
        if not stoken:
            raise ProviderError("夸克分享 token 获取失败（提取码可能错误）", "passcode")

        detail = self._get("/share/sharepage/detail", {
            "pwd_id": share_id, "stoken": stoken, "pdir_fid": "0", "force": "0",
            "_page": 1, "_size": 100, "_fetch_banner": 1, "_fetch_share": 1,
            "_fetch_total": 1, "_sort": "file_type:asc,file_name:asc",
        }, base=self.share_api)
        data = detail.get("data") or {}
        share_info = data.get("share") or {}
        items = data.get("list") or []
        if not items:
            raise ProviderError("分享为空或已失效", "empty")
        title = (share_info.get("title") or items[0].get("file_name")
                 or f"夸克分享 {share_id[:6]}")
        title = str(title).strip() or "夸克分享"

        # If the admin shares their own drive, Quark refuses "save your own
        # share" (41017).  The share entries are normal own-drive fids, so we
        # can download them directly without a transfer.
        if int(data.get("is_owner") or 0) == 1:
            self._tick(progress, "自己的分享，直接读取原文件…")
            files = self._walk_share(share_id, stoken, progress=progress)
            if not files:
                raise ProviderError("分享中没有可下载的文件", "empty")
            _flatten_single_dir(files)
            return Prepared(title=title, files=files, remote_tmp="",
                            meta={"share_id": share_id, "direct": True})

        self._tick(progress, "正在创建夸克中转目录…")
        folder = self._folder(f"CloudShare-{task_id[:10]}")
        try:
            self._tick(progress, "正在转存到夸克中转目录…")
            save = self._post("/share/sharepage/save", {
                "fid_list": [],
                "fid_token_list": [],
                "to_pdir_fid": folder,
                "pwd_id": share_id,
                "stoken": stoken,
                "pdir_fid": "0",
                "pdir_save_all": True,
                "exclude_fids": [],
                "scene": "link",
            }, base=self.share_api, timeout=90)
            task = str((save.get("data") or {}).get("task_id") or "")
            self._wait_task(task, progress)
        except Exception as exc:
            self._delete_folder(folder)
            text = str(exc)
            if "41017" in text or "自己的分享" in text:
                self._tick(progress, "自己的分享，改为直接读取原文件…")
                files = self._walk_share(share_id, stoken, progress=progress)
                if not files:
                    raise ProviderError("分享中没有可下载的文件", "empty") from exc
                _flatten_single_dir(files)
                return Prepared(title=title, files=files, remote_tmp="",
                                meta={"share_id": share_id, "direct": True})
            raise

        self._tick(progress, "正在读取中转目录文件…")
        files = []
        for attempt in range(10):
            files = self._walk_own(folder)
            if files:
                break
            time.sleep(1.5)
        if not files:
            self._delete_folder(folder)
            raise ProviderError("转存后未找到文件（分享可能禁止转存）", "empty")

        _flatten_single_dir(files)
        return Prepared(title=title, files=files, remote_tmp=folder,
                        meta={"share_id": share_id, "folder": folder})

    def _delete_folder(self, fid: str) -> None:
        try:
            self._post("/file/delete", {
                "action_type": 1, "exclude_fids": [], "filelist": [fid],
            })
        except Exception:
            pass

    def cleanup(self, prepared: Prepared) -> None:
        fid = prepared.remote_tmp or (prepared.meta or {}).get("folder")
        if fid:
            self._delete_folder(str(fid))

    def open(self, remote: RemoteFile, offset: int = 0, length: int | None = None):
        data = self._post("/file/download", {"fids": [remote.file_id]})
        rows = data.get("data") or []
        if not rows:
            raise ProviderError("夸克未返回下载地址", "api")
        url = str(rows[0].get("download_url") or "")
        if not url:
            raise ProviderError("夸克下载地址为空", "api")
        # SVIP / 88VIP 走高速通道（夸克按 vip 参数限速）
        if self._member_type() in ("EXP_SVIP", "SVIP", "SUPER_VIP", "Z_VIP"):
            sep = "&" if "?" in url else "?"
            url += f"{sep}vip=9SVIPu"
        headers = {
            "Cookie": cookie_header(self.cookies),
            "Referer": REFERER,
            "User-Agent": UA,
            "Origin": "https://pan.quark.cn",
        }
        if length and length > 0:
            headers["Range"] = f"bytes={offset}-{offset + length - 1}"
        elif offset > 0:
            headers["Range"] = f"bytes={offset}-"
        stream = open_stream(url, headers=headers, timeout=120)
        if offset > 0 and stream.status == 200:
            # Server ignored Range: skip bytes locally.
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
        rid = str(uuid.uuid4())
        resp = request(
            "https://uop.quark.cn/cas/ajax/getTokenForQrcodeLogin",
            params={"client_id": "532", "v": "1.2", "request_id": rid},
            timeout=25,
        )
        data = resp.json()
        token = ((data.get("data") or {}).get("members") or {}).get("token")
        if not token:
            raise ProviderError(f"夸克二维码获取失败: {data.get('message') or ''}", "qr")
        params = {
            "token": token, "client_id": "532", "ssb": "weblogin",
            "uc_param_str": "",
            "uc_biz_str": "S:custom|OPT:SAREA@0|OPT:IMMERSIVE@1|OPT:BACK_BTN_STYLE@0",
        }
        url = "https://su.quark.cn/4_eMHBJ?" + urllib.parse.urlencode(params)
        return {"token": token, "url": url}

    @staticmethod
    def qr_poll(token: str) -> dict[str, Any]:
        rid = str(uuid.uuid4())
        resp = request(
            "https://uop.quark.cn/cas/ajax/getServiceTicketByQrcodeToken",
            params={"client_id": "532", "v": "1.2", "token": token, "request_id": rid},
            timeout=25,
        )
        data = resp.json()
        status = data.get("status")
        members = (data.get("data") or {}).get("members") or {}
        ticket = members.get("service_ticket")
        if status == 2000000 and ticket:
            cookies = _quark_cookie_from_ticket(ticket)
            if not cookies:
                return {"status": "error", "message": "扫码成功但未获取到登录 Cookie"}
            return {"status": "ok", "cookies": cookies}
        if status in (50004002, 50004003, 50004004):
            return {"status": "expired", "message": "二维码已失效，请刷新"}
        if status == 50004001:
            return {"status": "waiting", "message": "等待扫码"}
        message = str(data.get("message") or "")
        if "scan" in message.lower() or "wait" in message.lower():
            return {"status": "waiting", "message": "等待扫码"}
        return {"status": "waiting", "message": message or "等待扫码"}


def _quark_cookie_from_ticket(ticket: str) -> dict[str, str]:
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    url = "https://pan.quark.cn/account/info?" + urllib.parse.urlencode({"st": ticket, "lw": "scan"})
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Referer": "https://pan.quark.cn/",
        "Accept": "application/json, text/plain, */*",
    })
    try:
        with opener.open(req, timeout=30) as resp:
            resp.read(1024 * 1024)
    except Exception:
        pass
    cookies = {c.name: c.value for c in jar if c.domain and "quark.cn" in c.domain}
    if "__puus" not in cookies:
        # Some flows only set __pus; keep whatever the account API returned.
        pass
    return cookies


def _flatten_single_dir(files: list[RemoteFile]) -> None:
    """Drop one redundant top-level directory from share paths."""
    if len(files) <= 1:
        return
    prefix = files[0].relpath.split("/", 1)[0] + "/"
    if all(f.relpath.startswith(prefix) for f in files) and len({f.relpath.split("/", 1)[0] for f in files}) == 1:
        for f in files:
            f.relpath = f.relpath[len(prefix):]
