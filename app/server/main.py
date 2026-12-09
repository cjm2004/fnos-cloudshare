#!/usr/bin/env python3
"""CloudShare server entry point."""
from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import socket
import socketserver
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

import db
import updater
import worker
from config import cfg, setup as setup_config
from httpapi import App

log = logging.getLogger("cloudshare")


class DualStackServer(socketserver.ThreadingMixIn):
    daemon_threads = True
    allow_reuse_address = True


from http.server import BaseHTTPRequestHandler, HTTPServer  # noqa: E402


class Server(DualStackServer, HTTPServer):
    address_family = socket.AF_INET6

    def server_bind(self):
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except OSError:
            pass
        super().server_bind()


class IPv4Server(DualStackServer, HTTPServer):
    address_family = socket.AF_INET


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "CloudShare/1.0"
    sys_version = ""

    def setup(self):
        super().setup()
        try:
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass

    def do_GET(self):
        self.server.app.handle(self)

    def do_HEAD(self):
        self.server.app.handle(self)

    def do_POST(self):
        self.server.app.handle(self)

    def do_PUT(self):
        self.server.app.handle(self)

    def do_PATCH(self):
        self.server.app.handle(self)

    def do_DELETE(self):
        self.server.app.handle(self)

    def log_message(self, fmt, *args):
        log.debug("%s - %s", self.client_address[0] if self.client_address else "-", fmt % args)


def setup_logging(data_dir: Path) -> None:
    log_dir = data_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    fh = RotatingFileHandler(log_dir / "service.log", maxBytes=5 * 1024 * 1024,
                             backupCount=5, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    if os.environ.get("CS_CONSOLE") == "1":
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)


def bootstrap_admin() -> None:
    """Consume the install-time password hash written by install_callback."""
    path = cfg().bootstrap_path
    if not path.exists():
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        username = str(data.get("username") or "admin")
        password_hash = str(data.get("password_hash") or "")
        site_name = str(data.get("site_name") or "").strip()
        if password_hash and not db.has_admin():
            db.init(username, password_hash)
            log.info("管理员账号 %s 已初始化", username)
        if site_name:
            db.set_setting("site_name", site_name[:60])
        path.unlink(missing_ok=True)
    except Exception:
        log.exception("bootstrap admin failed")
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description="CloudShare")
    parser.add_argument("--data", required=True, help="persistent data directory")
    parser.add_argument("--etc", required=True, help="persistent config directory")
    parser.add_argument("--web", required=True, help="static UI directory")
    parser.add_argument("--port", type=int, default=19021)
    parser.add_argument("--host", default="::")
    args = parser.parse_args()

    cfg_obj = setup_config(args.data, args.etc, args.web, args.port, args.host)
    setup_logging(cfg_obj.data_dir)
    db.init()
    bootstrap_admin()

    if not db.has_admin():
        token = cfg_obj.setup_token()
        log.warning("首次安装：请在网页输入安装口令 %s", token)
        try:
            print(f"[CloudShare] 首次安装口令: {token}", flush=True)
        except OSError:
            pass

    worker.start()
    updater.start()
    app = App(Path(args.web))
    server = None
    try:
        server = Server((args.host, args.port), Handler)
    except OSError as exc:
        log.warning("IPv6 双栈监听失败（%s），回退 IPv4", exc)
        server = IPv4Server(("0.0.0.0", args.port), Handler)
    server.app = app
    log.info("CloudShare listening on %s:%s", args.host, args.port)

    stop_event = threading.Event()

    def _stop(signum, _frame):
        log.info("received signal %s, shutting down", signum)
        stop_event.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        worker.stop()
        try:
            server.server_close()
        except Exception:
            pass
        log.info("CloudShare stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
