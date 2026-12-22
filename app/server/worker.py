"""Background task engine: fetch from the cloud to the NAS, then serve locally."""
from __future__ import annotations

import json
import logging
import os
import queue
import random
import shutil
import threading
import time
from pathlib import Path

import charges
import db
import grants
import plans
import services
from config import cfg
from providers import ProviderError, RemoteFile, build
from providers.base import Prepared
from security import sealer
from util import human_size, safe_filename, safe_relpath, within

log = logging.getLogger("cloudshare.worker")

_QUEUE: "queue.Queue[str]" = queue.Queue()
_RUNNING: set[str] = set()
_LOCK = threading.Lock()
_STOP = threading.Event()
_THREADS: list[threading.Thread] = []
_STARTED = False
_PROGRESS_LOCK = threading.Lock()
_PROGRESS: dict[str, tuple[float, int]] = {}


def storage_base() -> Path:
    configured = str(db.get_setting("storage_root", "") or "").strip()
    base = Path(configured) if configured else cfg().storage_root
    base.mkdir(parents=True, exist_ok=True)
    return base


def task_directory(task: dict) -> Path:
    stored = str(task.get("storage_path") or "").strip()
    if stored:
        path = Path(stored).resolve()
        if path.name != task["id"]:
            raise ProviderError("任务目录非法", "path")
        return path
    root = storage_base().resolve()
    path = (root / "tasks" / task["id"]).resolve()
    if not within(root, path):
        raise ProviderError("任务目录越界", "path")
    return path


def submit(task_id: str) -> None:
    _QUEUE.put(task_id)


def start() -> None:
    global _STARTED
    with _LOCK:
        if _STARTED:
            return
        _STARTED = True
    _recover()
    n = int(db.get_setting("worker_concurrency", 2) or 2)
    n = max(1, min(4, n))
    for i in range(n):
        t = threading.Thread(target=_loop, name=f"task-worker-{i}", daemon=True)
        t.start()
        _THREADS.append(t)
    threading.Thread(target=_cleanup_loop, name="cleanup", daemon=True).start()
    log.info("task engine started with %d workers", n)


def stop() -> None:
    _STOP.set()
    _QUEUE.put("")


def _recover() -> None:
    try:
        for task in db.iter_active_tasks():
            if task["status"] != "pending":
                db.update_task(task["id"], status="pending", message="服务重启，等待重试")
            submit(task["id"])
    except Exception:
        log.exception("recover tasks failed")


def _loop() -> None:
    while not _STOP.is_set():
        try:
            task_id = _QUEUE.get(timeout=2)
        except queue.Empty:
            continue
        if not task_id:
            continue
        with _LOCK:
            if task_id in _RUNNING:
                continue
            _RUNNING.add(task_id)
        try:
            _execute(task_id)
        except Exception:
            log.exception("task %s crashed", task_id)
            try:
                db.update_task(task_id, status="failed", error="内部错误，请重试",
                               error_code="internal", message="任务失败")
            except Exception:
                pass
        finally:
            with _LOCK:
                _RUNNING.discard(task_id)
            try:
                _QUEUE.task_done()
            except ValueError:
                pass


