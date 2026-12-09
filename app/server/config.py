"""Runtime configuration and shared paths for CloudShare."""
from __future__ import annotations

import os
import secrets
import threading
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Config:
    data_dir: Path
    etc_dir: Path
    web_dir: Path
    port: int = 19021
    host: str = "::"
    db_path: Path = field(init=False)
    storage_root: Path = field(init=False)
    log_dir: Path = field(init=False)
    secret_path: Path = field(init=False)
    setup_token_path: Path = field(init=False)
    bootstrap_path: Path = field(init=False)

    def __post_init__(self) -> None:
        self.data_dir = Path(self.data_dir).resolve()
        self.etc_dir = Path(self.etc_dir).resolve()
        self.web_dir = Path(self.web_dir).resolve()
        self.db_path = self.data_dir / "cloudshare.db"
        self.storage_root = self.data_dir / "storage"
        self.log_dir = self.data_dir / "logs"
        self.secret_path = self.data_dir / "secret.key"
        self.setup_token_path = self.etc_dir / "setup_token"
        self.bootstrap_path = self.etc_dir / "bootstrap.json"

    def ensure_dirs(self) -> None:
        for p in (self.data_dir, self.etc_dir, self.log_dir, self.storage_root):
            p.mkdir(parents=True, exist_ok=True, mode=0o755)
        try:
            os.chmod(self.data_dir, 0o750)
        except OSError:
            pass

    def secret(self) -> bytes:
        """Load (or create once) the application master secret."""
        try:
            raw = self.secret_path.read_bytes()
            if len(raw) >= 32:
                return raw[:64]
        except OSError:
            pass
        raw = secrets.token_bytes(48)
        fd = os.open(str(self.secret_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
        return raw

    def setup_token(self) -> str:
        """Return the one-time first-run token, creating it if needed."""
        try:
            token = self.setup_token_path.read_text(encoding="utf-8").strip()
            if token:
                return token
        except OSError:
            pass
        token = secrets.token_urlsafe(18)
        self.etc_dir.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(self.setup_token_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(token + "\n")
        return token


CONFIG: Config | None = None
_CONFIG_LOCK = threading.Lock()


def setup(data_dir: str, etc_dir: str, web_dir: str, port: int, host: str = "::") -> Config:
    global CONFIG
    with _CONFIG_LOCK:
        CONFIG = Config(Path(data_dir), Path(etc_dir), Path(web_dir), port=port, host=host)
        CONFIG.ensure_dirs()
        return CONFIG


def cfg() -> Config:
    if CONFIG is None:
        raise RuntimeError("configuration not initialised")
    return CONFIG
