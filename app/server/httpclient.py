"""Tiny HTTP client used by the storage providers.

Only the standard library is available on a stock fnOS, so this module wraps
urllib for JSON calls and http.client for resumable, streamed downloads.
"""
from __future__ import annotations

import gzip
import http.client
import json
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from dataclasses import dataclass
from typing import Any, Iterator

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
MAX_API_BYTES = 16 * 1024 * 1024


class HTTPError(RuntimeError):
    def __init__(self, status: int, url: str, body: bytes = b"", message: str = ""):
        self.status = status
        self.url = url
        self.body = body
        text = message or body[:500].decode("utf-8", "replace")
        super().__init__(f"HTTP {status} {url}: {text}")


@dataclass
class Response:
    status: int
    url: str
    headers: Any
    body: bytes

    def text(self) -> str:
        return self.body.decode("utf-8", "replace")

    def json(self) -> Any:
        return json.loads(self.body.decode("utf-8", "replace"))


def _build_opener(allow_redirects: bool) -> urllib.request.OpenerDirector:
    handlers: list[Any] = []
    if not allow_redirects:
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None

        handlers.append(NoRedirect())
    return urllib.request.build_opener(*handlers)


def request(
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    json_data: Any = None,
    form_data: dict[str, Any] | None = None,
    timeout: int = 40,
    allow_redirects: bool = True,
) -> Response:
    if params:
        sep = "&" if "?" in url else "?"
        url = url + sep + urllib.parse.urlencode(
            {k: v for k, v in params.items() if v is not None}
        )
    body: bytes | None = None
    hdrs = {
        "User-Agent": DEFAULT_UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Accept-Encoding": "identity",
    }
    if headers:
        hdrs.update({k: v for k, v in headers.items() if v})
    if json_data is not None:
        body = json.dumps(json_data, ensure_ascii=False).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json;charset=UTF-8")
    elif form_data is not None:
        body = urllib.parse.urlencode(form_data).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/x-www-form-urlencoded")
    req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    opener = _build_opener(allow_redirects)
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read(MAX_API_BYTES + 1)
            if len(raw) > MAX_API_BYTES:
                raise HTTPError(resp.status, url, b"", "response too large")
            return Response(resp.status, resp.geturl(), resp.headers, raw)
    except urllib.error.HTTPError as exc:
        raw = exc.read(64 * 1024)
        raise HTTPError(exc.code, url, raw) from exc
    except urllib.error.URLError as exc:
        raise OSError(f"网络请求失败: {exc.reason}") from exc


class Stream:
    """HTTP response that can be consumed incrementally (Range friendly)."""

    def __init__(self, conn: http.client.HTTPConnection, resp: http.client.HTTPResponse,
                 url: str):
        self._conn = conn
        self._resp = resp
        self.url = url
        self.status = resp.status
        self.headers = resp.headers

    def header(self, name: str) -> str:
        return self.headers.get(name, "")

    @property
    def content_length(self) -> int:
        try:
            return int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return 0

    def read(self, size: int = 256 * 1024) -> bytes:
        return self._resp.read(size)

    def iter_bytes(self, chunk: int = 256 * 1024) -> Iterator[bytes]:
        while True:
            data = self._resp.read(chunk)
            if not data:
                break
            yield data

    def close(self) -> None:
        try:
            self._resp.close()
        finally:
            try:
                self._conn.close()
            except Exception:
                pass

    def __enter__(self) -> "Stream":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def open_stream(
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    timeout: int = 90,
    max_redirects: int = 6,
) -> Stream:
    """Open a streamed connection, following redirects and keeping Range."""
    current = url
    hdrs = {"User-Agent": DEFAULT_UA, "Accept": "*/*", "Accept-Encoding": "identity",
            "Connection": "close"}
    if headers:
        hdrs.update({k: v for k, v in headers.items() if v})
    for _ in range(max_redirects + 1):
        parsed = urllib.parse.urlsplit(current)
        if parsed.scheme not in ("http", "https"):
            raise OSError(f"unsupported URL scheme: {parsed.scheme}")
        if parsed.scheme == "https":
            conn: http.client.HTTPConnection = http.client.HTTPSConnection(
                parsed.hostname, parsed.port or 443, timeout=timeout,
                context=ssl.create_default_context(),
            )
        else:
            conn = http.client.HTTPConnection(parsed.hostname, parsed.port or 80, timeout=timeout)
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        try:
            conn.request(method, path, headers=hdrs)
            resp = conn.getresponse()
        except Exception:
            conn.close()
            raise
        if resp.status in (301, 302, 303, 307, 308):
            location = resp.getheader("Location")
            resp.read(4096)
            resp.close()
            conn.close()
            if not location:
                raise HTTPError(resp.status, current, b"", "redirect without location")
            current = urllib.parse.urljoin(current, location)
            if resp.status == 303:
                method = "GET"
            continue
        if resp.status >= 400:
            body = resp.read(8192)
            resp.close()
            conn.close()
            raise HTTPError(resp.status, current, body)
        return Stream(conn, resp, current)
    raise HTTPError(310, url, b"", "too many redirects")


def decode_body(resp: Stream) -> bytes:
    raw = resp.read()
    enc = (resp.header("Content-Encoding") or "").lower()
    if enc == "gzip":
        return gzip.decompress(raw)
    if enc == "deflate":
        return zlib.decompress(raw)
    return raw


def retry(times: int = 3, delay: float = 1.0):
    def deco(fn):
        def wrapper(*args, **kwargs):
            last = None
            for attempt in range(times):
                try:
                    return fn(*args, **kwargs)
                except (OSError, HTTPError) as exc:
                    last = exc
                    if attempt + 1 < times:
                        time.sleep(delay * (attempt + 1))
            raise last  # type: ignore[misc]
        return wrapper
    return deco
