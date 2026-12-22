"""Streaming ZIP writer (store method, ZIP64 aware, no temp files)."""
from __future__ import annotations

import os
import stat
import struct
import time
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

from util import safe_relpath, within

MASK32 = 0xFFFFFFFF
UTF8_FLAG = 0x0800
DATA_DESCRIPTOR = 0x0008
STORE = 0
ZIP64_LIMIT = 0xFFFFFFFF

_LOCAL = struct.Struct("<IHHHHHIIIHH")
_DESC = struct.Struct("<IIII")
_DESC64 = struct.Struct("<IIQQ")
_CENTRAL = struct.Struct("<IHHHHHHIIIHHHHHII")
_END = struct.Struct("<IHHHHIIH")
_END64 = struct.Struct("<IQHHIIQQQQ")
_LOCATOR64 = struct.Struct("<IIQI")


@dataclass(frozen=True)
class _Entry:
    path: Path
    source: os.stat_result
    name: bytes
    offset: int
    size64: bool
    offset64: bool
    local_extra: bytes
    central_extra: bytes


def _dos_time(ts: float) -> tuple[int, int]:
    lt = time.localtime(ts)
    year = max(1980, lt.tm_year)
    dos_date = ((year - 1980) << 9) | (lt.tm_mon << 5) | lt.tm_mday
    dos_time = (lt.tm_hour << 11) | (lt.tm_min << 5) | (lt.tm_sec // 2)
    return dos_time, dos_date


class ZipStream:
    def __init__(self, files: Iterable[dict], root: Path):
        # Build the same layout used by generate() without reading file data.
        root = Path(root).resolve()
        self._entries: list[_Entry] = []
        offset = cd_size = 0
        for item in files:
            relpath = item.get("relpath")
            if not relpath:
                continue
            try:
                path = (root / relpath).resolve()
                if not within(root, path):
                    continue
                source = path.stat()
            except (OSError, RuntimeError, ValueError):
                continue
            if not stat.S_ISREG(source.st_mode):
                continue

            name = safe_relpath(relpath).encode("utf-8")
            size = source.st_size
            size64 = size >= ZIP64_LIMIT
            offset64 = offset >= ZIP64_LIMIT
            local_extra = struct.pack("<HHQQ", 0x0001, 16, size, size) if size64 else b""
            central_fields = struct.pack("<QQ", size, size) if size64 else b""
            if offset64:
                central_fields += struct.pack("<Q", offset)
            central_extra = (struct.pack("<HH", 0x0001, len(central_fields)) + central_fields
                             if central_fields else b"")
            self._entries.append(_Entry(path, source, name, offset, size64, offset64,
                                        local_extra, central_extra))
            offset += _LOCAL.size + len(name) + len(local_extra) + size
            offset += (_DESC64 if size64 else _DESC).size
            cd_size += _CENTRAL.size + len(name) + len(central_extra)

        self.file_count = len(self._entries)
        self._cd_start, self._cd_size = offset, cd_size
        self._zip64 = (self.file_count >= 0xFFFF or cd_size >= ZIP64_LIMIT
                       or offset >= ZIP64_LIMIT)
        self.total_bytes = offset + cd_size + _END.size
        if self._zip64:
            self.total_bytes += _END64.size + _LOCATOR64.size

    def generate(self) -> Iterator[bytes]:
        checksums: list[int] = []
        dos_time, dos_date = _dos_time(time.time())
        flags = UTF8_FLAG | DATA_DESCRIPTOR
        for entry in self._entries:
            size = entry.source.st_size
            version = 45 if entry.size64 else 20
            crc = 0
            fd = os.open(entry.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as fh:
                current = os.fstat(fh.fileno())
                if (not os.path.samestat(current, entry.source) or current.st_size < size):
                    raise OSError("ZIP source changed before streaming")
                yield _LOCAL.pack(
                    0x04034B50, version, flags, STORE, dos_time, dos_date,
                    0, MASK32 if entry.size64 else 0, MASK32 if entry.size64 else 0,
                    len(entry.name), len(entry.local_extra),
                ) + entry.name + entry.local_extra

                remaining = size
                while remaining:
                    chunk = fh.read(min(remaining, 512 * 1024))
                    if not chunk:
                        raise OSError("ZIP source was truncated while streaming")
                    crc = zlib.crc32(chunk, crc)
                    remaining -= len(chunk)
                    yield chunk
            checksums.append(crc & MASK32)
            descriptor = _DESC64 if entry.size64 else _DESC
            yield descriptor.pack(0x08074B50, checksums[-1], size, size)

        for entry, crc in zip(self._entries, checksums):
            size = MASK32 if entry.size64 else entry.source.st_size
            yield _CENTRAL.pack(
                0x02014B50, 45, 45 if (entry.size64 or entry.offset64) else 20, flags, STORE,
                dos_time, dos_date, crc, size, size,
                len(entry.name), len(entry.central_extra), 0, 0, 0, 0,
                MASK32 if entry.offset64 else entry.offset,
            ) + entry.name + entry.central_extra

        if self._zip64:
            yield _END64.pack(
                0x06064B50, 44, 45, 45, 0, 0,
                self.file_count, self.file_count, self._cd_size, self._cd_start,
            )
            yield _LOCATOR64.pack(0x07064B50, 0, self._cd_start + self._cd_size, 1)
            yield _END.pack(0x06054B50, 0, 0, 0xFFFF, 0xFFFF, MASK32, MASK32, 0)
        else:
            yield _END.pack(0x06054B50, 0, 0, self.file_count, self.file_count,
                            self._cd_size, self._cd_start, 0)
