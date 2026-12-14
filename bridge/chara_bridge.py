"""3D Chara Make Studio <-> agent bridge / 3Dキャラメイクスタジオ連携ブリッジ
(Python standard library only / 追加インストールなし)

  python chara_bridge.py serve [--port 8766] [--open]
      Serve the app at http://127.0.0.1:8766/ (this PC only). Use --workspace DIR to override the session folder.
  python chara_bridge.py mcp [--port 8766]
      MCP server (stdio) for agents.
  python chara_bridge.py wait [--timeout sec]
      Wait until a request arrives, print it and exit.
  python chara_bridge.py tool <name> <JSON | @file>
      Call an MCP tool without MCP.
  python chara_bridge.py infheart <tool> [JSON | @file]
      Call a tool of the InfHeartOS MCP server inside Blender (local).

Listens on 127.0.0.1 only.
"""
from contextlib import contextmanager
import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import bridge_http as _http  # noqa: E402
import bridge_infheart as _infheart  # noqa: E402
import bridge_policies as _policies  # noqa: E402
import bridge_workspace as _workspace  # noqa: E402

ROOT = HERE.parent
APP = ROOT / "3DCharaMakeStudio.html"
GUIDE_JA = ROOT / "docs" / "AGENT_GUIDE.ja.md"
DEFAULT_PORT = 8766
SESSION_WORKSPACE = None
_MCP_AGENT = ""

DATA = ROOT / "data"
REQS = DATA / "requests"
REFS = DATA / "library" / "refs"
SEEN = DATA / "agent_seen.json"
CREDITS = DATA / "credits.json"
SETTINGS = DATA / "settings.json"
SECRETS = DATA / "secrets.json"
PROJECT = DATA / "project.json"
HEALTH = DATA / "health.json"
TOKEN_FILE = DATA / ".bridge_token"
WAIT_HB = DATA / "wait_heartbeat.json"
IH_CONN = Path(tempfile.gettempdir()) / "3d_chara_make_studio" / "infheart_conn.json"
IH_START = Path(__file__).with_name("infheart_start.py")
_IH_LOCK = threading.Lock()

_DEFAULT_REQS = REQS
_DEFAULT_REFS = REFS
_DEFAULT_SEEN = SEEN
_DEFAULT_PROJECT = PROJECT


def _default_ih_state():
    return {
        "started": 0.0,
        "session_id": None,
        "endpoint": None,
        "token": None,
        "cache": None,
        "cache_at": 0.0,
        "last_ok_at": 0.0,
        "last_ok_out": None,
        "fail_count": 0,
        "last_error": "",
    }


IH = _default_ih_state()
PROVIDER_RE = re.compile(r"^[a-z0-9_]{1,64}$")
DEFAULT_SECRET_PROVIDERS = ("openai_gpt_image_26",)

MAX_BODY = 60 * 1024 * 1024
IMG_EXT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
VID_EXT = {".mp4": "video/mp4", ".webm": "video/webm"}
MODEL_EXT = {".glb": "model/gltf-binary", ".vrm": "model/gltf-binary"}
SHOW_EXT = {**IMG_EXT, **VID_EXT, **MODEL_EXT}
ASSET_EXT = (".blend", ".glb", ".gltf", ".fbx", ".obj", ".vrm", ".usd", ".usdz", ".stl")
DATA_URL = re.compile(r"^data:image/(png|jpeg|webp);base64,")
ID_RE = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{4}$")
STAMP = str(int(Path(__file__).stat().st_mtime))


def read_version():
    """App version from the VERSION file at the repository root ("0.0.0" if missing)."""
    try:
        return (ROOT / "VERSION").read_text(encoding="utf-8").strip() or "0.0.0"
    except OSError:
        return "0.0.0"


VERSION = read_version()

PICK_CODE = (
    "import sys, tkinter as tk\n"
    "from tkinter import filedialog\n"
    "sys.stdout.reconfigure(encoding='utf-8')\n"
    "r = tk.Tk(); r.withdraw(); r.attributes('-topmost', True)\n"
    "print(filedialog.askdirectory(title='モデル・素材フォルダを選択', mustexist=True) or '')\n"
)

# Re-export constants & functions from split modules for 100% backward compatibility.
DIAG_KEYS = _policies.DIAG_KEYS
STEP_CHECK_COUNTS = _policies.STEP_CHECK_COUNTS
STEP_DEFAULT_REFS = _policies.STEP_DEFAULT_REFS
INSTRUCTIONS = _policies.INSTRUCTIONS

WORKSPACE_FOLDERS = _workspace.WORKSPACE_FOLDERS
MOTION_ID_RE = _workspace.MOTION_ID_RE
RETOPO_BAKE_REPO_URL = _workspace.RETOPO_BAKE_REPO_URL
workspace_root = _workspace.workspace_root
init_workspace_folders = _workspace.init_workspace_folders
sync_workspace_refs = _workspace.sync_workspace_refs
list_workspace_models = _workspace.list_workspace_models
find_motion_dir = _workspace.find_motion_dir
list_motions = _workspace.list_motions
load_motion_by_id = _workspace.load_motion_by_id
find_retopo_bake_repo = _workspace.find_retopo_bake_repo

find_blender = _infheart.find_blender
infheart_addon = _infheart.infheart_addon
_read_ih_conn = _infheart._read_ih_conn
_parse_mcp_response = _infheart._parse_mcp_response
infheart_call = _infheart.infheart_call
_classify_ih_error = _infheart._classify_ih_error
infheart_status = _infheart.infheart_status
infheart_start = _infheart.infheart_start
run_infheart = _infheart.run_infheart

Handler = _http.Handler
OneOwnerServer = _http.OneOwnerServer
ping = _http.ping
load_or_create_token = _http.load_or_create_token
start_http = _http.start_http


def log(*a):
    print("[chara-bridge]", *a, file=sys.stderr, flush=True)


def _settings():
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def detect_skills():
    """設定先、同梱版、隣接する Skills の順に検出する。"""
    cands = []
    if _settings().get("skills_dir"):
        cands.append(Path(_settings()["skills_dir"]))
    cands.append(ROOT / "skills" / "lida-avatar-workflow")
    cands.append(ROOT.parent / "3DCharaMakeSkills-Lida" / "skills" / "lida-avatar-workflow")
    for p in cands:
        skill_md = p / "SKILL.md"
        if skill_md.is_file():
            scripts_dir = p / "scripts"
            tools = sorted(f.name for f in scripts_dir.glob("lida_*.py")) if scripts_dir.is_dir() else []
            mref = p / "assets" / "model-reference"
            refs = sorted(f.name for f in mref.glob("*/*") if f.suffix.lower() in (".vrm", ".blend")) if mref.is_dir() else []
            return {
                "found": True,
                "path": str(p.resolve()),
                "skill_md": str(skill_md.resolve()),
                "tools": tools,
                "has_reference_vrm": any(n.lower().endswith(".vrm") for n in refs),
                "reference_models": refs,
                "bundled": p.resolve() == (ROOT / "skills" / "lida-avatar-workflow").resolve(),
            }
    return {"found": False, "path": None, "skill_md": None, "tools": [], "has_reference_vrm": False}


def detect_kanzashi():
    """同梱（または設定）の Kanzashi アドオン ZIP とスクリプトを探す（読むだけ）"""
    cands = []
    if _settings().get("kanzashi_dir"):
        cands.append(Path(_settings()["kanzashi_dir"]))
    cands.append(ROOT / "addons" / "kanzashi")
    for p in cands:
        zips = sorted(p.glob("Kanzashi-addon-*.zip")) if p.is_dir() else []
        scripts = p / "scripts"
        if zips or (scripts / "kanzashi_run.py").is_file():
            addon = zips[-1] if zips else None
            ver = addon.stem.rsplit("-", 1)[-1] if addon else None
            return {
                "found": True,
                "path": str(p.resolve()),
                "version": ver,
                "addon_zip": str(addon.resolve()) if addon else None,
                "scripts": str(scripts.resolve()) if scripts.is_dir() else None,
                "bundled": p.resolve() == (ROOT / "addons" / "kanzashi").resolve(),
            }
    return {"found": False, "path": None, "version": None, "addon_zip": None, "scripts": None, "bundled": False}


