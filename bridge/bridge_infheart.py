"""Blender and Tripo InfHeartOS local MCP client helpers for 3D Chara Make Studio."""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

_CB = None


def bind(cb):
    global _CB
    _CB = cb


def _mac_blender_apps():
    for root in (Path("/Applications"), Path.home() / "Applications"):
        yield root / "Blender.app"
        yield from sorted(root.glob("Blender *.app"), reverse=True)
        yield from sorted(root.glob("Blender*/Blender.app"), reverse=True)


def find_blender():
    cands = []
    s = _CB._settings().get("blender")
    if s:
        cands.append(Path(s).expanduser())
    w = shutil.which("blender")
    if w:
        cands.append(Path(w))
    if sys.platform == "darwin":
        cands.extend(_mac_blender_apps())
    elif os.name == "nt":
        for d in ("C:", "D:", "E:"):
            programs = Path(d + "/Program Files")
            cands.append(programs / "blender.exe")
            for base in (programs / "Blender Foundation", programs):
                try:
                    cands += sorted(base.glob("Blender*/blender.exe"), reverse=True)
                except OSError:
                    pass
    for c in cands:
        try:
            if sys.platform == "darwin" and c.suffix.lower() == ".app":
                c = c / "Contents" / "MacOS" / "Blender"
            if c.is_file() and (os.name == "nt" or os.access(c, os.X_OK)):
                return c
        except OSError:
            pass
    return None


def infheart_addon():
    roots = []
    if os.environ.get("APPDATA"):
        roots.append(Path(os.environ["APPDATA"]) / "Blender Foundation" / "Blender")
    roots += [Path.home() / "Library/Application Support/Blender", Path.home() / ".config/blender"]
    for root in roots:
        try:
            hits = sorted(root.glob("*/scripts/addons/InfHeartOS"), reverse=True) + sorted(
                root.glob("*/extensions/*/InfHeartOS"), reverse=True
            )
        except OSError:
            hits = []
        if hits:
            return hits[0]
    return None


def _read_ih_conn():
    last_err = None
    for attempt in range(2):
        try:
            conn = json.loads(_CB.IH_CONN.read_text(encoding="utf-8"))
            break
        except (json.JSONDecodeError, OSError) as exc:
            last_err = exc
            if attempt == 0:
                time.sleep(0.1)
    else:
        raise last_err
    if not isinstance(conn, dict) or not conn.get("endpoint") or not conn.get("token"):
        raise ValueError("invalid infheart_conn")
    if not str(conn["endpoint"]).startswith(("http://127.0.0.1:", "http://localhost:")):
        raise ValueError("endpoint")
    return conn


def _parse_mcp_response(raw):
    if not raw.strip():
        return None
    if raw.lstrip().startswith("{"):
        return json.loads(raw)
    msgs = [json.loads(ln[5:].strip()) for ln in raw.splitlines() if ln.startswith("data:")]
    return msgs[-1] if msgs else None


def infheart_call(tool, args=None, timeout=8):
    conn = _read_ih_conn()
    endpoint = conn["endpoint"]
    token = conn["token"]
    hdr = {
        "Authorization": "Bearer " + token,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2025-06-18",
    }
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def rpc(i, method, params=None, sid=None):
        body = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if i:
            body["id"] = i
        h = dict(hdr)
        if sid:
            h["Mcp-Session-Id"] = sid
        req = urllib.request.Request(endpoint, data=json.dumps(body).encode(), headers=h, method="POST")
        with opener.open(req, timeout=timeout) as r:
            new_sid = r.headers.get("Mcp-Session-Id") or sid
            raw = r.read().decode("utf-8")
        return _parse_mcp_response(raw), new_sid

    def ensure_session():
        _, new_sid = rpc(
            1,
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "3d-chara-make-studio", "version": "1.0"},
            },
        )
        rpc(0, "notifications/initialized", sid=new_sid)
        with _CB._IH_LOCK:
            _CB.IH["endpoint"] = endpoint
            _CB.IH["token"] = token
            _CB.IH["session_id"] = new_sid
        return new_sid

    with _CB._IH_LOCK:
        if _CB.IH.get("endpoint") == endpoint and _CB.IH.get("token") == token:
            sid = _CB.IH.get("session_id")
        else:
            _CB.IH["endpoint"] = endpoint
            _CB.IH["token"] = token
            _CB.IH["session_id"] = None
            sid = None

    if not sid:
        sid = ensure_session()

    try:
        res, _ = rpc(2, "tools/call", {"name": tool, "arguments": args or {}}, sid=sid)
    except urllib.error.HTTPError as exc:
        if exc.code in (404, 409):
            with _CB._IH_LOCK:
                _CB.IH["session_id"] = None
            sid = ensure_session()
            res, _ = rpc(2, "tools/call", {"name": tool, "arguments": args or {}}, sid=sid)
        elif exc.code == 401:
            with _CB._IH_LOCK:
                _CB.IH["session_id"] = None
            raise
        else:
            raise

    text = "".join(c.get("text", "") for c in (res or {}).get("result", {}).get("content", []) if c.get("type") == "text")
    return json.loads(text) if text.lstrip().startswith("{") else {"text": text}


