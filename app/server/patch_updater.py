#!/usr/bin/env python3
"""Re-apply the CloudShare bridge to fnOS 应用更新管理器.

The update manager is a separate FPK that can be upgraded independently, and
an upgrade replaces ``main.py`` and drops the CloudShare bridge.  This script
is idempotent and is called from the CloudShare install/upgrade hooks (which
run as root), so the bridge comes back after a manager upgrade.

It never touches the manager's database and never rewrites unrelated logic.
"""
from __future__ import annotations

import os
import py_compile
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MANAGER = "/vol1/@appcenter/fnos-update-manager/main.py"
TOKEN = "/vol1/@appdata/fnos-update-manager/.cloudshare_install_token"
MARK = "def cloudshare_install_token_ok("
ROUTE_MARK = 'if path == "/api/install-cloudshare":'

MIN_BAD = ('                    if candidate["min_version"] and not is_newer('
           'current, candidate["min_version"]):\n'
           '                        result["update_available"] = True')
MIN_GOOD = ('                    if candidate["min_version"] and is_newer('
            'current, candidate["min_version"]):\n'
            '                        # current < min_version -> forced upgrade\n'
            '                        result["update_available"] = True')

TOKEN_ANCHOR = "os.makedirs(BACKUP_DIR, exist_ok=True)"
TOKEN_BLOCK = '''os.makedirs(BACKUP_DIR, exist_ok=True)


def ensure_cloudshare_install_token():
    """Local token used only by the CloudShare FPK to request an upgrade."""
    try:
        if not os.path.isfile(INSTALL_TOKEN_FILE):
            with open(INSTALL_TOKEN_FILE, "w", encoding="ascii") as handle:
                handle.write(secrets.token_hex(32) + "\\n")
            os.chmod(INSTALL_TOKEN_FILE, 0o644)
        return True
    except OSError:
        return False


ensure_cloudshare_install_token()'''


def read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def write(path: str, text: str) -> None:
    tmp = path + ".cloudshare.tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(text)
    shutil.copymode(path, tmp)
    os.replace(tmp, path)


def main() -> int:
    if not os.path.isfile(MANAGER):
        print("skip: 应用更新管理器未安装")
        return 0
    src = read(MANAGER)
    changed = False

    # 1. version comparison for min_version (upstream has it inverted)
    if MIN_BAD in src:
        src = src.replace(MIN_BAD, MIN_GOOD, 1)
        changed = True

    # 2. imports + token file constant
    if "\nimport subprocess" not in src:
        src = src.replace("import socket\nimport sqlite3",
                          "import socket\nimport sqlite3\nimport subprocess", 1)
        changed = True
    if "INSTALL_TOKEN_FILE =" not in src:
        src = src.replace(
            'DB_PATH = os.path.join(DATA_DIR, "manager.db")',
            'DB_PATH = os.path.join(DATA_DIR, "manager.db")\n'
            'INSTALL_TOKEN_FILE = os.path.join(DATA_DIR, ".cloudshare_install_token")',
            1)
        changed = True
    if TOKEN_ANCHOR in src and "def ensure_cloudshare_install_token(" not in src:
        src = src.replace(TOKEN_ANCHOR, TOKEN_BLOCK, 1)
        changed = True

    # 3. bridge functions
    if MARK not in src:
        anchor = "class Handler(BaseHTTPRequestHandler):"
        if anchor in src:
            funcs = read(os.path.join(HERE, "updater_bridge_funcs.txt")).rstrip() + "\n\n\n"
            src = src.replace(anchor, funcs + anchor, 1)
            changed = True
        else:
            print("error: 找不到 Handler 定义，管理器结构可能已变化")
            return 2

    # 4. bridge route
    if ROUTE_MARK not in src:
        anchor = '            body = parse_json(self)\n            if path == "/api/auth/setup":'
        if anchor in src:
            route = read(os.path.join(HERE, "updater_bridge_route.txt")).rstrip() + "\n"
            src = src.replace(anchor, '            body = parse_json(self)\n'
                                      + route
                                      + '            if path == "/api/auth/setup":', 1)
            changed = True
        else:
            print("error: 找不到路由插入点，管理器结构可能已变化")
            return 2

    if changed:
        backup = MANAGER + ".cloudshare-bak"
        if not os.path.isfile(backup):
            shutil.copy2(MANAGER, backup)
        write(MANAGER, src)
        try:
            py_compile.compile(MANAGER, doraise=True)
        except py_compile.PyCompileError as exc:
            shutil.copy2(backup, MANAGER)
            print("error: 补丁后语法错误，已回滚:", exc)
            return 3
        print("patched: 应用更新管理器已接入 CloudShare 安装接口")
    else:
        print("ok: 应用更新管理器补丁已存在")

    # 5. token file
    try:
        if not os.path.isfile(TOKEN):
            import secrets as _secrets
            with open(TOKEN, "w", encoding="ascii") as handle:
                handle.write(_secrets.token_hex(32) + "\n")
            os.chmod(TOKEN, 0o644)
            print("token: 已创建安装令牌")
    except OSError as exc:
        print("warn: 无法创建安装令牌:", exc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
