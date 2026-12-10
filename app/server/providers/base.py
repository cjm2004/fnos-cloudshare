"""Provider contract shared by WebDAV, Quark and Baidu."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


class ProviderError(RuntimeError):
    def __init__(self, message: str, code: str = "provider_error"):
        self.code = code
        super().__init__(message)


@dataclass
class RemoteFile:
    relpath: str
    size: int
    file_id: str = ""
    remote_path: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class Prepared:
    title: str
    files: list[RemoteFile]
    remote_tmp: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def total_bytes(self) -> int:
        return sum(max(0, int(f.size or 0)) for f in self.files)


Progress = Callable[[str, int, int], None]


class Provider:
    type = "base"
    label = "基础"

    def __init__(self, config: dict[str, Any]):
        self.config = config or {}

    def test(self) -> dict[str, Any]:
        raise NotImplementedError

    def prepare(self, source: str, passcode: str, task_id: str,
                progress: Progress | None = None) -> Prepared:
        raise NotImplementedError

    def localize(self, remote: RemoteFile, dest) -> bool:
        """Move an already-downloaded file into place, avoiding a second copy.

        Providers that download through an external program (for example the
        official Baidu Netdisk app) can return True after moving the file.
        The default implementation streams through ``open``.
        """
        return False

    def open(self, remote: RemoteFile, offset: int = 0):
        raise NotImplementedError

    def cleanup(self, prepared: Prepared) -> None:
        return None

    @staticmethod
    def _tick(progress: Progress | None, message: str, current: int = 0,
              total: int = 0) -> None:
        if progress:
            try:
                progress(message, current, total)
            except Exception:
                pass


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