def _execute(task_id: str) -> None:
    task = db.task_by_id(task_id)
    if not task or task["status"] in ("canceled", "deleted", "expired"):
        return
    user = None
    with db.db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id=?", (task["user_id"],)).fetchone()
        user = dict(row) if row else None
    if not user or not user["enabled"]:
        _fail(task, "用户已被禁用", "user_disabled")
        return
    account = db.account_by_id(task["account_id"]) if task["account_id"] else None
    if not account or not account["enabled"]:
        _fail(task, "网盘账号不可用，请联系管理员", "account")
        return
    if account["status"] == "error":
        _fail(task, "网盘账号状态异常，请联系管理员", "account")
        return

    try:
        config = json.loads(sealer().open(account["config"]).decode("utf-8"))
    except Exception:
        _fail(task, "网盘账号配置损坏", "account")
        return

    provider = None
    prepared: Prepared | None = None
    done_bytes = 0
    started_at = time.time()
    last_update = [0.0, 0.0]

    db.update_task(task_id, status="resolving", message="正在解析分享链接…",
                   started_at=int(started_at), error="", error_code="", speed_bps=0,
                   total_bytes=0, downloaded_bytes=0, file_count=0)

    def progress(message: str, current: int = 0, total: int = 0) -> None:
        now = time.time()
        if now - last_update[0] < 0.8 and current == 0:
            return
        last_update[0] = now
        db.update_task(task_id, message=message[:300], status="transferring")

    try:
        try:
            provider = build(account["type"], config)
        except ProviderError as exc:
            _mark_account_error(account, exc.code, str(exc))
            _fail(task, str(exc), exc.code)
            return
        try:
            prepared = provider.prepare(task["source"], task["passcode"], task_id, progress)
        except ProviderError as exc:
            _mark_account_error(account, exc.code, str(exc))
            _fail(task, str(exc), exc.code)
            return
        except Exception as exc:
            log.exception("prepare failed")
            _fail(task, f"解析失败: {exc}", "prepare")
            return

        total = prepared.total_bytes
        if not prepared.files:
            _fail(task, "分享中没有可下载的文件", "empty")
            _cleanup_remote(provider, prepared)
            return
        # Some providers use zero for unknown lengths as well as empty files.
        # Do not allow a task admitted at zero size to transfer unreserved bytes.
        empty_only = total == 0
        if _cancelled(task_id):
            _cancel(task)
            _cleanup_remote(provider, prepared)
            return

        # Quota / storage pre-flight -------------------------------------
        settings = db.all_settings()
        quota_provider = "baidu" if task.get("provider") == "baidu_fnos" else (task.get("provider") or None)
        limits = services.effective_limits(user, provider=quota_provider)
        quota = int(limits["quota_bytes"] or 0)
        remaining = int(limits["remaining_bytes"] or 0)
        reserved = db.reserved_bytes(user["id"])
        if total > 0 and quota > 0 and remaining - reserved < total:
            remain = max(0, remaining - reserved)
            _fail(task, f"超出转存容量：本任务 {human_size(total)}，剩余 {human_size(remain)}",
                  "quota")
            _cleanup_remote(provider, prepared)
            return
        max_task = int(settings.get("max_task_bytes") or 0)
        if max_task and total > max_task:
            _fail(task, f"单任务超过管理员限制（{human_size(max_task)}）", "too_large")
            _cleanup_remote(provider, prepared)
            return
        max_storage = int(settings.get("max_storage_bytes") or 0)
        if max_storage and db.storage_used() + total > max_storage:
            _fail(task, "NAS 缓存总量已达管理员上限，请联系管理员清理", "storage_limit")
            _cleanup_remote(provider, prepared)
            return

        directory = task_directory(task)
        directory.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(directory).free
        if free < total + 256 * 1024 * 1024:
            _fail(task, f"NAS 存储空间不足（需要 {human_size(total)}，可用 {human_size(free)}）",
                  "disk_full")
            _cleanup_remote(provider, prepared)
            return

        db.update_task(task_id, status="downloading", message="正在下载到 NAS…",
                       total_bytes=total, file_count=len(prepared.files),
                       title=(prepared.title or task["title"])[:200],
                       storage_path=str(directory))

        # Build file rows, de-duplicating paths --------------------------
        files = _attach_files(task_id, prepared)
        db.update_task(task_id, file_count=len(files))

        log.info("task %s: %d files, %s", task_id, len(files), human_size(total))
        for index, remote in enumerate(prepared.files):
            if _cancelled(task_id):
                _cancel(task)
                _cleanup_remote(provider, prepared)
                return
            row = files.get(remote.relpath)
            if row is None:
                continue
            dest = directory / row["relpath"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not within(directory, dest):
                _fail(task, "文件名非法", "path")
                _cleanup_remote(provider, prepared)
                return
            if dest.exists() and dest.stat().st_size == remote.size and remote.size > 0:
                done_bytes += remote.size
                _mark_file(row["id"], "done", remote.size, remote.size)
                continue
            part = dest.with_name(dest.name + ".part")
            offset = part.stat().st_size if part.exists() else 0
            if offset > 0 and (empty_only or 0 < remote.size < offset):
                part.unlink(missing_ok=True)
                offset = 0
            _mark_file(row["id"], "downloading", offset, remote.size)
            # Providers that already hold the file locally can move it into
            # place instead of streaming it a second time.
            moved = False
            if offset == 0:
                try:
                    moved = bool(provider.localize(remote, part))
                except Exception:
                    log.warning("localize failed for %s", remote.relpath, exc_info=True)
                    moved = False
            if moved:
                ok = True
                _bump(task_id, done_bytes + (part.stat().st_size if part.exists() else 0))
            else:
                ok = _download(
                    provider, remote, part, offset, task_id, row["id"],
                    lambda current, base=done_bytes: _bump(task_id, base + current),
                    empty_only=empty_only,
                )
            if not ok:
                _cleanup_remote(provider, prepared)
                return
            expected_size = 0 if empty_only else remote.size
            if (empty_only or expected_size) and part.stat().st_size != expected_size:
                if empty_only:
                    part.unlink(missing_ok=True)
                _fail(task, f"文件大小校验失败：{remote.relpath}", "size")
                _cleanup_remote(provider, prepared)
                return
            os.replace(part, dest)
            done_bytes += expected_size
            _mark_file(row["id"], "done", expected_size, expected_size)
            _bump(task_id, done_bytes, force=True)

        # Finalise -------------------------------------------------------
        charges.record_ingress(user["id"], task_id, total, provider=task.get("provider") or "")
        with db.db() as conn:
            for f in conn.execute("SELECT id,size,status FROM files WHERE task_id=?", (task_id,)):
                if f["status"] != "done":
                    conn.execute("UPDATE files SET status='done',downloaded=size WHERE id=?",
                                 (f["id"],))
        days = int(services.effective_limits(user)["retention_days"] or 0) \
            or int(db.get_setting("default_retention_days", 7) or 7)
        ready_at = int(time.time())
        expires = ready_at + max(1, days) * 86400
        db.update_task(task_id, status="ready", message="已就绪", speed_bps=0,
                       downloaded_bytes=total, ready_at=ready_at, expires_at=expires)
        db.audit("task.ready", f"{task['title']} ({human_size(total)})",
                 actor_id=user["id"], actor_name=user["username"])
        log.info("task %s ready in %.1fs", task_id, time.time() - started_at)
        _cleanup_remote(provider, prepared)
    except Exception as exc:
        log.exception("task %s failed", task_id)
        _fail(task, f"下载失败: {exc}", "internal")
        if provider and prepared:
            _cleanup_remote(provider, prepared)


def _attach_files(task_id: str, prepared: Prepared) -> dict[str, dict]:
    rows: dict[str, dict] = {}
    used: set[str] = set()
    now = int(time.time())
    with db.db() as conn:
        conn.execute("DELETE FROM files WHERE task_id=?", (task_id,))
        for remote in prepared.files:
            rel = safe_relpath(remote.relpath)
            if rel in used:
                stem, dot, ext = rel.rpartition(".")
                if dot and len(ext) <= 12:
                    rel = f"{stem} ({random.randint(2, 9999)}).{ext}"
                else:
                    rel = f"{rel} ({random.randint(2, 9999)})"
            used.add(rel)
            remote.relpath = rel
            file_id = os.urandom(8).hex()
            conn.execute(
                "INSERT INTO files(id,task_id,relpath,size,mime,remote_path,file_id,status,"
                "downloaded,updated_at) VALUES (?,?,?,?,?,?,?,'pending',0,?)",
                (file_id, task_id, rel, int(remote.size or 0),
                 _mime(remote.relpath), remote.remote_path or "", remote.file_id or "", now),
            )
            rows[rel] = {"id": file_id, "relpath": rel, "size": int(remote.size or 0)}
    return rows


def _mime(name: str) -> str:
    import mimetypes
    return mimetypes.guess_type(name)[0] or "application/octet-stream"


PARALLEL_MIN_SIZE = 16 * 1024 * 1024   # 16MB 以上才分片
PARALLEL_PARTS = 4                     # 每文件连接数


def _download(provider, remote: RemoteFile, part: Path, offset: int, task_id: str,
              file_id: str, on_progress, *, empty_only: bool = False) -> bool:
    # 大文件全新下载用多连接分片，突破单连接限速
    if offset == 0 and remote.size >= PARALLEL_MIN_SIZE and hasattr(provider, "open"):
        if _download_parallel(provider, remote, part, task_id, on_progress):
            return True
        # 分片失败则回退单线程（清掉残留）
        for tmp in part.parent.glob(part.name + ".p*"):
            tmp.unlink(missing_ok=True)
    return _download_sequential(provider, remote, part, offset, task_id, on_progress,
                                empty_only=empty_only)


def _download_parallel(provider, remote: RemoteFile, part: Path, task_id: str, on_progress) -> bool:
    size = int(remote.size or 0)
    if size <= 0:
        return False
    n = PARALLEL_PARTS
    if size < n * 2 * 1024 * 1024:
        n = max(1, size // (2 * 1024 * 1024) or 1)
    seg = (size + n - 1) // n
    segments = []
    for i in range(n):
        start = i * seg
        if start >= size:
            break
        segments.append((start, min(start + seg, size)))

    lock = threading.Lock()
    done = [0]
    errors: list[str] = []

    def run_segment(idx: int, start: int, end: int) -> None:
        length = end - start
        tmp = part.with_name(f"{part.name}.p{idx}")
        stream = None
        try:
            stream = provider.open(remote, start, length)
            with open(tmp, "wb") as fh:
                while True:
                    if _cancelled(task_id):
                        return
                    chunk = stream.read(512 * 1024)
                    if not chunk:
                        break
                    fh.write(chunk)
                    with lock:
                        done[0] += len(chunk)
                        on_progress(done[0])
            if tmp.stat().st_size != length:
                errors.append(f"分片 {idx} 大小不符")
        except Exception as exc:
            errors.append(str(exc))
        finally:
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass

    threads = []
    for idx, (start, end) in enumerate(segments):
        t = threading.Thread(target=run_segment, args=(idx, start, end), daemon=True)
        threads.append(t)
        t.start()
    for t in threads:
        t.join()

    if _cancelled(task_id) or errors:
        return False
    # 按顺序合并分片
    try:
        with open(part, "wb") as out:
            for idx in range(len(segments)):
                tmp = part.with_name(f"{part.name}.p{idx}")
                with open(tmp, "rb") as fh:
                    shutil.copyfileobj(fh, out)
                tmp.unlink(missing_ok=True)
    except Exception:
        return False
    return part.stat().st_size == size


def _download_sequential(provider, remote: RemoteFile, part: Path, offset: int, task_id: str,
                         on_progress, *, empty_only: bool = False) -> bool:
    attempts = 3
    for attempt in range(attempts):
        if _cancelled(task_id):
            return False
        stream = None
        try:
            stream = provider.open(remote, offset)
            if empty_only:
                if stream.read(1):
                    _fail(db.task_by_id(task_id) or {},
                          f"文件大小校验失败：{remote.relpath}", "size")
                    return False
                with open(part, "wb"):
                    return True
            with open(part, "ab") as fh:
                last = time.time()
                while True:
                    if _cancelled(task_id):
                        return False
                    chunk = stream.read(512 * 1024)
                    if not chunk:
                        break
                    fh.write(chunk)
                    offset += len(chunk)
                    on_progress(offset)
                    if time.time() - last > 4:
                        last = time.time()
                        db.update_task(task_id, updated_at=int(time.time()))
            return True
        except Exception as exc:
            log.warning("download %s attempt %d failed: %s", remote.relpath, attempt + 1, exc)
            if attempt + 1 >= attempts:
                _fail(db.task_by_id(task_id) or {}, f"下载失败：{remote.relpath}（{exc}）", "download")
                return False
            time.sleep(2 + attempt * 3)
            offset = part.stat().st_size if part.exists() else 0
        finally:
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass
    return False


def _bump(task_id: str, total: int, force: bool = False) -> None:
    now = time.time()
    with _PROGRESS_LOCK:
        last_at, last_total = _PROGRESS.get(task_id, (0.0, total))
        if not force and now - last_at < 1.0:
            return
        _PROGRESS[task_id] = (now, total)
    speed = 0
    if now - last_at > 0.3:
        speed = int(max(0, total - last_total) / (now - last_at))
    db.update_task(task_id, downloaded_bytes=total, speed_bps=max(0, speed))


def _mark_file(file_id: str, status: str, downloaded: int, size: int) -> None:
    with db.db() as conn:
        conn.execute(
            "UPDATE files SET status=?,downloaded=?,size=?,updated_at=? WHERE id=?",
            (status, downloaded, size, int(time.time()), file_id),
        )


def _cancelled(task_id: str) -> bool:
    task = db.task_by_id(task_id)
    return not task or task["status"] in ("canceled", "deleted", "failed")


def _mark_account_error(account: dict | None, code: str, message: str) -> None:
    """Surface credential problems on the account card right away."""
    if not account or code not in ("auth", "bad_config"):
        return
    try:
        db.set_account_status(account["id"], "error", message[:300])
    except Exception:
        log.exception("failed to record account status")


def _fail(task: dict, message: str, code: str = "error") -> None:
    if not task:
        return
    db.update_task(task["id"], status="failed", error=message[:500], error_code=code,
                   message=message[:300], speed_bps=0)
    db.audit("task.failed", f"{task.get('title','')}: {message}", level="error",
             actor_id=task.get("user_id"))
    log.warning("task %s failed: %s", task["id"], message)


def _cancel(task: dict) -> None:
    db.update_task(task["id"], status="canceled", message="已取消", speed_bps=0)
    try:
        shutil.rmtree(task_directory(task), ignore_errors=True)
    except Exception:
        pass
    with db.db() as conn:
        conn.execute("DELETE FROM files WHERE task_id=?", (task["id"],))


def _cleanup_remote(provider, prepared: Prepared) -> None:
    try:
        provider.cleanup(prepared)
    except Exception:
        log.warning("remote cleanup failed", exc_info=True)


def cleanup_task(task_id: str) -> None:
    task = db.task_by_id(task_id)
    if not task:
        return
    try:
        shutil.rmtree(task_directory(task), ignore_errors=True)
    except Exception:
        log.warning("local cleanup failed for %s", task_id)


_LAST_HEARTBEAT = [0.0]


def _heartbeat_accounts() -> None:
    """Touch provider sessions every ~10 min so they don't idle out."""
    now = time.time()
    if now - _LAST_HEARTBEAT[0] < 600:
        return
    _LAST_HEARTBEAT[0] = now
    try:
        accounts = [a for a in db.list_accounts(enabled_only=True) if a["type"] == "baidu_fnos"]
    except Exception:
        return
    for account in accounts:
        try:
            config = json.loads(sealer().open(account["config"]).decode("utf-8"))
            provider = build(account["type"], config)
            if hasattr(provider, "ping"):
                provider.ping()
            db.set_account_status(account["id"], "ok", "")
        except ProviderError as exc:
            if exc.code in ("auth", "bad_config"):
                db.set_account_status(account["id"], "error", str(exc)[:300])
                log.warning("account %s heartbeat failed: %s", account["id"], exc)
        except Exception:
            log.debug("heartbeat error", exc_info=True)


def _cleanup_loop() -> None:
    while not _STOP.wait(60):
        try:
            _heartbeat_accounts()
        except Exception:
            log.warning("heartbeat loop failed", exc_info=True)
        try:
            plans.sweep_expired()
            plans.expire_mixed_orders()
            grants.expire_stale()
        except Exception:
            log.warning("plan sweep failed", exc_info=True)
        try:
            now = int(time.time())
            with db.db() as conn:
                rows = conn.execute(
                    "SELECT * FROM tasks WHERE status='ready' AND expires_at IS NOT NULL "
                    "AND expires_at<?", (now,),
                ).fetchall()
            for row in rows:
                task = dict(row)
                cleanup_task(task["id"])
                db.update_task(task["id"], status="expired", message="已过期清理", speed_bps=0)
                db.audit("task.expired", task["title"])
        except Exception:
            log.exception("cleanup loop error")