# ---------------------------------------------------------------- 作業フォルダ紐づけ状態 (.chara_studio) & 旧版移行
def _maybe_migrate_legacy_data(ws, sd):
    """v1.0〜v1.3 の旧 DATA 直下データを、既定 DATA/workspace 利用時のみ初回1回非破壊コピー移行する。"""
    marker = sd / ".migrated_v14"
    if marker.exists():
        return
    try:
        is_default_ws = ws.resolve() == (DATA / "workspace").resolve()
    except OSError:
        is_default_ws = False
    if not is_default_ws:
        return
    has_new = any((sd / name).exists() for name in ("project.json", "requests", "library", "seen.json"))
    if has_new:
        try:
            sd.mkdir(parents=True, exist_ok=True)
            marker.write_text("existing\n", encoding="utf-8")
        except OSError:
            pass
        return
    legacy_items = [
        (DATA / "project.json", sd / "project.json", False),
        (DATA / "requests", sd / "requests", True),
        (DATA / "library", sd / "library", True),
        (DATA / "agent_seen.json", sd / "seen.json", False),
        (DATA / "seen.json", sd / "seen.json", False),
    ]
    migrated = []
    for src, dst, is_dir in legacy_items:
        if not src.exists() or dst.exists():
            continue
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if is_dir:
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
            migrated.append(src.name)
        except Exception:  # noqa: BLE001
            pass
    if migrated:
        try:
            sd.mkdir(parents=True, exist_ok=True)
            marker.write_text("migrated: " + ", ".join(migrated) + "\n", encoding="utf-8")
        except OSError:
            pass


def _studio_state_dir():
    ws = workspace_root()
    sd = ws / ".chara_studio"
    _maybe_migrate_legacy_data(ws, sd)
    return sd


def _use_patched_path(cur, default):
    return cur != default and not _settings().get("workspace_dir")


def project_file():
    if _use_patched_path(PROJECT, _DEFAULT_PROJECT):
        return PROJECT
    return _studio_state_dir() / "project.json"


def requests_dir():
    if _use_patched_path(REQS, _DEFAULT_REQS):
        return REQS
    return _studio_state_dir() / "requests"


def library_dir():
    if _use_patched_path(REFS, _DEFAULT_REFS):
        return REFS.parent
    return _studio_state_dir() / "library"


def refs_dir():
    if _use_patched_path(REFS, _DEFAULT_REFS):
        return REFS
    return library_dir() / "refs"


def seen_file():
    if _use_patched_path(SEEN, _DEFAULT_SEEN):
        return SEEN
    return _studio_state_dir() / "seen.json"


# ---------------------------------------------------------------- 依頼の保存
def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(".%s.%d.%s.tmp" % (path.name, os.getpid(), secrets.token_hex(4)))
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def req_dir(rid):
    if not ID_RE.match(rid or ""):
        raise ValueError("依頼の ID が正しくありません: %r" % rid)
    return requests_dir() / rid


def load_req(rid):
    p = req_dir(rid) / "request.json"
    if not p.is_file():
        raise ValueError("その ID の依頼はありません: %s" % rid)
    return json.loads(p.read_text(encoding="utf-8"))


def save_req(req):
    req["updated"] = time.time()
    write_json(req_dir(req["id"]) / "request.json", req)


def all_reqs():
    out = []
    rdir = requests_dir()
    if rdir.is_dir():
        for d in rdir.iterdir():
            p = d / "request.json"
            if ID_RE.match(d.name) and p.is_file():
                try:
                    out.append(json.loads(p.read_text(encoding="utf-8")))
                except Exception:  # noqa: BLE001
                    pass
    return sorted(out, key=lambda r: r["id"], reverse=True)


def add_message(req, text):
    req.setdefault("messages", []).append({"t": time.time(), "text": str(text)[:2000]})


def _clean_design_config(raw):
    if not isinstance(raw, dict):
        return {}
    out = {}
    for k, v in raw.items():
        ks = str(k)[:64]
        low = ks.lower()
        if any(w in low for w in ("api_key", "apikey", "secret", "token", "password")):
            continue
        if isinstance(v, (str, int, float, bool)) or v is None:
            out[ks] = v[:1000] if isinstance(v, str) else v
    return out


def _opt_float(val):
    if val is None or val == "":
        return None
    try:
        return max(0.0, float(val))
    except (TypeError, ValueError):
        return None


QUALITY_PROFILE_IDS = ("light", "standard", "high")
QUALITY_BUDGET_KEYS = ("tris", "trisMax", "materials", "materialsMax", "bones", "texture", "texMemMB")


def _clean_quality_profile(qp):
    """Keep only known keys of the quality profile the app sends; None if it is unusable."""
    if not isinstance(qp, dict) or qp.get("id") not in QUALITY_PROFILE_IDS:
        return None
    budget = qp.get("budget") if isinstance(qp.get("budget"), dict) else {}
    clean_budget = {}
    for k in QUALITY_BUDGET_KEYS:
        v = budget.get(k)
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)) and v >= 0:
            clean_budget[k] = int(v)
    return {
        "id": qp["id"],
        "name": str(qp.get("name", ""))[:40],
        "budget": clean_budget,
        "step_rule": str(qp.get("step_rule", ""))[:600],
    }


def create_request(body):
    rid = time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(2)
    d = req_dir(rid)
    d.mkdir(parents=True, exist_ok=True)
    req = {
        "id": rid,
        "lang": "en" if body.get("lang") == "en" else "ja",
        "step": int(body.get("step") or 1),
        "type": str(body.get("type", "step"))[:40],
        "title": str(body.get("title", ""))[:100],
        "character_name": str(body.get("character_name", ""))[:80],
        "text": str(body.get("text", ""))[:8000],
        "prompt": str(body.get("prompt", ""))[:4000],
        "status": "pending",
        "created": time.time(),
        "messages": [],
        "results": [],
        "files": {},
        "tripo": body.get("tripo") if isinstance(body.get("tripo"), dict) else {},
        "design_config": _clean_design_config(body.get("design_config")),
    }
    # The old common cap applies only to requests without per-service fields.
    separate = "credit_limit_mcp" in body or "credit_limit_infheart" in body
    req["credit_limit"] = None if separate else _opt_float(body.get("credit_limit"))
    req["credit_limit_infheart"] = _opt_float(body.get("credit_limit_infheart"))
    req["credit_limit_mcp"] = _opt_float(body.get("credit_limit_mcp"))
    req["estimated_mcp_credits"] = _opt_float(body.get("estimated_mcp_credits"))
    qp = _clean_quality_profile(body.get("quality_profile"))
    if qp:
        req["quality_profile"] = qp

    plan = body.get("plan")
    if isinstance(plan, dict):
        plan = dict(plan)
        if plan.get("step4Sub") and not plan.get("step4_sub"):
            plan["step4_sub"] = plan["step4Sub"]
        if "design_config" in plan or req["design_config"]:
            req["design_config"] = req["design_config"] or _clean_design_config(plan.get("design_config"))
            plan["design_config"] = req["design_config"]
        write_json(d / "plan.json", plan)
        req["files"]["plan"] = str(d / "plan.json")

    lib = body.get("library")
    if isinstance(lib, dict):
        req["library"] = {
            "references": [
                {k: str(r.get(k, ""))[:400] for k in ("role", "part", "label", "path")}
                for r in (lib.get("references") or [])[:60]
                if isinstance(r, dict)
            ],
            "model_folders": [
                {
                    "label": str(s.get("label", ""))[:200],
                    "path": str(s.get("path", ""))[:400],
                    "files": s.get("files") if isinstance(s.get("files"), dict) else None,
                }
                for s in (lib.get("model_folders") or [])[:30]
                if isinstance(s, dict)
            ],
        }

    save_req(req)
    return req


def safe_name(name, ext):
    stem = re.sub(r"[^\w\-ぁ-んァ-ヶ一-龠ー]+", "_", Path(str(name)).stem)[:40] or "image"
    return "%s_%s_%s%s" % (time.strftime("%Y%m%d-%H%M%S"), secrets.token_hex(2), stem, ext)


def upload_ref(body):
    data = str(body.get("data", ""))
    m = DATA_URL.match(data)
    if not m:
        raise ValueError("png / jpg / webp の画像だけ登録できます")
    name = safe_name(body.get("name", ""), {"png": ".png", "jpeg": ".jpg", "webp": ".webp"}[m.group(1)])
    rdir = refs_dir()
    rdir.mkdir(parents=True, exist_ok=True)
    (rdir / name).write_bytes(base64.b64decode(data.split(",", 1)[1]))
    return {"name": name, "path": str(rdir / name)}


def keep_result(body):
    base = (req_dir(body.get("id")) / "results").resolve()
    src = (base / Path(str(body.get("name", ""))).name).resolve()
    if src.parent != base or not src.is_file() or src.suffix.lower() not in IMG_EXT:
        raise ValueError("その結果はありません")
    name = "%s_%s" % (body.get("id"), src.name)
    rdir = refs_dir()
    rdir.mkdir(parents=True, exist_ok=True)
    if not (rdir / name).is_file():
        shutil.copyfile(src, rdir / name)
    return {"name": name, "path": str(rdir / name)}


def scan_path(body):
    """登録するパスがあるかと、中のファイルの数（種類ごと）。中身は読まない"""
    p = Path(str(body.get("path", "")))
    exts = tuple(IMG_EXT) if body.get("kind") == "ref" else ASSET_EXT
    if not p.exists():
        return {"exists": False}
    if p.is_file():
        return {"exists": True, "is_dir": False, "counts": {p.suffix.lower(): 1}}
    counts, seen = {}, 0
    for _, _, files in os.walk(p):
        for f in files:
            e = os.path.splitext(f)[1].lower()
            if e in exts:
                counts[e] = counts.get(e, 0) + 1
            seen += 1
        if seen > 20000:
            break
    return {"exists": True, "is_dir": True, "counts": counts}


