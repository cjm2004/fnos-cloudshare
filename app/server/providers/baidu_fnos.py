"""百度网盘（飞牛官方应用 P2P 联动）.

This provider talks to the official ``baidu.netdisk`` fnOS application's own
web API using an authenticated fnOS browser cookie.  The official app performs
the transfer and hands the download to its P2P client, so downloads can use
the fnOS/Baidu acceleration path instead of a throttled public dlink.

The admin supplies the fnOS ``ost`` cookie (see the account form guide); it is
stored encrypted by CloudShare and is only sent to the local fnOS gateway.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from providers.base import Prepared, Provider, ProviderError, RemoteFile
from util import parse_baidu_share, safe_relpath

APP_ID = "116623829"
DEFAULT_BASE = "http://127.0.0.1:1000"
DEFAULT_STAGING = "/vol1/1000/下载/暂存/CloudShare"
# Written by the optional fnos-refresh helper; preferred over the stored cookie.
DEFAULT_COOKIE_FILE = "/vol1/@appdata/cloudshare/fnos-cookie.json"


class BaiduFnosProvider(Provider):
    type = "baidu_fnos"
    label = "百度网盘（飞牛 P2P 联动）"

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        self.base = str(config.get("fnos_url") or DEFAULT_BASE).strip().rstrip("/")
        raw = str(config.get("fnos_cookie") or config.get("cookie") or "").strip()
        if raw.lower().startswith("cookie:"):
            raw = raw[7:].strip()
        if raw and "=" not in raw:
            raw = "ost=" + raw
        self.cookie = raw
        if not self.cookie:
            raise ProviderError(
                "请填写飞牛 fnOS 登录 Cookie（至少包含 ost）。"
                "在飞牛网页登录后打开百度网盘应用，从浏览器开发者工具复制 Cookie。",
                "bad_config")
        self.cookie_file = str(config.get("fnos_cookie_file") or DEFAULT_COOKIE_FILE).strip()
        refreshed = self._read_cookie_file()
        if refreshed:
            self.cookie = refreshed
        staging = str(config.get("fnos_download_dir") or DEFAULT_STAGING).strip()
        # Migrate the legacy default (a shared user folder that the package
        # user cannot write to) to the dedicated subdirectory.
        if staging.rstrip("/") == "/vol1/1000/下载/暂存":
            staging = DEFAULT_STAGING
        self.staging_root = staging
        self._user: dict[str, Any] | None = None

    def _read_cookie_file(self) -> str:
        """Return ``ost=...; osrt=...`` from the refresh file when available."""
        try:
            with open(self.cookie_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return ""
        ost = str(data.get("ost") or "").strip()
        osrt = str(data.get("osrt") or "").strip()
        if not ost:
            return ""
        parts = [f"ost={ost}"]
        if osrt:
            parts.append(f"osrt={osrt}")
        return "; ".join(parts)

    # -- local fnOS gateway ---------------------------------------------

    @staticmethod
    def _multipart(fields: dict[str, Any]) -> tuple[str, bytes]:
        boundary = "----CloudShare" + uuid.uuid4().hex
        chunks: list[bytes] = []
        for key, value in fields.items():
            chunks.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n"
                f"{value}\r\n".encode("utf-8"))
        chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
        return f"multipart/form-data; boundary={boundary}", b"".join(chunks)

    def _call(self, path: str, method: str = "GET",
              params: dict[str, Any] | None = None,
              fields: dict[str, Any] | None = None,
              payload: dict[str, Any] | None = None,
              timeout: int = 60) -> dict[str, Any]:
        url = self.base + "/app-baidu-netdisk/api/v1" + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = {
            "Cookie": self.cookie,
            "User-Agent": "CloudShare-BaiduFnos/1.0",
            "Accept": "application/json, text/plain, */*",
        }
        body = None
        if fields is not None:
            ctype, body = self._multipart(fields)
            headers["Content-Type"] = ctype
        elif payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=body, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read(8 * 1024 * 1024)
        except urllib.error.HTTPError as exc:
            raw = exc.read(64 * 1024)
            try:
                data = json.loads(raw.decode("utf-8", "replace"))
                msg = data.get("msg") or data.get("show_msg") or f"HTTP {exc.code}"
            except Exception:
                msg = f"HTTP {exc.code}"
            raise ProviderError(f"飞牛百度网盘接口失败: {msg}", "http") from exc
        except Exception as exc:
            raise ProviderError(f"无法连接飞牛百度网盘应用: {exc}", "http") from exc
        try:
            data = json.loads(raw.decode("utf-8", "replace"))
        except Exception as exc:
            raise ProviderError("飞牛百度网盘应用返回了无法解析的响应", "bad_response") from exc
        if path == "/user/info":
            if data.get("code") not in (0, "0"):
                raise ProviderError(
                    "飞牛登录态无效或已过期，请重新复制 fnOS Cookie。", "auth")
            return data
        if "errno" in data and data.get("errno") not in (0, "0", None):
            msg = data.get("show_msg") or data.get("errmsg") or "请求失败"
            code = "passcode" if data.get("errno") in (13003, -9) else "api"
            raise ProviderError(f"百度网盘错误 {data.get('errno')}: {msg}", code)
        if data.get("code") not in (0, "0", None):
            raise ProviderError(str(data.get("msg") or "飞牛应用请求失败"), "api")
        return data

    def _user_info(self) -> dict[str, Any]:
        if self._user:
            return self._user
        data = self._call("/user/info")
        info = data.get("data") or {}
        if not info.get("uk"):
            raise ProviderError("飞牛百度网盘应用未返回账号信息", "auth")
        self._user = info
        return info

    # -- official app share/download ------------------------------------

    def ping(self) -> dict[str, Any]:
        """Cheap liveness check: only /user/info, keeps the fnOS session warm."""
        info = self._user_info()
        return {"uk": str(info.get("uk") or "")}

    def test(self) -> dict[str, Any]:
        info = self._user_info()
        nas = self._call("/p/rest/2.0/xpan/nas", params={"method": "uinfo", "vip_version": "v2"})
        nick = str(nas.get("baidu_name") or nas.get("netdisk_name") or "百度网盘账号")
        try:
            quota = self._call("/p/api/quota", params={"checkfree": 1, "checkexpire": 1})
        except Exception:
            quota = {}
        total = int(quota.get("total") or 0)
        used = int(quota.get("used") or 0)
        return {"nickname": nick,
                "detail": {"nickname": nick, "uk": str(info.get("uk")),
                           "source": "飞牛百度网盘 P2P", "vip": "飞牛会员"},
                "capacity": {"total": total, "used": used} if total else None}

    def _share_verify(self, short_url: str, pwd: str) -> str:
        info = self._user_info()
        data = self._call("/p/apaas/1.0/share/verify",
                          method="POST",
                          params={"short_url": short_url, "appid": APP_ID, "product": "netdisk"},
                          fields={"pwd": pwd})
        spwd = str((data.get("data") or {}).get("spwd") or "")
        if not spwd:
            raise ProviderError("百度网盘提取码验证失败", "passcode")
        return spwd

    def _share_list(self, short_url: str, spwd: str, directory: str = "/") -> list[dict[str, Any]]:
        data = self._call("/p/apaas/1.0/share/list",
                          method="POST",
                          params={"short_url": short_url, "appid": APP_ID, "product": "netdisk"},
                          fields={"spwd": spwd, "dir": directory,
                                  "page": 1, "page_size": 100,
                                  "order_by": "name", "desc_order": 0})
        return list((data.get("data") or {}).get("list") or [])

    def _share_info(self, short_url: str, spwd: str) -> dict[str, Any]:
        try:
            data = self._call("/p/apaas/1.0/share/info",
                              method="POST",
                              params={"short_url": short_url, "appid": APP_ID, "product": "netdisk"},
                              fields={"spwd": spwd})
            return data.get("data") or {}
        except ProviderError:
            return {}

    def _share_tree(self, short_url: str, spwd: str, directory: str = "/",
                    prefix: str = "", out: list[dict[str, Any]] | None = None,
                    depth: int = 0) -> list[dict[str, Any]]:
        out = out if out is not None else []
        if depth > 20:
            return out
        for item in self._share_list(short_url, spwd, directory):
            name = str(item.get("server_filename") or "").strip()
            if not name:
                continue
            rel = safe_relpath((prefix + "/" + name) if prefix else name, "")
            if not rel:
                continue
            if int(item.get("isdir") or 0) == 1:
                self._share_tree(short_url, spwd, str(item.get("path") or (directory.rstrip("/") + "/" + name)),
                                 rel, out, depth + 1)
            else:
                out.append({**item, "relpath": rel,
                            "size": int(item.get("size") or 0)})
        return out

    def _transfer(self, short_url: str, spwd: str, fsids: list[str], device_id: str) -> list[str]:
        data = self._call("/p/apaas/1.0/share/transfer",
                          method="POST",
                          params={"short_url": short_url, "device_id": device_id,
                                  "appid": APP_ID, "product": "netdisk"},
                          fields={"spwd": spwd,
                                  "fsid_list": json.dumps(fsids, separators=(",", ":")),
                                  "to_path": "/我的资源", "async": 2, "ondup": "newcopy"},
                          timeout=90)
        task_id = str((data.get("data") or {}).get("task_id") or "")
        if not task_id:
            raise ProviderError("官方 App 没有返回转存任务 ID", "api")
        deadline = time.time() + 300
        last: dict[str, Any] = {}
        while time.time() < deadline:
            q = self._call("/p/apaas/1.0/share/taskquery",
                           params={"appid": APP_ID, "task_id": task_id})
            last = q.get("data") or {}
            if str(last.get("status")) == "success":
                out = []
                for row in (last.get("desc") or {}).get("list") or []:
                    if row.get("to_fs_id"):
                        out.append(str(row["to_fs_id"]))
                if out:
                    return out
                raise ProviderError("官方 App 转存成功但没有返回文件 ID", "api")
            time.sleep(1.5)
        raise ProviderError(f"官方 App 转存超时: {last.get('status') or ''}", "timeout")

    def _download_to_nas(self, target: Path, fsids: list[str]) -> None:
        numeric = []
        for fsid in fsids:
            try:
                numeric.append(int(fsid))
            except (TypeError, ValueError):
                continue
        if not numeric:
            raise ProviderError("官方 App 没有可下载的文件 ID", "empty")
        data = self._call("/fileTask/downloadToNas", method="POST",
                          payload={"targetPath": str(target), "fsIds": numeric, "rtype": 1},
                          timeout=60)
        if data.get("code") not in (0, "0", None):
            raise ProviderError(str(data.get("msg") or "官方 App 创建下载任务失败"), "api")

    def prepare(self, source: str, passcode: str, task_id: str,
                progress=None) -> Prepared:
        short_url, url_pwd, _ = parse_baidu_share(source)
        if not short_url:
            raise ProviderError("无法识别百度网盘分享链接", "bad_source")
        pwd = passcode or url_pwd
        self._tick(progress, "正在通过飞牛百度网盘验证分享…")
        spwd = self._share_verify(short_url, pwd)
        self._tick(progress, "正在读取分享文件…")
        tree = self._share_tree(short_url, spwd)
        roots = self._share_list(short_url, spwd, "/")
        if not tree or not roots:
            raise ProviderError("百度网盘分享为空或已失效", "empty")
        total = sum(int(x.get("size") or 0) for x in tree)
        title = str(roots[0].get("server_filename") or "百度网盘分享")[:100]
        info = self._share_info(short_url, spwd)
        share_uk = str((info.get("link_info") or {}).get("share_uk") or "")
        my_uk = str(self._user_info().get("uk") or "")
        fsids = [str(x.get("fsid")) for x in roots if x.get("fsid")]
        if not fsids:
            raise ProviderError("分享中没有可下载的文件", "empty")
        if share_uk and my_uk and share_uk != my_uk:
            self._tick(progress, "正在转存到百度网盘…")
            fsids = self._transfer(short_url, spwd, fsids, str(self._user_info().get("deviceId") or ""))
        else:
            self._tick(progress, "自己的分享，直接交给飞牛百度网盘下载…")
        target = Path(self.staging_root) / f"cloudshare-{task_id[:12]}"
        # The official app rejects app-owned paths and creates directories as
        # the NAS user, which CloudShare then cannot delete.  Create the task
        # directory here with group/other write so both users can work in it.
        try:
            target.mkdir(parents=True, exist_ok=True)
            os.chmod(target, 0o777)
            os.chmod(target.parent, 0o2775 if target.parent.is_dir() else 0o775)
        except OSError as exc:
            raise ProviderError(
                f"无法创建临时下载目录 {target}：{exc}。请在应用中心重启/重装一次"
                "云盘共享以重建目录权限，或把临时下载目录改为可写路径。", "staging") from exc
        self._tick(progress, "正在创建飞牛百度网盘 P2P 下载任务…", 0, total)
        self._download_to_nas(target, fsids)
        deadline = time.time() + 3600
        stable_at = 0.0
        last_total = -1
        files: list[Path] = []
        started_at = time.time()
        while time.time() < deadline:
            time.sleep(2)
            files = [p for p in target.rglob("*") if p.is_file()] if target.exists() else []
            done = sum(p.stat().st_size for p in files)
            elapsed = time.time() - started_at
            # instantaneous rate over the last sample keeps the message honest
            # while the P2P engine is still in its connect/queue phase
            if done:
                speed = (done - max(0, last_total)) / 2.0 if last_total >= 0 else done / max(1.0, elapsed)
                if speed < 0:
                    speed = 0.0
                self._tick(
                    progress,
                    f"飞牛百度网盘 P2P 下载中 {done * 100 // max(1, total)}%"
                    f"（{done / 1048576:.1f}/{total / 1048576:.1f} MB，"
                    f"{speed / 1048576:.2f} MB/s）",
                    done, total)
            elif elapsed < 90:
                self._tick(progress, "已提交飞牛百度网盘，等待 P2P 引擎开始下载…", 0, total)
            else:
                self._tick(progress, "P2P 引擎仍未开始传输，请检查飞牛百度网盘 App 的传输列表",
                           0, total)
            if total and done >= total:
                if done == last_total:
                    stable_at += 2
                else:
                    stable_at = 0
                if stable_at >= 2:
                    break
            last_total = done
        else:
            raise ProviderError("飞牛百度网盘 P2P 下载超时", "timeout")
        if not files:
            raise ProviderError("飞牛百度网盘没有下载到文件", "empty")
        # Build paths relative to the target root.  The official app can add
        # a folder level for transferred shares; keep its actual structure.
        remote_files: list[RemoteFile] = []
        for path in files:
            rel = safe_relpath(str(path.relative_to(target)), "")
            if not rel:
                continue
            remote_files.append(RemoteFile(
                relpath=rel, size=path.stat().st_size,
                remote_path=str(path), file_id=str(path),
                extra={"local_path": str(path)},
            ))
        if not remote_files:
            raise ProviderError("飞牛百度网盘下载目录为空", "empty")
        return Prepared(title=title, files=remote_files, remote_tmp=str(target),
                        meta={"target": str(target)})

    def localize(self, remote: RemoteFile, dest) -> bool:
        """Move the file the official app downloaded instead of copying it."""
        src = str((remote.extra or {}).get("local_path") or remote.remote_path or "")
        if not src:
            return False
        try:
            src_path = Path(src)
            if not src_path.is_file():
                return False
        except OSError:
            return False
        # Only rename within the same filesystem.  It is atomic and avoids a
        # second full copy of the payload; cross-device moves fall back to the
        # normal streaming path so a failure never leaves a half file.
        try:
            os.replace(str(src_path), str(dest))
            return True
        except OSError:
            return False

    def open(self, remote: RemoteFile, offset: int = 0):
        path = str((remote.extra or {}).get("local_path") or remote.remote_path)
        fh = open(path, "rb")
        if offset:
            fh.seek(offset)
        return fh

    def cleanup(self, prepared: Prepared) -> None:
        target = (prepared.meta or {}).get("target") or prepared.remote_tmp
        if not target:
            return
        path = Path(str(target))
        # Files may be owned by the NAS user that the official app runs as.
        try:
            for child in path.rglob("*"):
                if child.is_file():
                    try:
                        os.chmod(child, 0o666)
                    except OSError:
                        pass
            shutil.rmtree(path, ignore_errors=True)
        except OSError:
            pass
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
