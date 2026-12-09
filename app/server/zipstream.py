"""Streaming ZIP writer (store method, ZIP64 aware, no temp files)."""
from __future__ import annotations

import struct
import time
import zlib
from pathlib import Path
from typing import Iterable, Iterator

from util import safe_relpath, within

MASK32 = 0xFFFFFFFF
UTF8_FLAG = 0x0800
DATA_DESCRIPTOR = 0x0008
STORE = 0
ZIP64_LIMIT = 0xFFFFFFFF


def _dos_time(ts: float) -> tuple[int, int]:
    lt = time.localtime(ts)
    year = max(1980, lt.tm_year)
    dos_date = ((year - 1980) << 9) | (lt.tm_mon << 5) | lt.tm_mday
    dos_time = (lt.tm_hour << 11) | (lt.tm_min << 5) | (lt.tm_sec // 2)
    return dos_time, dos_date


class ZipStream:
    def __init__(self, files: Iterable[dict], root: Path):
        self.files = list(files)
        self.root = Path(root)

    def generate(self) -> Iterator[bytes]:
        offset = 0
        central: list[bytes] = []
        dos_time, dos_date = _dos_time(time.time())
        for item in self.files:
            rel = safe_relpath(item.get("relpath") or item.get("name") or "file")
            path = (self.root / item["relpath"]).resolve()
            if not within(self.root, path):
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            local_start = offset
            size64 = size >= ZIP64_LIMIT
            name = rel.encode("utf-8")
            extra = struct.pack("<HHQQ", 0x0001, 16, size, size) if size64 else b""
            flags = UTF8_FLAG | DATA_DESCRIPTOR
            version = 45 if size64 else 20
            local = struct.pack(
                "<IHHHHHIIIHH", 0x04034B50, version, flags, STORE, dos_time, dos_date,
                0, MASK32 if size64 else 0, MASK32 if size64 else 0,
                len(name), len(extra),
            ) + name + extra
            yield local
            offset += len(local)

            crc = 0
            sent = 0
            with open(path, "rb") as fh:
                while True:
                    chunk = fh.read(512 * 1024)
                    if not chunk:
                        break
                    crc = zlib.crc32(chunk, crc)
                    sent += len(chunk)
                    yield chunk
            offset += sent

            if size64:
                desc = struct.pack("<IIQQ", 0x08074B50, crc & MASK32, sent, sent)
            else:
                desc = struct.pack("<IIII", 0x08074B50, crc & MASK32, sent, sent)
            yield desc
            offset += len(desc)

            offset64 = local_start >= ZIP64_LIMIT
            needed_version = 45 if (size64 or offset64) else 20
            extra_fields = b""
            if size64:
                extra_fields += struct.pack("<QQ", sent, sent)
            if offset64:
                extra_fields += struct.pack("<Q", local_start)
            cextra = (struct.pack("<HH", 0x0001, len(extra_fields)) + extra_fields) if extra_fields else b""
            central.append(struct.pack(
                "<IHHHHHHIIIHHHHHII",
                0x02014B50, 45, needed_version, flags, STORE,
                dos_time, dos_date, crc & MASK32,
                MASK32 if size64 else sent, MASK32 if size64 else sent,
                len(name), len(cextra), 0, 0, 0, 0,
                MASK32 if offset64 else local_start,
            ) + name + cextra)

        cd_start = offset
        for record in central:
            yield record
            offset += len(record)
        cd_size = offset - cd_start

        if (len(central) >= 0xFFFF or cd_size >= ZIP64_LIMIT
                or cd_start >= ZIP64_LIMIT):
            eocd64_offset = offset
            eocd64 = struct.pack(
                "<IQHHIIQQQQ", 0x06064B50, 44, 45, 45, 0, 0,
                len(central), len(central), cd_size, cd_start,
            )
            yield eocd64
            offset += len(eocd64)
            yield struct.pack("<IIQI", 0x07064B50, 0, eocd64_offset, 1)
            yield struct.pack("<IHHHHIIH", 0x06054B50, 0, 0,
                              0xFFFF, 0xFFFF, MASK32, MASK32, 0)
        else:
            yield struct.pack("<IHHHHIIH", 0x06054B50, 0, 0,
                              len(central), len(central), cd_size, cd_start, 0)