def pick_folder(_body=None):
    r = subprocess.run([sys.executable, "-c", PICK_CODE], capture_output=True, timeout=600)
    return {"path": r.stdout.decode("utf-8", "replace").strip()}


# ---------------------------------------------------------------- ローカル API キー管理（Git 除外）
def _load_secrets():
    try:
        d = json.loads(SECRETS.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _mask_secret(val):
    s = str(val or "").strip()
    if not s:
        return ""
    return "****" + s[-4:] if len(s) > 4 else "****"


def secrets_status():
    raw = _load_secrets()
    out = {}
    for prov in DEFAULT_SECRET_PROVIDERS:
        v = str(raw.get(prov) or "").strip()
        out[prov] = {"configured": bool(v), "masked": _mask_secret(v) if v else ""}
    for prov, val in raw.items():
        if not PROVIDER_RE.match(str(prov)):
            continue
        v = str(val or "").strip()
        if v:
            out[prov] = {"configured": True, "masked": _mask_secret(v)}
    return out


def save_secret(body):
    provider = str(body.get("provider") or "").strip()
    if not PROVIDER_RE.match(provider):
        raise ValueError("プロバイダ名が正しくありません（英小文字・数字・_ のみ）")
    api_key = str(body.get("api_key") or "").strip()
    data = _load_secrets()
    if api_key:
        data[provider] = api_key[:512]
    else:
        data.pop(provider, None)
    write_json(SECRETS, data)
    return secrets_status()


def _strip_secret_keys(obj):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            low = str(k).lower()
            if any(w in low for w in ("api_key", "apikey", "secret", "token", "password")):
                continue
            out[k] = _strip_secret_keys(v)
        return out
    if isinstance(obj, list):
        return [_strip_secret_keys(x) for x in obj]
    return obj


def load_project():
    pf = project_file()
    if not pf.is_file():
        return {"exists": False, "state": None}
    try:
        st = json.loads(pf.read_text(encoding="utf-8"))
        if not isinstance(st, dict):
            return {"exists": False, "state": None}
        return {"exists": True, "state": st}
    except Exception:  # noqa: BLE001
        return {"exists": False, "state": None}


def save_project(body):
    state = body.get("state")
    if not isinstance(state, dict):
        raise ValueError("state はオブジェクトで指定してください")
    clean = _strip_secret_keys(state)
    now = time.time()
    clean["updated_at"] = now
    write_json(project_file(), clean)
    return {"ok": True, "saved_at": now}


def reset_project(_body=None):
    """現在の作業フォルダの .chara_studio/ 内進捗・依頼・参照のみ安全に初期化する（モデルや settings.json は無変更）。"""
    pf = project_file()
    rdir = requests_dir()
    ldir = library_dir()
    sf = seen_file()
    # リセット後に旧 DATA/ から再マイグレーションされないようマーカーを確保
    if not _use_patched_path(PROJECT, _DEFAULT_PROJECT):
        sd = workspace_root() / ".chara_studio"
        try:
            sd.mkdir(parents=True, exist_ok=True)
            (sd / ".migrated_v14").write_text("reset\n", encoding="utf-8")
        except OSError:
            pass
    for f in (pf, sf):
        try:
            if f.is_file():
                f.unlink()
        except OSError:
            pass
    for d in (rdir, ldir):
        try:
            if d.is_dir():
                shutil.rmtree(d)
        except OSError:
            pass
    return {"ok": True, "workspaceId": _http._workspace_id(), "reset_at": time.time()}


# ---------------------------------------------------------------- 接続ヘルス・TripoMCP 設定検出
def _load_health():
    try:
        d = json.loads(HEALTH.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def detect_tripo_mcp_config():
    """標準 MCP 設定ファイルを読むだけで確認し、tripo サーバー設定の有無と検出元種別名のみ返す（パス・シークレット非返却）"""
    home = Path.home()
    cands = [
        ("antigravity", home / ".gemini" / "antigravity" / "mcp_config.json", "json"),
        ("claude", home / ".claude.json", "json"),
        ("claude", home / ".claude" / "settings.json", "json"),
        ("codex", home / ".codex" / "config.toml", "toml"),
    ]
    sources = []
    for src_name, path, kind in cands:
        if src_name in sources:
            continue
        try:
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            found = False
            if kind == "json":
                obj = json.loads(text)
                if isinstance(obj, dict):
                    servers = obj.get("mcpServers")
                    if not isinstance(servers, dict):
                        servers = obj.get("servers") if isinstance(obj.get("servers"), dict) else {}
                    found = any("tripo" in str(k).lower() for k in servers.keys())
            else:
                found = bool(re.search(r"^\s*\[mcp_servers\.[^\]]*tripo[^\]]*\]", text, re.IGNORECASE | re.MULTILINE))
            if found:
                sources.append(src_name)
        except Exception:  # noqa: BLE001
            pass
    return {"detected": bool(sources), "sources": sources}


def _agent_seen_sec():
    try:
        return round(time.time() - json.loads(seen_file().read_text(encoding="utf-8"))["t"])
    except Exception:  # noqa: BLE001
        return None


def _tripo_check_needed():
    h = _load_health()
    st = str(h.get("tripo_state") or "unknown")
    checked = float(h.get("checked_at") or 0)
    requested = float(h.get("check_requested_at") or 0)
    return st != "ready" or requested > checked


def _detect_codex_env():
    """Codex 実行環境かどうかを環境変数名の有無だけで判定する（値は絶対に返さない）"""
    for k in os.environ:
        ku = k.upper()
        if ku.startswith("CODEX") or ku == "OPENAI_CODEX":
            return True
    return False


def _client_agent(info):
    # Keep only recognized products, never arbitrary client metadata.
    if not isinstance(info, dict):
        return ""
    name = re.sub(r"[-_ ]", "", str(info.get("name") or "").lower())
    if "antigravity" in name:
        return "Antigravity"
    if name in ("claudecode", "claudecodecli"):
        return "Claude Code"
    if name in ("codex", "codexcli", "codexmcpclient"):
        return "Codex"
    return ""


def _current_agent():
    if _MCP_AGENT:
        return _MCP_AGENT
    if os.environ.get("ANTIGRAVITY_AGENT") or os.environ.get("ANTIGRAVITY_CLI"):
        return "Antigravity"
    if os.environ.get("CLAUDECODE") == "1" or os.environ.get("CLAUDE_CODE_ENTRYPOINT"):
        return "Claude Code"
    return "Codex" if _detect_codex_env() else ""


class AgentBusy(RuntimeError):
    pass


@contextmanager
def _agent_lock():
    """Serialize ownership checks and request mutations across CLI and MCP processes."""
    path = WAIT_HB.with_name("agent.lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as file:
        file.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(file.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX)
        # Closing the descriptor releases the lock, including on process exit.
        yield


def _owner():
    path = WAIT_HB.with_name("agent_owner.json")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def _authorize_agent(take_over=False, waiting=False):
    """Called under _agent_lock. Never trust a tool's self-reported display name."""
    name = _current_agent() or "unknown"
    owner = _owner()
    previous = owner.get("agent")
    switching = previous != name
    # CLI invocations have different PIDs even within one chat. Store no raw session IDs.
    session = os.environ.get({"Codex": "CODEX_THREAD_ID", "Claude Code": "CLAUDE_CODE_SESSION_ID"}.get(name, "STUDIO_AGENT_SESSION"))
    key = hashlib.sha256(session.encode()).hexdigest() if session else ""
    different_chat = not switching and key and owner.get("session") and key != owner["session"]
    if different_chat and not take_over:
        if _wait_active() or any(r.get("status") in ("working", "waiting_user") for r in all_reqs()):
            raise AgentBusy("AGENT_BUSY: 同じ製品の別セッションが担当中です。自動再試行しないでください。")
    if switching and previous and not take_over:
        if not (name == "Codex" and previous in ("Antigravity", "unknown") and not owner.get("manual")):
            raise AgentBusy(f"AGENT_BUSY: {previous} が担当中です。待ち受けを停止し、自動再試行しないでください。")
    if switching or take_over or different_chat or (key and not owner.get("session")):
        write_json(WAIT_HB.with_name("agent_owner.json"), {
            "agent": name, "manual": take_over or (not switching and bool(owner.get("manual"))),
            "session": key,
        })
    if switching or take_over:
        WAIT_HB.unlink(missing_ok=True)
    if waiting:
        hb = _read_wait_hb()
        if hb and hb.get("pid") != os.getpid():
            raise AgentBusy("AGENT_BUSY: 別の待ち受けが動作中です。自動再試行しないでください。")
        _touch_wait_hb()
    touch_seen()


def _call_agent_tool(fn, args):
    if fn in (t_guide, t_wait):
        return fn(args)
    with _agent_lock():
        _authorize_agent(take_over=fn is t_open and args.get("take_over") is True)
        return fn(args)


def _touch_wait_hb():
    name = _current_agent()
    write_json(WAIT_HB, {"t": time.time(), "pid": os.getpid(),
                         "agent_name": name, "is_codex": name == "Codex"})


def _clear_wait_hb():
    with _agent_lock():
        hb = _read_wait_hb()
        if hb and hb.get("pid") == os.getpid():
            WAIT_HB.unlink(missing_ok=True)


def _read_wait_hb():
    try:
        hb = json.loads(WAIT_HB.read_text(encoding="utf-8"))
        if isinstance(hb, dict) and (time.time() - float(hb.get("t", 0))) < 12:
            return hb
    except Exception:  # noqa: BLE001
        pass
    return None


def _wait_active():
    return _read_wait_hb() is not None


def _wait_hb_is_codex():
    hb = _read_wait_hb()
    return bool(hb and hb.get("is_codex"))


def load_connection_state():
    seen = _agent_seen_sec()
    hb = _read_wait_hb()
    wait_active = hb is not None
    working = [r for r in all_reqs() if r.get("status") in ("working", "waiting_user")]
    has_working = bool(working)
    agent_state = "working" if has_working else "listening" if wait_active else "stopped"
    h = _load_health()
    ih = infheart_status()
    st = str(h.get("tripo_state") or "unknown")
    if st not in ("ready", "error", "unknown"):
        st = "unknown"
    note = str(h.get("tripo_note") or "")
    if ih.get("state") == "ready":
        st = "ready"
        if not note:
            note = "InfHeartOS 接続済"
    agent_name = str(h.get("agent_name") or "")
    # A worker outlives its wait heartbeat. Never infer its identity from the HTTP server.
    worker = next((r["worker_name"] for r in working if r.get("worker_name")), "")
    owner = _owner().get("agent") if has_working or wait_active else None
    if owner and owner != "unknown":
        agent_name = owner
    elif worker:
        agent_name = worker
    elif hb and hb.get("agent_name"):
        agent_name = hb["agent_name"]
    elif (hb and hb.get("is_codex")) or h.get("is_codex"):
        agent_name = "Codex"
    is_codex = "codex" in agent_name.lower()
    return {
        "agent_seen_sec": seen,
        "wait_active": wait_active,
        "agent_connected": bool(wait_active or has_working),
        "agent_working": has_working,
        "agent_state": agent_state,
        "is_codex": is_codex,
        "tripo_config": detect_tripo_mcp_config(),
        "tripo_state": st,
        "tripo_note": note,
        "infheart": ih,
        "agent_name": agent_name,
        "checked_at": h.get("checked_at"),
        "check_requested_at": h.get("check_requested_at"),
    }


def request_connection_check(_body=None):
    h = _load_health()
    h["check_requested_at"] = time.time()
    write_json(HEALTH, h)
    return load_connection_state()


def set_mcp_balance(body):
    try:
        c = json.loads(CREDITS.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        c = {"rates": {}}
    val = body.get("balance")
    if val is None or (isinstance(val, str) and not val.strip()):
        c.pop("mcp_balance", None)
        c.pop("mcp_t", None)
    else:
        try:
            c["mcp_balance"] = max(0.0, float(val))
        except (TypeError, ValueError):
            raise ValueError("残高は数値で指定してください")
        c["mcp_t"] = time.time()
    write_json(CREDITS, c)
    return load_credits()


POST_API = {
    "/api/upload_ref": upload_ref,
    "/api/keep_result": keep_result,
    "/api/sync_refs": sync_workspace_refs,
    "/api/scan": scan_path,
    "/api/pick_folder": pick_folder,
    "/api/secrets": save_secret,
    "/api/project": save_project,
    "/api/project/reset": reset_project,
    "/api/check_connection": request_connection_check,
    "/api/infheart": infheart_status,
    "/api/infheart_start": infheart_start,
    "/api/init_folders": init_workspace_folders,
    "/api/mcp_balance": set_mcp_balance,
}


def project_updated_at():
    pf = project_file()
    if not pf.is_file():
        return None
    try:
        st = json.loads(pf.read_text(encoding="utf-8"))
        if isinstance(st, dict) and isinstance(st.get("updated_at"), (int, float)):
            return float(st["updated_at"])
    except Exception:  # noqa: BLE001
        pass
    try:
        return pf.stat().st_mtime
    except OSError:
        return None


def _apply_project_progress(step=None, checked_indices=None, check_all=False, diag_updates=None, expected_len=None):
    loaded = load_project()
    st = dict(loaded["state"]) if loaded.get("exists") and isinstance(loaded.get("state"), dict) else {}
    if step is not None and (checked_indices is not None or check_all):
        s_int = int(step)
        if not (1 <= s_int <= 10):
            raise ValueError("step は 1〜10 で指定してください")
        checks = st.get("checks") if isinstance(st.get("checks"), dict) else {}
        key = str(s_int)
        cur = list(checks.get(key)) if isinstance(checks.get(key), list) else []
        idxs = [
            int(i)
            for i in (checked_indices or [])
            if isinstance(i, (int, float)) and not isinstance(i, bool) and 0 <= int(i) < 32
        ]
        if check_all:
            fallback = (
                int(expected_len)
                if isinstance(expected_len, int) and not isinstance(expected_len, bool) and expected_len > 0
                else STEP_CHECK_COUNTS.get(s_int, 4)
            )
            target_len = max(len(cur), (max(idxs) + 1) if idxs else 0, fallback)
            cur = [True] * target_len
        elif idxs:
            need = max(idxs) + 1
            if len(cur) < need:
                cur.extend([False] * (need - len(cur)))
            for i in idxs:
                cur[i] = True
        checks[key] = cur
        st["checks"] = checks
    if isinstance(diag_updates, dict) and diag_updates:
        diag = st.get("diag") if isinstance(st.get("diag"), dict) else {}
        for k, v in diag_updates.items():
            if k not in DIAG_KEYS or not isinstance(v, dict):
                continue
            entry = dict(diag.get(k)) if isinstance(diag.get(k), dict) else {}
            if "status" in v:
                entry["status"] = str(v["status"])[:32]
            if "note" in v:
                entry["note"] = str(v["note"])[:500]
            diag[k] = entry
        st["diag"] = diag
    now = time.time()
    st["updated_at"] = now
    write_json(project_file(), _strip_secret_keys(st))
    return {"ok": True, "updated_at": now, "checks": st.get("checks", {}), "diag": st.get("diag", {})}


def public(req):
    return {
        k: req.get(k)
        for k in (
            "id", "step", "type", "title", "character_name", "prompt", "status", "created",
            "messages", "results", "credits_used", "credits_used_infheart", "credits_used_mcp",
            "credit_limit", "credit_limit_infheart", "credit_limit_mcp", "estimated_mcp_credits",
            "tripo", "design_config",
        )
    }


def load_credits():
    try:
        c = json.loads(CREDITS.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"balance": None, "age_sec": None, "mcp_balance": None, "mcp_age_sec": None, "rates": {}}
    age = round(time.time() - c.get("t", 0)) if c.get("balance") is not None else None
    mcp_age = round(time.time() - c.get("mcp_t", 0)) if c.get("mcp_balance") is not None and c.get("mcp_t") is not None else None
    return {
        "balance": c.get("balance"),
        "age_sec": age,
        "mcp_balance": c.get("mcp_balance"),
        "mcp_age_sec": mcp_age,
        "rates": c.get("rates", {}),
    }


# ---------------------------------------------------------------- MCP（stdio）
def touch_seen():
    try:
        write_json(seen_file(), {"t": time.time()})
    except Exception:  # noqa: BLE001
        pass


def _default_refs_for_step(step, plan_data=None):
    if isinstance(plan_data, dict):
        if step in (4, None) and plan_data.get("step4_sub"):
            sub = str(plan_data.get("step4_sub")).strip()
            if sub in STEP_DEFAULT_REFS:
                return list(STEP_DEFAULT_REFS[sub])
        if step in (8, None) and plan_data.get("step8_sub"):
            sub = str(plan_data.get("step8_sub")).strip()
            if sub in STEP_DEFAULT_REFS:
                return list(STEP_DEFAULT_REFS[sub])
    if step is not None:
        try:
            s_int = int(step)
            if s_int in STEP_DEFAULT_REFS:
                return list(STEP_DEFAULT_REFS[s_int])
        except (TypeError, ValueError):
            pass
    return []


def resolve_skill_references(plan_data, skills_info, step=None, lang="ja"):
    """plan.refs（空・未設定時は STEP_DEFAULT_REFS で補完）から実ファイル絶対パスと未解決一覧を返す。"""
    refs = []
    if isinstance(plan_data, dict) and isinstance(plan_data.get("refs"), list):
        refs = [r for r in plan_data.get("refs") if isinstance(r, str) and r.strip()]
    if not refs:
        refs = _default_refs_for_step(step, plan_data)
    if _policies.mouth_topology_enabled(step, plan_data) and "mouth-topology.md" not in refs:
        refs.append("mouth-topology.md")
    if (step in (8, 9) or (step == 4 and isinstance(plan_data, dict) and plan_data.get("step4_sub") == "4-4")) and "model-toon.md" not in refs:
        refs.append("model-toon.md")
    if not refs:
        return [], []
    if not isinstance(skills_info, dict):
        return [], [r.strip() for r in refs]
    sk_path = skills_info.get("path")
    if not sk_path:
        return [], [r.strip() for r in refs]
    base = (Path(sk_path) / "references").resolve()
    if not base.is_dir():
        return [], [r.strip() for r in refs]
    prefer_en = str(lang or "").strip().lower() == "en"
    out = []
    unresolved = []
    seen = set()
    seen_unresolved = set()
    for raw in refs:
        raw_s = raw.strip()
        rel = raw_s.replace("\\", "/")
        if rel.startswith("./"):
            rel = rel[2:]
        if rel.lower().startswith("references/"):
            rel = rel[len("references/"):]
        cand_list = []
        if prefer_en and not rel.lower().startswith("en/"):
            cand_list.append(base / "en" / rel)
        cand_list.append(base / rel)
        matched = None
        for cand_raw in cand_list:
            try:
                cand = cand_raw.resolve()
                if base in cand.parents and cand.is_file():
                    matched = str(cand)
                    break
            except OSError:
                continue
        if matched:
            if matched not in seen:
                seen.add(matched)
                out.append(matched)
        elif raw_s not in seen_unresolved:
            seen_unresolved.add(raw_s)
            unresolved.append(raw_s)
    return out, unresolved


def resolve_skill_reference_paths(plan_data, skills_info, step=None, lang="ja"):
    """plan.refs から検出済みスキルディレクトリ配下の実ファイル絶対パスを解決する。"""
    paths, _ = resolve_skill_references(plan_data, skills_info, step=step, lang=lang)
    return paths


_PLAN_SUMMARY_KEYS = (
    "step4_sub",
    "step8_sub",
    "expression",
    "irisShape",
    "faceFormMode",
    "mouthTopology",
    "expressionStyle",
    "reviewViews",
    "toonBuild",
    "winkStyle",
    "mouthRigMode",
    "retopoBake",
    "tripoPartSplit",
    "grayscaleClayThreeview",
    "underwearModeling",
    "underwearWear",
    "underwearImageModel",
    "retextureImageModel",
    "exprSheet3dMulti",
    "exprSheetMaps",
    "exprSheetImageModel",
    "qualityProfile",
    "goal",
)


def _extract_plan_summary(plan_data):
    if not isinstance(plan_data, dict):
        return {}
    return {k: plan_data[k] for k in _PLAN_SUMMARY_KEYS if k in plan_data and plan_data[k] is not None}


def _is_resumed_waiting_pickup(req):
    if req.get("status") != "working":
        return False
    if req.get("resume_pending"):
        return True
    resumed_at = float(req.get("resumed_at") or 0)
    handled_at = float(req.get("resume_handled_at") or 0)
    return resumed_at > 0 and resumed_at > handled_at


def _actionable_reqs():
    """wait で即座に拾うべき依頼（pending または waiting_user→working へ再開復帰した未処理依頼）を返す。"""
    return [r for r in all_reqs() if r.get("status") == "pending" or _is_resumed_waiting_pickup(r)]


def for_agent(req, with_plan=False):
    out = {
        k: req.get(k)
        for k in ("id", "lang", "step", "type", "title", "character_name", "text", "prompt", "status", "files", "library", "tripo", "design_config", "messages", "results")
    }
    if req.get("user_answer"):
        out["user_answer"] = req.get("user_answer")
    if req.get("resumed_at"):
        out["resumed_at"] = req.get("resumed_at")
    out["results_dir"] = str(req_dir(req["id"]) / "results")
    out["credit_limit"] = req.get("credit_limit")
    out["credit_limit_infheart"] = req.get("credit_limit_infheart")
    out["credit_limit_mcp"] = req.get("credit_limit_mcp")
    out["estimated_mcp_credits"] = req.get("estimated_mcp_credits")
    out["credits_used"] = req.get("credits_used") or 0
    out["credits_used_infheart"] = req.get("credits_used_infheart") or 0
    out["credits_used_mcp"] = req.get("credits_used_mcp") or 0
    out["skills"] = detect_skills()
    out["kanzashi"] = detect_kanzashi()
    out["workspace_root"] = str(workspace_root())
    out["external_auth"] = {
        "secrets_status": secrets_status(),
        "secrets_file": str(SECRETS),
        "note": "生APIキーはログ・結果・Gitへ絶対に出力しないこと",
    }
    plan_data = None
    plan_path = req.get("files", {}).get("plan")
    if plan_path and Path(plan_path).is_file():
        try:
            loaded_plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
            if isinstance(loaded_plan, dict):
                plan_data = loaded_plan
        except Exception:  # noqa: BLE001
            plan_data = None
    ref_paths, unresolved_refs = resolve_skill_references(
        plan_data,
        out["skills"],
        step=req.get("step"),
        lang=req.get("lang") or "ja",
    )
    out["skill_reference_paths"] = ref_paths
    out["unresolved_skill_refs"] = unresolved_refs
    out["plan_summary"] = _extract_plan_summary(plan_data)
    out["skill_read_rule"] = (
        "工程着手前に必ず skill_reference_paths の実ファイル本文を読み直し、要約や過去メモだけで簡略化・逸脱しないこと。"
    )
    retopo_repo = None
    if isinstance(plan_data, dict) and plan_data.get("retopoBake") is True:
        local_retopo = find_retopo_bake_repo()
        retopo_repo = {
            "url": RETOPO_BAKE_REPO_URL,
            "local_dir": str(local_retopo) if local_retopo else None,
        }
    out.update(_policies.build_agent_policies(req, plan=plan_data, retopo_bake_repo=retopo_repo))
    if with_plan and plan_data is not None:
        out["plan"] = plan_data
    return out


def t_guide(_a):
    sk = detect_skills()
    header = "Detected 3DCharaMakeSkills-Lida: %s\n\n" % (sk["skill_md"] or "not found")
    body = GUIDE_JA.read_text(encoding="utf-8") if GUIDE_JA.is_file() else "guide not found: %s" % GUIDE_JA
    return header + body


def t_open(a):
    port, running = _http.select_port(Handler.port or DEFAULT_PORT)
    url = "http://127.0.0.1:%d/" % port
    if not running:
        child = subprocess.Popen(
            [sys.executable, str(Path(__file__)), "serve", "--port", str(port), "--workspace", str(workspace_root()), "--exact-port"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
        for _ in range(60):
            time.sleep(0.1)
            if _http.matches_workspace(port):
                break
            if child.poll() is not None:
                raise RuntimeError("作業フォルダのブリッジを起動できませんでした")
        else:
            raise TimeoutError("作業フォルダのブリッジが応答しません")
    if a.get("open_browser", True):
        webbrowser.open(url)
    return {"url": url, "note": "Requests can be sent from the buttons of 3D Chara Make Studio."}


def _record_worker(req):
    name = _current_agent() or _load_health().get("agent_name")
    if name:
        req["worker_name"] = name


def t_wait(a):
    end = time.time() + max(0, min(float(a.get("timeout_seconds", 45)), 50))
    try:
        while True:
            with _agent_lock():
                _authorize_agent(waiting=True)
                pend = _actionable_reqs()
                if pend:
                    req = pend[-1]
                    was_resumed = _is_resumed_waiting_pickup(req)
                    if was_resumed:
                        req["resume_pending"] = False
                        req["resume_handled_at"] = time.time()
                        add_message(req, "エージェントが承認・再開を受け取りました")
                    else:
                        req["status"] = "working"
                        add_message(req, "エージェントが受け取りました")
                    _record_worker(req)
                    save_req(req)
                    return {
                        "request": for_agent(req, with_plan=True),
                        "resumed": was_resumed,
                        "more_pending": len(pend) - 1,
                        "tripo_check_needed": _tripo_check_needed(),
                    }
            if time.time() >= end:
                return {
                    "request": None,
                    "note": "いまは依頼がありません。",
                    "tripo_check_needed": _tripo_check_needed(),
                }
            time.sleep(1.0)
    finally:
        _clear_wait_hb()


def t_list(_a):
    out = []
    for r in all_reqs()[:30]:
        item = {k: r.get(k) for k in ("id", "step", "type", "title", "character_name", "status", "prompt")}
        item["resume_pending"] = _is_resumed_waiting_pickup(r)
        item["has_user_answer"] = bool(r.get("user_answer"))
        out.append(item)
    return out


def t_get(a):
    req = load_req(a.get("id"))
    if _is_resumed_waiting_pickup(req):
        req["resume_pending"] = False
        req["resume_handled_at"] = time.time()
        save_req(req)
    return for_agent(req, bool(a.get("include_plan", True)))


def t_progress(a):
    req = load_req(a.get("id"))
    _record_worker(req)
    add_message(req, a.get("message", ""))
    waiting = bool(a.get("waiting_user", False))
    if waiting:
        req["status"] = "waiting_user"
    elif req["status"] in ("pending", "waiting_user"):
        req["status"] = "working"
    if not waiting and req.get("resume_pending"):
        req["resume_pending"] = False
        req["resume_handled_at"] = time.time()
    save_req(req)
    return {"ok": True, "status": req["status"]}


def t_confirm(a):
    req = load_req(a.get("id"))
    _record_worker(req)
    req["status"] = "waiting_user"
    add_message(req, a.get("message") or "確認をお待ちしています")
    save_req(req)
    touch_seen()
    return {"ok": True, "status": "waiting_user"}


def t_result(a):
    req = load_req(a.get("id"))
    src = Path(str(a.get("path", "")))
    if not src.is_file():
        raise ValueError("ファイルがありません: %s" % src)
    label = str(a.get("label") or src.name)[:120]
    ext = src.suffix.lower()
    kind = "image" if ext in IMG_EXT else "video" if ext in VID_EXT else "model" if ext in MODEL_EXT else "file"
    if kind == "video" and src.stat().st_size > 300 * 1024 * 1024:
        kind = "file"
    elif kind == "model" and src.stat().st_size > 150 * 1024 * 1024:
        kind = "file"
    item = {"label": label, "kind": kind, "path": str(src), "name": ""}
    if kind != "file":
        out = req_dir(req["id"]) / "results"
        out.mkdir(parents=True, exist_ok=True)
        name = "%02d_%s%s" % (len(req["results"]) + 1, secrets.token_hex(3), src.suffix.lower())
        shutil.copyfile(src, out / name)
        item["name"] = name
    req["results"].append(item)
    add_message(req, "結果を追加: " + label)
    save_req(req)
    return {"ok": True, "shown_in_app": kind != "file"}


def t_credits(a):
    try:
        c = json.loads(CREDITS.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        c = {"rates": {}}
    backend = str(a.get("backend") or "").strip().lower()
    if a.get("mcp_balance") is not None:
        c["mcp_balance"], c["mcp_t"] = max(0.0, float(a["mcp_balance"])), time.time()
    if a.get("balance") is not None:
        if backend == "mcp":
            c["mcp_balance"], c["mcp_t"] = max(0.0, float(a["balance"])), time.time()
        else:
            c["balance"], c["t"] = float(a["balance"]), time.time()
    used, kind, count = a.get("used"), str(a.get("kind") or ""), a.get("count") or 1
    if used is not None:
        used = max(0.0, float(used))
        if backend == "mcp" and a.get("balance") is None and a.get("mcp_balance") is None and c.get("mcp_balance") is not None:
            c["mcp_balance"] = max(0.0, round(float(c["mcp_balance"]) - used, 2))
            c["mcp_t"] = time.time()
        if kind in ("image", "sheet", "model", "autorig", "retexture") and used > 0:
            c.setdefault("rates", {})[kind] = {
                "per_unit": round(used / max(1, int(count)), 2),
                "model": str(a.get("model") or "")[:60],
                "t": time.time(),
            }
        if a.get("id"):
            req = load_req(a["id"])
            req["credits_used"] = round(float(req.get("credits_used") or 0) + used, 2)
            if backend == "infheart":
                req["credits_used_infheart"] = round(float(req.get("credits_used_infheart") or 0) + used, 2)
                used_for_lim = req["credits_used_infheart"]
                lim = req.get("credit_limit_infheart")
                lim_label = "Tripo InfHeartOS"
                noted_key = "limit_noted_infheart"
            elif backend == "mcp":
                req["credits_used_mcp"] = round(float(req.get("credits_used_mcp") or 0) + used, 2)
                used_for_lim = req["credits_used_mcp"]
                lim = req.get("credit_limit_mcp")
                lim_label = "TripoMCP"
                noted_key = "limit_noted_mcp"
            else:
                used_for_lim = req["credits_used"]
                lim = req.get("credit_limit")
                lim_label = "Tripo"
                noted_key = "limit_noted"
            if req.get("credit_limit_mcp") is None and req.get("credit_limit_infheart") is None:
                lim = req.get("credit_limit")
                used_for_lim, lim_label, noted_key = req["credits_used"], "Tripo", "limit_noted"
            if lim is not None:
                left = round(lim - used_for_lim, 2)
                budget = {
                    "backend": backend or "all",
                    "limit": lim,
                    "used": used_for_lim,
                    "left": left,
                    "note": "上限に達しました。生成を止めて報告してください。" if left <= 0 else "残り %s クレジットまで。" % left,
                }
                if left <= 0 and not req.get(noted_key):
                    req[noted_key] = True
                    add_message(req, "%s クレジットの使用上限（%s）に達しました。生成を止めます。" % (lim_label, lim))
            save_req(req)
    write_json(CREDITS, c)
    out = {"ok": True, "credits": load_credits()}
    if a.get("id") and used is not None and "budget" in locals():
        out["budget"] = budget
    return out


def t_connection(a):
    touch_seen()
    h = _load_health()
    st = str(a.get("tripo_state") or "unknown").strip().lower()
    if st not in ("ready", "error", "unknown"):
        st = "unknown"
    h["tripo_state"] = st
    if "tripo_note" in a:
        h["tripo_note"] = str(a.get("tripo_note") or "")[:300]
    name = str(a.get("agent_name") or "").strip()[:80]
    if not name:
        name = _current_agent()
    if name or "agent_name" in a:
        h["agent_name"] = name
    h["is_codex"] = "codex" in str(h.get("agent_name") or "").lower()
    h["checked_at"] = time.time()
    write_json(HEALTH, h)
    if a.get("credits") is not None:
        t_credits({"balance": a["credits"]})
    return {"ok": True, "connection": load_connection_state()}


def t_update_progress(a):
    touch_seen()
    return _apply_project_progress(
        step=a.get("step"),
        checked_indices=a.get("checked_indices"),
        check_all=bool(a.get("check_all", False)),
        diag_updates=a.get("diag_updates"),
    )


_AUDIT_FAIL_STATUSES = frozenset((
    "findings",
    "completed_with_findings",
    "error",
    "failed",
    "fail",
    "ng",
    "warning",
    "warnings",
))


def _is_positive_num(val):
    return isinstance(val, (int, float)) and not isinstance(val, bool) and val > 0


def _extract_problem_keys(doc):
    names = []
    seen = set()
    for container_key in ("keys", "results", "shape_keys", "items"):
        items = doc.get(container_key)
        if not isinstance(items, list):
            continue
        for it in items:
            if not isinstance(it, dict):
                continue
            name = str(it.get("name") or it.get("key") or "").strip()
            if not name or name in seen:
                continue
            has_prob = (
                bool(it.get("problems"))
                or bool(it.get("findings"))
                or bool(it.get("has_problem"))
                or _is_positive_num(it.get("problem_count"))
                or str(it.get("status") or "").strip().lower() in _AUDIT_FAIL_STATUSES
            )
            if has_prob:
                seen.add(name)
                names.append(name)
                if len(names) >= 8:
                    return names
    return names


def _extract_finding_codes(doc):
    codes = []
    seen = set()
    sources = [doc.get("findings")]
    mech = doc.get("mechanical")
    if isinstance(mech, dict):
        sources.append(mech.get("findings"))
    for src in sources:
        if not isinstance(src, list):
            continue
        for it in src:
            code = ""
            if isinstance(it, dict):
                code = str(it.get("code") or it.get("kind") or it.get("id") or "").strip()
            elif isinstance(it, str):
                code = it.strip()
            if code and code not in seen:
                seen.add(code)
                codes.append(code)
                if len(codes) >= 8:
                    return codes
    return codes


def _inspect_audit_report_json(tool, report_path):
    try:
        doc = json.loads(Path(report_path).read_text(encoding="utf-8-sig"))
    except Exception as exc:  # noqa: BLE001
        raise ValueError("監査レポート JSON の読み込みに失敗しました (%s): %s" % (tool, exc)) from exc
    if not isinstance(doc, dict):
        raise ValueError("監査レポート JSON がオブジェクトではありません (%s): %s" % (tool, report_path))

    wp = doc.get("with_problems")
    if wp is None and isinstance(doc.get("summary"), dict):
        wp = doc["summary"].get("with_problems")
    if _is_positive_num(wp):
        pkeys = _extract_problem_keys(doc)
        detail = (" keys=%s" % ", ".join(pkeys)) if pkeys else ""
        raise ValueError("監査レポート %s に未解消の問題があります (with_problems=%s%s)" % (tool, wp, detail))

    fc = doc.get("finding_count")
    mech = doc.get("mechanical")
    mech_fc = mech.get("finding_count") if isinstance(mech, dict) else None
    if _is_positive_num(fc) or _is_positive_num(mech_fc):
        cnt = fc if _is_positive_num(fc) else mech_fc
        codes = _extract_finding_codes(doc)
        detail = (" codes=%s" % ", ".join(codes)) if codes else ""
        raise ValueError("監査レポート %s に未解消の検出項目があります (finding_count=%s%s)" % (tool, cnt, detail))

    top_warnings = doc.get("warnings")
    mech_warnings = mech.get("warnings") if isinstance(mech, dict) else None
    for wlist in (top_warnings, mech_warnings):
        if isinstance(wlist, list) and len(wlist) > 0:
            preview = []
            for w in wlist[:5]:
                if isinstance(w, dict):
                    preview.append(str(w.get("code") or w.get("kind") or w.get("message") or w)[:80])
                else:
                    preview.append(str(w)[:80])
            raise ValueError("監査レポート %s に未解消の警告があります (warnings=%d: %s)" % (tool, len(wlist), ", ".join(preview)))

    st = str(doc.get("status") or "").strip().lower()
    if st in _AUDIT_FAIL_STATUSES:
        codes = _extract_finding_codes(doc)
        detail = (" codes=%s" % ", ".join(codes)) if codes else ""
        raise ValueError("監査レポート %s のステータスが不合格です (status=%s%s)" % (tool, st, detail))
    return doc


def _validate_audit_evidence(raw):
    if not isinstance(raw, list):
        raise ValueError("audit_evidence は配列で指定してください")
    cleaned = []
    docs = []
    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError("audit_evidence[%d] はオブジェクトで指定してください" % idx)
        tool = str(item.get("tool") or "").strip()[:120]
        if not tool:
            raise ValueError("audit_evidence[%d].tool が空です" % idx)
        ec = item.get("exit_code")
        if isinstance(ec, bool) or not isinstance(ec, int):
            raise ValueError("audit_evidence[%d].exit_code は整数で指定してください" % idx)
        if ec != 0:
            raise ValueError("監査 %s が失敗しています (exit_code=%d)" % (tool, ec))
        rp = ""
        for k in ("report_path", "report", "path", "file"):
            v = str(item.get(k) or "").strip()
            if v:
                rp = v
                break
        if not rp:
            raise ValueError("audit_evidence[%d] には report_path（実在する監査レポート JSON パス）の指定が必須です" % idx)
        if not Path(rp).is_file():
            raise ValueError("監査レポートが存在しません: %s" % rp)
        doc = _inspect_audit_report_json(tool, rp)
        entry = {"tool": tool, "exit_code": ec, "report_path": rp}
        cleaned.append(entry)
        docs.append(doc)
    return cleaned, docs


def _required_audit_tools_for_request(req, plan):
    if str(req.get("type") or "") == "cleanup":
        return []
    try:
        step = int(req.get("step") or 0)
    except (TypeError, ValueError):
        return []
    step4_sub = str(plan.get("step4_sub") or "").strip() if isinstance(plan, dict) else ""
    step8_sub = str(plan.get("step8_sub") or "").strip() if isinstance(plan, dict) else ""
    if step == 4:
        if step4_sub == "4-1":
            return [("neck-audit", ("neck-audit", "neck_audit"))]
        if step4_sub == "4-2":
            req_tools = [("eye-audit", ("eye-audit", "eye_audit"))]
            if isinstance(plan, dict) and plan.get("underwearModeling") is True:
                req_tools.append(("lida_cloth_fit", ("lida_cloth_fit", "cloth_fit", "cloth-fit")))
            return req_tools
        return []
    if step == 5:
        return [("rig-audit", ("rig-audit", "rig_audit"))]
    if step == 6:
        return [("lida_hand_rig", ("lida_hand_rig", "hand_rig", "hand-rig"))]
    if step == 8:
        if step8_sub == "8-2":
            tools = [("shape_key_sweep", ("shape_key_sweep", "shape-key-sweep"))]
            if "フェイシャルリグ" in str(plan.get("expression")):
                tools.append(("face_weights", ("face_weights", "face-weights")))
            return tools
        return [
            ("shape_key_sweep", ("shape_key_sweep", "shape-key-sweep")),
            ("eye-audit", ("eye-audit", "eye_audit")),
        ]
    return []


def _verify_required_audit_tools(required_tools, cleaned_ev, ev_docs):
    if not required_tools:
        return
    if not cleaned_ev:
        raise ValueError(
            "この工程の完了には必須監査ツールの audit_evidence が必要です: %s"
            % ", ".join(label for label, _ in required_tools)
        )
    haystacks = []
    for entry, doc in zip(cleaned_ev, ev_docs):
        parts = [
            str(entry.get("tool") or ""),
            str(doc.get("command") or ""),
            str(doc.get("tool") or ""),
        ]
        haystacks.append(" ".join(parts).lower())
    missing = []
    for label, tokens in required_tools:
        if label == "face_weights":
            if not any(doc.get("tool") in ("lida_face_weights", "face_weights")
                       and doc.get("status") == "ok" and doc.get("finding_count") == 0
                       and not doc.get("findings") and (doc.get("groups") or doc.get("measurements"))
                       for doc in ev_docs):
                missing.append(label)
            continue
        if not any(any(tok in h for tok in tokens) for h in haystacks):
            missing.append(label)
    if missing:
        raise ValueError("必須監査ツールの証跡が不足しています: %s" % ", ".join(missing))


def t_complete(a):
    req = load_req(a.get("id"))
    if req.get("status") in ("cancelled", "done"):
        raise ValueError("すでに %s の依頼は完了できません" % req["status"])
    plan = None
    plan_path = req.get("files", {}).get("plan")
    if plan_path and Path(plan_path).exists():
        try:
            loaded_plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
            if isinstance(loaded_plan, dict):
                plan = loaded_plan
        except Exception:  # noqa: BLE001
            plan = None
    cleaned_ev, ev_docs = [], []
    if a.get("audit_evidence") is not None:
        cleaned_ev, ev_docs = _validate_audit_evidence(a.get("audit_evidence"))
    _verify_required_audit_tools(_required_audit_tools_for_request(req, plan), cleaned_ev, ev_docs)
    if a.get("audit_evidence") is not None:
        req["audit_evidence"] = cleaned_ev
    if a.get("read_refs") is not None and isinstance(a.get("read_refs"), list):
        req["read_refs"] = [str(x).strip()[:400] for x in a.get("read_refs")[:50] if isinstance(x, str) and x.strip()]
    req["status"] = "done"
    add_message(req, a.get("summary") or "完了しました")
    save_req(req)
    out = {"ok": True}
    checked_idxs = a.get("checked_indices")
    check_all = bool(a.get("check_all", False))
    if check_all and not (req.get("results") or []):
        check_all = False
        out["warning"] = (
            "結果ファイル（add_result）が0件のため、check_all による自動一括チェックをスキップしました。"
            "成果物を添付するか checked_indices を明示してください。"
        )
    expected_len = None
    if isinstance(plan, dict):
        checklist = plan.get("step_checklist")
        if isinstance(checklist, list) and len(checklist) > 0:
            expected_len = len(checklist)
        step_num = req.get("step")
        sub_key = "step4_sub_check_indices" if step_num == 4 else "step8_sub_check_indices" if step_num == 8 else None
        if checked_idxs is None and check_all and sub_key:
            sub_idxs = plan.get(sub_key)
            if step_num == 4 and plan.get("step4_sub") == "4-4":
                sub_idxs = [9, 10]
            if isinstance(sub_idxs, list):
                valid_sub_idxs = [i for i in sub_idxs if isinstance(i, int) and not isinstance(i, bool)]
                if valid_sub_idxs:
                    checked_idxs = valid_sub_idxs
                    check_all = False
    if checked_idxs is not None or check_all or a.get("diag_updates"):
        out["project_updated"] = _apply_project_progress(
            step=req.get("step"),
            checked_indices=checked_idxs,
            check_all=check_all,
            diag_updates=a.get("diag_updates"),
            expected_len=expected_len,
        )
    return out


def t_fail(a):
    req = load_req(a.get("id"))
    if req.get("status") in ("cancelled", "done"):
        raise ValueError("すでに %s の依頼は失敗へ変更できません" % req["status"])
    req["status"] = "error"
    add_message(req, a.get("reason") or "できませんでした")
    save_req(req)
    return {"ok": True}


def S(props=None, required=None):
    return {"type": "object", "properties": props or {}, "required": required or []}


ID = {"id": {"type": "string", "description": "request id"}}
TOOLS = [
    ("get_workflow_guide", "Returns the workflow guide of 3D Chara Make Studio and the detected path to 3DCharaMakeSkills-Lida.", S(), t_guide),
    ("open_app", "Returns the address of 3D Chara Make Studio and opens it in a browser.", S({"open_browser": {"type": "boolean"}, "take_over": {"type": "boolean", "description": "Only on explicit user request to switch agents. Never retry automatically."}}), t_open),
    ("wait_for_request", "Receive one request sent from the app buttons (waits up to 50 s).", S({"timeout_seconds": {"type": "number"}}), t_wait),
    ("list_requests", "List requests, newest first.", S(), t_list),
    ("get_request", "Details of one request including plan.json and reference materials.", S(dict(ID, include_plan={"type": "boolean"}), ["id"]), t_get),
    ("report_progress", "Show one line of progress in the app (optionally set waiting_user=true when awaiting user reply).", S(dict(ID, message={"type": "string"}, waiting_user={"type": "boolean"}), ["id", "message"]), t_progress),
    ("request_user_confirmation", "Pause a request in waiting_user state to ask the user for confirmation or approval.", S(dict(ID, message={"type": "string"}), ["id", "message"]), t_confirm),
    ("add_result", "Attach a result file (image/video/model) to a request.", S(dict(ID, path={"type": "string"}, label={"type": "string"}), ["id", "path"]), t_result),
    ("report_credits", "Report Tripo credit balance and usage (optionally specify backend: infheart or mcp, or mcp_balance).", S(dict(ID, balance={"type": "number"}, mcp_balance={"type": "number"}, used={"type": "number"}, kind={"type": "string"}, count={"type": "integer"}, model={"type": "string"}, backend={"type": "string", "enum": ["infheart", "mcp"]})), t_credits),
    ("report_connection_status", "Report agent and TripoMCP connection health status to the app.", S({"agent_name": {"type": "string"}, "tripo_state": {"type": "string", "enum": ["ready", "error", "unknown"]}, "tripo_note": {"type": "string"}, "credits": {"type": "number"}}), t_connection),
    ("update_project_progress", "Update step checklist items and/or 8-point diagnostic board in project.json for real-time app sync.", S({"step": {"type": "integer"}, "checked_indices": {"type": "array", "items": {"type": "integer"}}, "check_all": {"type": "boolean"}, "diag_updates": {"type": "object"}}), t_update_progress),
    (
        "complete_request",
        "Mark a request as done with a concise summary (optionally record audit_evidence/read_refs and auto-update checklist and diagnostics).",
        S(
            dict(
                ID,
                summary={"type": "string"},
                checked_indices={"type": "array", "items": {"type": "integer"}},
                check_all={"type": "boolean"},
                diag_updates={"type": "object"},
                audit_evidence={
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "tool": {"type": "string"},
                            "exit_code": {"type": "integer"},
                            "report_path": {"type": "string"},
                        },
                        "required": ["tool", "exit_code", "report_path"],
                    },
                },
                read_refs={"type": "array", "items": {"type": "string"}},
            ),
            ["id"],
        ),
        t_complete,
    ),
    ("fail_request", "Close a request as failed with a reason.", S(dict(ID, reason={"type": "string"}), ["id", "reason"]), t_fail),
]


def run_mcp(port):
    global _MCP_AGENT
    Handler.port = port
    out = sys.stdout.buffer

    def send(obj):
        out.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
        out.flush()

    for raw in sys.stdin.buffer:
        line = raw.decode("utf-8", "replace").strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:  # noqa: BLE001
            continue
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if mid is None:
            continue
        try:
            if method == "initialize":
                _MCP_AGENT = _client_agent(params.get("clientInfo"))
                res = {
                    "protocolVersion": params.get("protocolVersion") or "2025-06-18",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "3d-chara-make-studio", "version": VERSION},
                    "instructions": INSTRUCTIONS,
                }
            elif method == "ping":
                res = {}
            elif method == "tools/list":
                res = {"tools": [{"name": n, "description": d, "inputSchema": s} for n, d, s, _ in TOOLS]}
            elif method == "tools/call":
                fn = {n: f for n, _, _, f in TOOLS}.get(params.get("name"))
                if not fn:
                    raise KeyError("unknown tool")
                try:
                    val = _call_agent_tool(fn, params.get("arguments") or {})
                    text = val if isinstance(val, str) else json.dumps(val, ensure_ascii=False, indent=2)
                    res = {"content": [{"type": "text", "text": text}]}
                except Exception as e:  # noqa: BLE001
                    res = {"content": [{"type": "text", "text": "error: %s" % e}], "isError": True}
            else:
                send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method not found"}})
                continue
            send({"jsonrpc": "2.0", "id": mid, "result": res})
        except Exception as e:  # noqa: BLE001
            send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": str(e)}})


def run_wait(timeout=0):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    end = time.time() + timeout if timeout > 0 else None
    try:
        while True:
            with _agent_lock():
                _authorize_agent(waiting=True)
                pend = _actionable_reqs()
                if pend:
                    print("3D Chara Make Studio: %d request(s) waiting (oldest first)" % len(pend))
                    for r in reversed(pend):
                        was_resumed = _is_resumed_waiting_pickup(r)
                        tag = " [RESUMED]" if was_resumed else ""
                        print("- id=%s step=%s type=%s%s \"%s\" chara=%s" % (r["id"], r.get("step"), r.get("type"), tag, r.get("title"), r.get("character_name") or "-"))
                        print("  folder: %s" % req_dir(r["id"]))
                    print("手順書（%s）と 3DCharaMakeSkills-Lida の該当章に従って進めてください。" % GUIDE_JA)
                    if _tripo_check_needed():
                        print("tripo_check_needed: true")
                    return 0
            if end and time.time() >= end:
                print("いまは依頼がありません。")
                if _tripo_check_needed():
                    print("tripo_check_needed: true")
                return 0
            time.sleep(2.0)
    finally:
        _clear_wait_hb()


def run_tool(args):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    name = args[0] if args else ""
    raw = args[1] if len(args) > 1 else "{}"
    if raw.startswith("@"):
        raw = Path(raw[1:]).read_text(encoding="utf-8-sig")
    a = json.loads(raw)
    for t in TOOLS:
        if t[0] == name:
            out = _call_agent_tool(t[3], a)
            print(out if isinstance(out, str) else json.dumps(out, ensure_ascii=False, indent=2))
            return 0
    print("unknown tool: %s (available: %s)" % (name, ", ".join(t[0] for t in TOOLS)))
    return 1


def main():
    global SESSION_WORKSPACE, HEALTH, WAIT_HB, TOKEN_FILE
    args = sys.argv[1:]
    explicit = None
    if "--workspace" in args:
        i = args.index("--workspace")
        explicit = args[i + 1]
        del args[i:i + 2]
    SESSION_WORKSPACE = _workspace.select_workspace(Path.cwd(), explicit)
    # A tab left open on a reused port must not write into a different project.
    TOKEN_FILE = DATA / (".bridge_token." + _http._workspace_id())
    HEALTH = SESSION_WORKSPACE / ".chara_studio" / "health.json"
    WAIT_HB = SESSION_WORKSPACE / ".chara_studio" / "wait_heartbeat.json"
    mode = args[0] if args else "serve"
    port = DEFAULT_PORT
    if "--port" in args:
        i = args.index("--port")
        port = int(args[i + 1])
        del args[i:i + 2]
    Handler.port = port
    DATA.mkdir(parents=True, exist_ok=True)
    if mode == "tool":
        return run_tool(args[1:])
    if mode == "infheart":
        with _agent_lock():
            _authorize_agent()
            return run_infheart(args[1:])
    if mode == "wait":
        return run_wait(float(args[args.index("--timeout") + 1]) if "--timeout" in args else 0)
    if mode == "mcp":
        return run_mcp(port)
    try:
        seeded = _workspace.seed_sample_models()
        if seeded:
            print("同梱の参照モデルを作業フォルダへ置きました: %s" % ", ".join(seeded))
    except OSError as e:
        log("参照モデルを作業フォルダへ置けませんでした: %s" % e)
    log("作業フォルダ:", workspace_root())
    if "--exact-port" in args:
        running = False
    else:
        port, running = _http.select_port(port)
    srv = None if running else start_http(port)
    url = "http://127.0.0.1:%d/" % port
    if not srv and not running and not _http.matches_workspace(port):
        log("ブリッジを起動できません:", url)
        return 1
    if "--open" in args:
        webbrowser.open(url)
    if not srv:
        return 0
    print("3D Chara Make Studio: %s" % url)
    print("この窓を閉じるとエージェント連携が止まります。")
    print("エージェントに「3Dキャラメイクスタジオを待ち受けて」と 1 回伝えてください。")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    return 0


# Bind split modules to this module instance so monkey-patching in tests works seamlessly.
_infheart.bind(sys.modules[__name__])
_workspace.bind(sys.modules[__name__])
_http.bind(sys.modules[__name__])

if __name__ == "__main__":
    try:
        sys.exit(main())
    except AgentBusy as exc:
        log(str(exc))
        sys.exit(3)
