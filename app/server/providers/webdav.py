"""WebDAV provider (RFC 4918)."""
from __future__ import annotations

import base64
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any

from httpclient import HTTPError, open_stream, request
from providers.base import Prepared, Provider, ProviderError, RemoteFile
from util import safe_filename, safe_relpath

DAV_NS = "{DAV:}"
PROPFIND_BODY = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<d:propfind xmlns:d="DAV:"><d:prop>'
    "<d:displayname/><d:getcontentlength/><d:getlastmodified/>"
    "<d:getcontenttype/><d:resourcetype/>"
    "</d:prop></d:propfind>"
)
MAX_FILES = 3000


class WebDAVProvider(Provider):
    type = "webdav"
    label = "WebDAV"

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        self.base_url = str(config.get("url") or "").strip().rstrip("/")
        self.username = str(config.get("username") or "")
        self.password = str(config.get("password") or "")
        self.root = "/" + safe_relpath(config.get("root") or "", "").strip("/")
        if not self.base_url.startswith(("http://", "https://")):
            raise ProviderError("WebDAV 地址必须以 http:// 或 https:// 开头", "bad_config")
        token = base64.b64encode(f"{self.username}:{self.password}".encode("utf-8")).decode()
        self.auth = f"Basic {token}"

    # -- helpers ---------------------------------------------------------

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {"Authorization": self.auth, "Accept": "*/*"}
        if extra:
            headers.update(extra)
        return headers

    def _url(self, relpath: str) -> str:
        rel = safe_relpath(relpath, "") if relpath else ""
        base = self.base_url + self.root.rstrip("/")
        if not rel:
            return base or self.base_url
        return base.rstrip("/") + "/" + urllib.parse.quote(rel, safe="/-_.~!$&'()*+,;=:@")

    def _parse(self, xml_bytes: bytes, base_rel: str,
               include_self: bool = False) -> list[dict[str, Any]]:
        try:
            root = ET.fromstring(xml_bytes)
        except ET.ParseError as exc:
            raise ProviderError(f"WebDAV 返回的 XML 无法解析: {exc}", "bad_xml") from exc
        out: list[dict[str, Any]] = []
        base_prefix = self.base_url + self.root.rstrip("/")
        for node in root.findall(f".//{DAV_NS}response"):
            href = (node.findtext(f"{DAV_NS}href") or "").strip()
            if not href:
                continue
            parsed = urllib.parse.urlsplit(href)
            full_path = urllib.parse.unquote(parsed.path)
            # Accept absolute URLs on the same host and absolute paths.
            base_path = urllib.parse.urlsplit(base_prefix).path.rstrip("/")
            if full_path.startswith(base_path):
                rel = full_path[len(base_path):].strip("/")
            else:
                rel = full_path.strip("/")
            if rel == base_rel.strip("/") or (not rel and not base_rel):
                if not include_self:
                    continue
            prop = node.find(f"{DAV_NS}propstat/{DAV_NS}prop")
            if prop is None:
                continue
            display = prop.findtext(f"{DAV_NS}displayname") or rel.rsplit("/", 1)[-1]
            is_dir = prop.find(f"{DAV_NS}resourcetype/{DAV_NS}collection") is not None
            try:
                size = int(prop.findtext(f"{DAV_NS}getcontentlength") or 0)
            except ValueError:
                size = 0
            out.append({
                "href": href,
                "relpath": safe_relpath(rel),
                "name": display,
                "size": max(0, size),
                "isdir": is_dir,
                "mime": prop.findtext(f"{DAV_NS}getcontenttype") or "",
                "modified": prop.findtext(f"{DAV_NS}getlastmodified") or "",
            })
        return out

    def _list(self, relpath: str) -> list[dict[str, Any]]:
        url = self._url(relpath)
        try:
            resp = request(
                url, method="PROPFIND",
                headers=self._headers({"Depth": "1", "Content-Type": "application/xml; charset=utf-8"}),
                timeout=45,
            )
        except HTTPError as exc:
            if exc.status == 404 and not url.endswith("/"):
                try:
                    resp = request(
                        url + "/", method="PROPFIND",
                        headers=self._headers({"Depth": "1", "Content-Type": "application/xml; charset=utf-8"}),
                        timeout=45,
                    )
                except HTTPError as retry_exc:
                    raise ProviderError(f"WebDAV 路径不存在或不可访问（HTTP {retry_exc.status}）",
                                        "not_found") from retry_exc
            elif exc.status == 404:
                raise ProviderError("WebDAV 路径不存在", "not_found") from exc
            elif exc.status in (401, 403):
                raise ProviderError("WebDAV 认证失败，请检查账号密码", "auth") from exc
            else:
                raise ProviderError(f"WebDAV 请求失败: {exc}", "http") from exc
        return self._parse(resp.body, relpath)

    # -- interface -------------------------------------------------------

    def test(self) -> dict[str, Any]:
        try:
            resp = request(
                self._url(""), method="PROPFIND",
                headers=self._headers({"Depth": "0", "Content-Type": "application/xml; charset=utf-8"}),
                timeout=30,
            )
        except HTTPError as exc:
            if exc.status in (401, 403):
                raise ProviderError("认证失败，请检查用户名和密码", "auth") from exc
            raise ProviderError(f"连接失败: HTTP {exc.status}", "http") from exc
        entries = self._parse(resp.body, "", include_self=True)
        name = entries[0]["name"] if entries else urllib.parse.urlsplit(self.base_url).hostname
        return {"nickname": name or "WebDAV",
                "detail": {"url": self.base_url, "root": self.root},
                "capacity": None}

    def prepare(self, source: str, passcode: str, task_id: str,
                progress=None) -> Prepared:
        rel = safe_relpath(source, "")
        if not rel:
            raise ProviderError("请选择或填写 WebDAV 路径", "bad_source")
        self._tick(progress, "正在连接 WebDAV…")
        url = self._url(rel)
        try:
            resp = request(
                url, method="PROPFIND",
                headers=self._headers({"Depth": "0", "Content-Type": "application/xml; charset=utf-8"}),
                timeout=45,
            )
        except HTTPError as exc:
            if exc.status == 404 and not url.endswith("/"):
                try:
                    resp = request(
                        url + "/", method="PROPFIND",
                        headers=self._headers({"Depth": "0", "Content-Type": "application/xml; charset=utf-8"}),
                        timeout=45,
                    )
                except HTTPError as retry_exc:
                    raise ProviderError(f"WebDAV 路径不存在或不可访问（HTTP {retry_exc.status}）",
                                        "not_found") from retry_exc
            elif exc.status == 404:
                raise ProviderError("WebDAV 文件或目录不存在", "not_found") from exc
            elif exc.status in (401, 403):
                raise ProviderError("WebDAV 认证失败", "auth") from exc
            else:
                raise ProviderError(f"WebDAV 请求失败: HTTP {exc.status}", "http") from exc
        entries = self._parse(resp.body, rel, include_self=True)
        if not entries:
            raise ProviderError("WebDAV 没有返回该路径的信息", "not_found")
        node = entries[0]
        title = node["name"] or rel.rsplit("/", 1)[-1]
        if not node["isdir"]:
            size = node["size"]
            if not size:
                # Probe with a ranged GET.
                try:
                    with open_stream(url, headers=self._headers({"Range": "bytes=0-0"})) as st:
                        cr = st.header("Content-Range")
                        if "/" in cr:
                            size = int(cr.rsplit("/", 1)[-1])
                except Exception:
                    size = 0
            return Prepared(title=title, files=[RemoteFile(
                relpath=safe_filename(title), size=size, remote_path=rel, file_id=url,
                extra={"url": url},
            )], meta={"kind": "file"})

        files: list[RemoteFile] = []
        visited = 0

        def walk(dir_rel: str, depth: int) -> None:
            nonlocal visited
            if depth > 8:
                return
            for entry in self._list(dir_rel):
                visited += 1
                if visited > MAX_FILES:
                    raise ProviderError(f"目录文件过多（超过 {MAX_FILES} 个），请缩小范围", "too_many")
                child_rel = entry["relpath"]
                if entry["isdir"]:
                    walk(child_rel, depth + 1)
                else:
                    rel_to_root = child_rel[len(rel):].strip("/") if child_rel.startswith(rel) else child_rel
                    files.append(RemoteFile(
                        relpath=safe_relpath(rel_to_root),
                        size=entry["size"],
                        remote_path=child_rel,
                        file_id=self._url(child_rel),
                        extra={"url": self._url(child_rel), "mime": entry.get("mime") or ""},
                    ))
                self._tick(progress, f"已发现 {len(files)} 个文件…")

        walk(rel, 0)
        if not files:
            raise ProviderError("目录中没有可下载的文件", "empty")
        return Prepared(title=title, files=files, meta={"kind": "dir", "root": rel})

    def open(self, remote: RemoteFile, offset: int = 0):
        url = remote.extra.get("url") or self._url(remote.remote_path)
        headers = self._headers()
        if offset > 0:
            headers["Range"] = f"bytes={offset}-"
        stream = open_stream(url, headers=headers, timeout=120)
        if offset > 0 and stream.status == 200:
            stream.close()
            raise ProviderError("WebDAV 服务器不支持断点续传", "no_range")
        return stream
