"""Password hashing, session tokens, credential sealing and rate limits."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import threading
import time

from config import cfg

_SCRYPT_N = 2 ** 14
_SCRYPT_R = 8
_SCRYPT_P = 1


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R,
        p=_SCRYPT_P, dklen=32, maxmem=64 * 1024 * 1024,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${_b64e(salt)}${_b64e(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, digest = stored.split("$")
        if algo != "scrypt":
            return False
        calc = hashlib.scrypt(
            password.encode("utf-8"), salt=_b64d(salt), n=int(n), r=int(r),
            p=int(p), dklen=32, maxmem=64 * 1024 * 1024,
        )
        return hmac.compare_digest(calc, _b64d(digest))
    except (ValueError, TypeError, MemoryError):
        return False


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class Sealer:
    """Small authenticated encryption helper for provider credentials.

    SHA-256 counter-mode keystream + HMAC-SHA256 tag, with independent
    sub-keys derived from the install secret.  This avoids third-party
    dependencies while keeping cookie jars unreadable at rest.
    """

    def __init__(self, secret: bytes):
        self._enc = hmac.new(secret, b"cloudshare-enc", hashlib.sha256).digest()
        self._mac = hmac.new(secret, b"cloudshare-mac", hashlib.sha256).digest()

    def _keystream(self, nonce: bytes, length: int) -> bytes:
        out = bytearray()
        counter = 0
        while len(out) < length:
            out.extend(hashlib.sha256(self._enc + nonce + counter.to_bytes(8, "big")).digest())
            counter += 1
        return bytes(out[:length])

    def seal(self, plaintext: bytes) -> str:
        nonce = os.urandom(16)
        stream = self._keystream(nonce, len(plaintext))
        cipher = bytes(a ^ b for a, b in zip(plaintext, stream))
        tag = hmac.new(self._mac, b"v1" + nonce + cipher, hashlib.sha256).digest()[:16]
        return "v1." + _b64e(nonce + cipher + tag)

    def open(self, token: str) -> bytes:
        if not token.startswith("v1."):
            raise ValueError("unsupported sealed value")
        raw = _b64d(token[3:])
        nonce, cipher, tag = raw[:16], raw[16:-16], raw[-16:]
        expected = hmac.new(self._mac, b"v1" + nonce + cipher, hashlib.sha256).digest()[:16]
        if not hmac.compare_digest(tag, expected):
            raise ValueError("sealed value authentication failed")
        stream = self._keystream(nonce, len(cipher))
        return bytes(a ^ b for a, b in zip(cipher, stream))


def sealer() -> Sealer:
    return Sealer(cfg().secret())


class LoginLimiter:
    def __init__(self, limit: int = 8, window: int = 600, lock_for: int = 300):
        self.limit = limit
        self.window = window
        self.lock_for = lock_for
        self._rows: dict[str, list[float]] = {}
        self._locked: dict[str, float] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> float:
        """Return seconds until retry is allowed (0 = allowed)."""
        now = time.monotonic()
        with self._lock:
            until = self._locked.get(key, 0)
            if until > now:
                return until - now
            attempts = [t for t in self._rows.get(key, []) if now - t < self.window]
            if len(attempts) >= self.limit:
                self._locked[key] = now + self.lock_for
                self._rows[key] = []
                return self.lock_for
            self._rows[key] = attempts
            return 0

    def fail(self, key: str) -> None:
        with self._lock:
            self._rows.setdefault(key, []).append(time.monotonic())

    def reset(self, key: str) -> None:
        with self._lock:
            self._rows.pop(key, None)
            self._locked.pop(key, None)


limiter = LoginLimiter()
