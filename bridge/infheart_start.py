"""Blender（画面あり）の起動時に読み込む。InfHeartOS の内蔵 MCP サーバーが立ち上がったら、
接続先とトークンを、この PC の中だけのファイルへ書く（エージェントから接続するため）。
Writes the local endpoint and token of the InfHeartOS MCP server to a file so that your agent can connect.

blender [file.blend] --python infheart_start.py -- <out_json> [--sign-in]
"""
import json
import os
import sys

import bpy

OUT = sys.argv[sys.argv.index("--") + 1]
_LAST_WRITTEN = None


def _poll():
    global _LAST_WRITTEN
    try:
        from InfHeartOS.src.studio.agent import get_builtin_mcp_server
    except Exception as e:  # noqa: BLE001
        print("[chara-bridge] InfHeartOS not loaded yet:", e)
        return 2.0
    snap = get_builtin_mcp_server().snapshot()
    if snap.get("status") != "ready":
        print("[chara-bridge] MCP status:", snap.get("status"), snap.get("error"))
        return 2.0
    pair = (snap["endpoint"], snap["token"])
    if _LAST_WRITTEN == pair and os.path.exists(OUT):
        return 10.0
    parent = os.path.dirname(os.path.abspath(OUT))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"endpoint": snap["endpoint"], "token": snap["token"]}, f)
    os.replace(tmp, OUT)
    _LAST_WRITTEN = pair
    print("[chara-bridge] MCP ready:", snap["endpoint"])
    return 10.0  # keep the file current if the token rotates


def _start_sign_in():
    """--sign-in: start the Tripo device sign-in once (opens the authorization page in the browser)."""
    try:
        from InfHeartOS.src.studio.account import Account
    except Exception as e:  # noqa: BLE001
        print("[chara-bridge] account not ready:", e)
        return 2.0
    acc = Account.get_instance()
    if acc.is_logged_in():
        print("[chara-bridge] already signed in")
        return None
    if getattr(acc, "region_detecting", False):
        return 2.0
    acc.login()
    print("[chara-bridge] sign-in started")
    return None


bpy.app.timers.register(_poll, first_interval=3.0, persistent=True)
if "--sign-in" in sys.argv:
    bpy.app.timers.register(_start_sign_in, first_interval=6.0)
