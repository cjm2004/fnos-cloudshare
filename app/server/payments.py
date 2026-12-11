"""Payment channel adapters (WeChat Pay v2 / Alipay / manual).

Only the Python standard library is available on this device, so RSA signing
and verification are delegated to the ``openssl`` CLI and WeChat Pay uses the
v2 MD5 sign scheme.  Nothing here talks to the network: adapters build request
URLs/forms and verify callbacks; ``httpclient`` performs the actual requests.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import subprocess
import tempfile
import time
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any

CHANNELS = ("wxpay", "alipay", "manual", "balance")


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _openssl(*args: str, data: bytes | None = None, timeout: int = 20) -> bytes:
    proc = subprocess.run(["openssl", *args], input=data, capture_output=True,
                          timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode("utf-8", "replace").strip()[:400]
                           or "openssl failed")
    return proc.stdout


def _pem(block: str, kind: str) -> bytes:
    """Normalise a key/PEM blob (accepts bare base64 or full PEM)."""
    text = (block or "").strip()
    if not text:
        raise RuntimeError(f"缺少{kind}")
    if text.startswith("-----BEGIN"):
        return text.encode("ascii")
    body = re.sub(r"\s+", "", text)
    with open(os.devnull, "w"):
        pass
    lines = [body[i:i + 64] for i in range(0, len(body), 64)]
    return ("-----BEGIN " + kind + "-----\n" + "\n".join(lines)
            + "\n-----END " + kind + "-----\n").encode("ascii")


def _rsa_sign(private_key: str, payload: str, digest: str = "sha256") -> str:
    """Sign with an RSA private key using openssl; return base64 signature."""
    key = _pem(private_key, "PRIVATE KEY" if "PRIVATE KEY" not in private_key else "PRIVATE KEY")
    if b"BEGIN RSA PRIVATE KEY" in key:
        kind = "RSA PRIVATE KEY"
    else:
        kind = "PRIVATE KEY"
    with tempfile.NamedTemporaryFile("wb", suffix=".pem", delete=False) as handle:
        handle.write(key)
        path = handle.name
    try:
        signature = _openssl("dgst", f"-{digest}", "-sign", path,
                             data=payload.encode("utf-8"))
        return base64.b64encode(signature).decode("ascii")
    finally:
        os.unlink(path)


def _rsa_verify(public_key: str, payload: str, signature_b64: str,
                digest: str = "sha256") -> bool:
    try:
        key = _pem(public_key, "PUBLIC KEY")
        if b"BEGIN RSA PUBLIC KEY" in key:
            key = key.replace(b"RSA PUBLIC KEY", b"PUBLIC KEY")
        with tempfile.NamedTemporaryFile("wb", suffix=".pem", delete=False) as kp:
            kp.write(key)
            key_path = kp.name
        with tempfile.NamedTemporaryFile("wb", suffix=".sig", delete=False) as sp:
            sp.write(base64.b64decode(signature_b64))
            sig_path = sp.name
        try:
            proc = subprocess.run(
                ["openssl", "dgst", f"-{digest}", "-verify", key_path,
                 "-signature", sig_path],
                input=payload.encode("utf-8"), capture_output=True, timeout=20)
            return proc.returncode == 0
        finally:
            os.unlink(key_path)
            os.unlink(sig_path)
    except Exception:
        return False


def money(cents: int) -> str:
    return f"{int(cents or 0) / 100:.2f}"


def new_order_no() -> str:
    return time.strftime("%Y%m%d%H%M%S") + secrets.token_hex(4).upper()


# --------------------------------------------------------------------------
# Alipay (openapi / page + wap)
# --------------------------------------------------------------------------
ALIPAY_METHOD = {"page": "alipay.trade.page.pay", "wap": "alipay.trade.wap.pay"}


class AlipayError(RuntimeError):
    pass


def alipay_pay_url(cfg: dict[str, Any], *, order_no: str, subject: str,
                   amount_cents: int, notify_url: str, return_url: str,
                   mode: str = "page") -> str:
    app_id = str(cfg.get("app_id") or "").strip()
    private_key = str(cfg.get("private_key") or "").strip()
    gateway = str(cfg.get("gateway") or "https://openapi.alipay.com/gateway.do").strip()
    if not app_id or not private_key:
        raise AlipayError("支付宝 AppID 或应用私钥未配置")
    method = ALIPAY_METHOD.get(mode, ALIPAY_METHOD["page"])
    biz = {
        "out_trade_no": order_no,
        "total_amount": money(amount_cents),
        "subject": subject[:120],
        "product_code": "FAST_INSTANT_TRADE_PAY" if method.endswith("page.pay") else "QUICK_WAP_WAY",
        "timeout_express": "30m",
    }
    params = {
        "app_id": app_id,
        "method": method,
        "format": "JSON",
        "charset": "utf-8",
        "sign_type": "RSA2",
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "version": "1.0",
        "notify_url": notify_url,
        "return_url": return_url,
        "biz_content": __import__("json").dumps(biz, separators=(",", ":"), ensure_ascii=False),
    }
    params = {k: v for k, v in params.items() if v not in ("", None)}
    content = "&".join(f"{k}={params[k]}" for k in sorted(params))
    params["sign"] = _rsa_sign(private_key, content)
    return gateway + "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)


def alipay_verify_notify(cfg: dict[str, Any], form: dict[str, str]) -> bool:
    """Verify an asynchronous notify form from Alipay (RSA2)."""
    public_key = str(cfg.get("public_key") or "").strip()
    signature = str(form.get("sign") or "")
    if not public_key or not signature:
        return False
    items = [(k, v) for k, v in form.items() if k not in ("sign", "sign_type") and v != ""]
    content = "&".join(f"{k}={v}" for k, v in sorted(items))
    if not _rsa_verify(public_key, content, signature):
        return False
    return str(form.get("trade_status") or "") in ("TRADE_SUCCESS", "TRADE_FINISHED")


# --------------------------------------------------------------------------
# WeChat Pay v2 (native / MD5)
# --------------------------------------------------------------------------
class WxpayError(RuntimeError):
    pass


def _wx_sign(params: dict[str, Any], api_key: str) -> str:
    items = [(k, str(v)) for k, v in params.items()
             if k != "sign" and v not in ("", None)]
    content = "&".join(f"{k}={v}" for k, v in sorted(items)) + "&key=" + api_key
    return hashlib.md5(content.encode("utf-8")).hexdigest().upper()


def _to_xml(params: dict[str, Any]) -> str:
    body = "".join(f"<{k}>{v}</{k}>" for k, v in params.items())
    return f"<xml>{body}</xml>"


def _from_xml(text: str) -> dict[str, str]:
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return {}
    return {child.tag: (child.text or "") for child in root}


def wxpay_native(cfg: dict[str, Any], *, order_no: str, description: str,
                 amount_cents: int, notify_url: str, client_ip: str) -> str:
    """Create a native (QR) order and return its code_url."""
    import json
    import urllib.request

    app_id = str(cfg.get("app_id") or "").strip()
    mch_id = str(cfg.get("mch_id") or "").strip()
    api_key = str(cfg.get("api_key") or "").strip()
    if not (app_id and mch_id and api_key):
        raise WxpayError("微信支付 AppID / 商户号 / APIv2 密钥未配置")
    params = {
        "appid": app_id,
        "mch_id": mch_id,
        "nonce_str": secrets.token_hex(16),
        "body": description[:64],
        "out_trade_no": order_no,
        "total_fee": str(int(amount_cents)),
        "spbill_create_ip": client_ip or "127.0.0.1",
        "notify_url": notify_url,
        "trade_type": "NATIVE",
        "product_id": order_no,
    }
    params["sign"] = _wx_sign(params, api_key)
    req = urllib.request.Request(
        "https://api.mch.weixin.qq.com/pay/unifiedorder",
        data=_to_xml(params).encode("utf-8"),
        headers={"Content-Type": "text/xml", "User-Agent": "CloudShare/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = _from_xml(resp.read().decode("utf-8", "replace"))
    except Exception as exc:  # pragma: no cover - network
        raise WxpayError(f"微信支付下单失败：{exc}") from exc
    if str(data.get("return_code")) != "SUCCESS":
        raise WxpayError(data.get("return_msg") or "微信支付下单失败")
    if str(data.get("result_code")) != "SUCCESS":
        raise WxpayError(data.get("err_code_des") or data.get("err_code") or "微信支付下单失败")
    if data.get("sign") and _wx_sign(data, api_key) != data["sign"]:
        raise WxpayError("微信支付返回签名校验失败")
    code_url = str(data.get("code_url") or "")
    if not code_url:
        raise WxpayError("微信支付未返回二维码地址")
    return code_url


def wxpay_verify_notify(cfg: dict[str, Any], body: str) -> tuple[bool, dict[str, str]]:
    api_key = str(cfg.get("api_key") or "").strip()
    data = _from_xml(body)
    if not data or not api_key:
        return False, data
    signature = str(data.get("sign") or "")
    if not signature or _wx_sign(data, api_key) != signature:
        return False, data
    return str(data.get("return_code")) == "SUCCESS" and str(data.get("result_code")) == "SUCCESS", data


# --------------------------------------------------------------------------
# manual
# --------------------------------------------------------------------------
def manual_instructions(note: str) -> str:
    return str(note or "").strip() or "请联系管理员确认付款后开通套餐。"
