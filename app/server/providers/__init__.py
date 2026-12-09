"""Provider factory and metadata."""
from __future__ import annotations

from typing import Any

from providers.base import Prepared, Provider, ProviderError, RemoteFile
from providers.baidu import BaiduProvider
from providers.baidu_fnos import BaiduFnosProvider
from providers.pan123 import Pan123Provider
from providers.quark import QuarkProvider
from providers.webdav import WebDAVProvider

PROVIDERS = {
    "quark": QuarkProvider,
    "baidu": BaiduProvider,
    "webdav": WebDAVProvider,
    "pan123": Pan123Provider,
    "baidu_fnos": BaiduFnosProvider,
}

PROVIDER_META = {
    "quark": {
        "label": "夸克网盘",
        "color": "#6366f1",
        "auth": "cookie",
        "hint": "支持扫码登录，或粘贴浏览器 Cookie（需包含 __puus）",
        "link": "https://pan.quark.cn",
    },
    "baidu": {
        "label": "百度网盘",
        "color": "#3b82f6",
        "auth": "cookie",
        "hint": "支持扫码登录，或粘贴 BDUSS / Cookie",
        "link": "https://pan.baidu.com",
    },
    "webdav": {
        "label": "WebDAV",
        "color": "#10b981",
        "auth": "basic",
        "hint": "填写 WebDAV 地址与用户名密码，可作为共享来源",
        "link": "",
    },
    "pan123": {
        "label": "123 云盘",
        "color": "#06b6d4",
        "auth": "login",
        "hint": "填写 123 云盘账号密码；用户提交 123 分享链接后直连下载",
        "link": "https://www.123pan.com",
    },
    "baidu_fnos": {
        "label": "百度网盘（飞牛联动）",
        "color": "#2563eb",
        "auth": "fnos",
        "hint": "复用飞牛官方百度网盘应用的登录态，无需再填 Cookie / 扫码",
        "link": "https://pan.baidu.com",
    },
}


def build(provider_type: str, config: dict[str, Any]) -> Provider:
    cls = PROVIDERS.get(provider_type)
    if not cls:
        raise ProviderError(f"不支持的服务类型: {provider_type}", "unsupported")
    return cls(config)


__all__ = ["PROVIDERS", "PROVIDER_META", "Prepared", "Provider", "ProviderError",
           "RemoteFile", "build"]