def _classify_ih_error(exc):
    if isinstance(exc, urllib.error.HTTPError) and exc.code == 401:
        return True, "認証トークン不一致（Blender を手動再起動した場合は再接続してください）"
    reason_obj = getattr(exc, "reason", None)
    if (
        isinstance(exc, (TimeoutError, socket.timeout))
        or isinstance(reason_obj, (TimeoutError, socket.timeout))
        or ("timed out" in str(exc).lower())
    ):
        return False, "Blender が処理中で応答タイムアウト"
    return False, "InfHeartOS に接続できません"


def infheart_status(_body=None, force=False):
    if isinstance(_body, dict) and _body.get("force"):
        force = True
    now = time.time()
    with _CB._IH_LOCK:
        cached = _CB.IH.get("cache")
        if not force and cached is not None:
            prev_state = cached.get("state")
            ttl = 15.0 if (prev_state in ("ready", "signin") and not cached.get("reconnecting")) else 5.0
            if now - float(_CB.IH.get("cache_at") or 0.0) < ttl:
                return dict(cached)

    out = {"state": "stopped", "credits": None, "blender": None, "addon": None}
    try:
        acc = (_CB.infheart_call("get_infheartos_capabilities", timeout=6).get("account") or {})
        out["state"] = "ready" if acc.get("logged_in") else "signin"
        if acc.get("logged_in") and acc.get("credits") is not None and not acc.get("credits_loading"):
            out["credits"] = acc["credits"]
            _CB.t_credits({"balance": acc["credits"]})
        ok_at = time.time()
        with _CB._IH_LOCK:
            _CB.IH["fail_count"] = 0
            _CB.IH["last_error"] = ""
            _CB.IH["last_ok_at"] = ok_at
            _CB.IH["last_ok_out"] = dict(out)
            _CB.IH["cache"] = dict(out)
            _CB.IH["cache_at"] = ok_at
        return out
    except Exception as exc:  # noqa: BLE001
        is_401, reason = _classify_ih_error(exc)
        err_at = time.time()
        with _CB._IH_LOCK:
            if is_401:
                _CB.IH["fail_count"] = 3
                _CB.IH["session_id"] = None
            else:
                _CB.IH["fail_count"] = int(_CB.IH.get("fail_count") or 0) + 1
            _CB.IH["last_error"] = reason
            last_ok = _CB.IH.get("last_ok_out")
            within_grace = (
                last_ok is not None
                and not force
                and not is_401
                and _CB.IH["fail_count"] < 3
                and (err_at - float(_CB.IH.get("last_ok_at") or 0.0)) < 45.0
            )
            if within_grace:
                grace_out = dict(last_ok)
                grace_out["reconnecting"] = True
                grace_out["reason"] = reason
                _CB.IH["cache"] = dict(grace_out)
                _CB.IH["cache_at"] = err_at
                return grace_out
            _CB.IH["last_ok_out"] = None

    ad, bl = _CB.infheart_addon(), _CB.find_blender()
    out["addon"], out["blender"] = (str(ad) if ad else None), (str(bl) if bl else None)
    if not bl:
        out["state"] = "no_blender"
    elif not ad:
        out["state"] = "no_addon"
    elif time.time() - _CB.IH["started"] < 90:
        out["state"] = "starting"
    else:
        out["reason"] = reason
    with _CB._IH_LOCK:
        _CB.IH["cache"] = dict(out)
        _CB.IH["cache_at"] = time.time()
    return out


def infheart_start(_body=None):
    st = _CB.infheart_status(force=True)
    if st["state"] in ("ready", "signin", "starting", "no_blender", "no_addon"):
        return st
    with _CB._IH_LOCK:
        _CB.IH["session_id"] = None
        _CB.IH["fail_count"] = 0
        _CB.IH["cache"] = None
        _CB.IH["cache_at"] = 0.0
        _CB.IH["last_ok_out"] = None
        _CB.IH["last_error"] = ""
    _CB.IH_CONN.parent.mkdir(parents=True, exist_ok=True)
    try:
        _CB.IH_CONN.unlink()
    except OSError:
        pass
    subprocess.Popen(
        [st["blender"], "--python", str(_CB.IH_START), "--", str(_CB.IH_CONN), "--sign-in"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
    )
    _CB.IH["started"] = time.time()
    _CB.log("Blender を起動しました（InfHeartOS）:", st["blender"])
    st["state"] = "starting"
    return st


def run_infheart(args):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    if not args:
        print("usage: chara_bridge.py infheart <tool> [JSON | @file]")
        return 1
    raw = args[1] if len(args) > 1 else "{}"
    if raw.startswith("@"):
        raw = Path(raw[1:]).read_text(encoding="utf-8-sig")
    try:
        out = _CB.infheart_call(args[0], json.loads(raw), timeout=620)
    except Exception as e:  # noqa: BLE001
        print("InfHeartOS: %s" % e)
        return 1
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0
