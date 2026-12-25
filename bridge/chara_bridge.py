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

import bridge_face_review as _face  # noqa: E402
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
DATA_URL = re.compile(r"^data:(image/(?:png|jpeg|webp)|video/(?:mp4|webm));base64,")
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
            refs = sorted(
                f.name for f in mref.glob("*/*")
                if f.suffix.lower() in (".vrm", ".blend") and f.is_file()
                and not _workspace.is_mac_metadata(f.name) and not _workspace.is_mac_metadata(f.parent.name)
            ) if mref.is_dir() else []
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


def _reference_policy():
    raw = APP.read_text(encoding="utf-8").split("const REF_POLICY = ", 1)[1]
    return json.JSONDecoder().raw_decode(raw)[0]


def stage_references(refs, step, plan, legacy=False):
    """Share the standalone page's literal JSON policy. No fallback to all files."""
    plan = plan if isinstance(plan, dict) else {}
    stage = str(step)
    if step in (4, 8):
        stage = plan.get(f"step{step}_sub") or plan.get(f"step{step}Sub")
        if not isinstance(stage, str) or not stage.startswith(str(step) + "-"):
            return [], ""
    rules = _reference_policy()
    allowed = rules["roles"] + ["concept"]
    found, seen = [], set()
    for r in refs if isinstance(refs, list) else []:
        if not isinstance(r, dict) or r.get("role") not in allowed:
            continue
        if legacy and r.get("auto") and r["role"] == "目標・了承形":
            continue
        part = str(r.get("part", "全身"))
        part = {"表情": "表情シート", "小物・飾り": "小物"}.get(part, part)
        stages = r.get("stages", rules["parts"].get(part))
        if not isinstance(stages, list) or stage not in stages:
            continue
        path = r.get("path")
        if not isinstance(path, str) or not path or path in seen:
            continue
        seen.add(path)
        found.append(dict(role=r["role"], part=part[:80], label=str(r.get("label", ""))[:400], path=path))
    found.sort(key=lambda item: allowed.index(item["role"]))
    return found[:60], stage


UNDERWEAR_GUIDES = tuple("skills/lida-avatar-workflow/assets/underwear/" + name
                         for name in ("shape-set.jpeg", "shape-variants.jpeg"))


def with_underwear_guides(rows, stage, plan):
    if stage != "4-2" or not isinstance(plan, dict) or plan.get("underwearModeling") is not True:
        return rows
    guides = [dict(role="造形補助", part="衣装", label="下着の形状と画角 / " + Path(p).name,
                   path=str(ROOT / p)) for p in UNDERWEAR_GUIDES]
    reserved = set(UNDERWEAR_GUIDES) | {g["path"] for g in guides}
    return guides + [r for r in rows if r["path"] not in reserved]


def request_library(body, step, plan):
    lib = body.get("library")
    if isinstance(lib, dict) and lib.get("policy")==1:
        refs, stage = stage_references(lib.get("references"), step, plan)
        project = load_project().get("state") or {}
        if project.get("refPolicy")==1:
            allowed, _ = stage_references(project.get("refs"), step, plan)
            requested = {row["path"] for row in refs}
            refs = [row for row in allowed if row["path"] in requested]
    else:
        project = load_project().get("state") or {}
        if project.get("refPolicy")==1:
            refs, stage = stage_references(project.get("refs"), step, plan)
        elif isinstance(lib, dict):
            refs, stage = stage_references(lib.get("references"), step, plan, legacy=True)
        else:
            refs, stage = stage_references([], step, plan)
            if not with_underwear_guides(refs, stage, plan):
                return None
    refs = with_underwear_guides(refs, stage, plan)
    return {"references":refs, "stage":stage, "policy":1,
            "model_folders":(lib or {}).get("model_folders", []) if isinstance(lib, dict) else []}


def reference_text(text, library):
    if "【参照画像】" not in text or "【登録モデルフォルダ】" not in text.partition("【参照画像】")[2]:
        return text
    head, _, tail = text.partition("【参照画像】")
    rest = tail.partition("【登録モデルフォルダ】")[2]
    lines = ["- [{role} / {part}] {label} · {path}".format(**row) for row in library["references"]]
    return head+"【参照画像】 Step "+library["stage"]+" · この工程の資料のみ使用。検査用・問題箇所を完成目標にしない。旧版や候補で補完しない。外部送信は別途承認範囲内。\n"+("\n".join(lines) or "- なし")+"\n\n【登録モデルフォルダ】"+rest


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
        "text": str(body.get("text", ""))[:65536],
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

    lib = request_library(body, req["step"], plan)
    if lib is not None:
        req["text"] = reference_text(req["text"],lib)
        req["library"] = {
            "policy": 1, "stage":lib["stage"],
            "references":lib["references"],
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
        raise ValueError("PNG / JPEG / WebP / MP4 / WebM")
    ext = {mime:ext for ext,mime in {**IMG_EXT,**VID_EXT}.items()}[m.group(1)]
    data_bytes = base64.b64decode(data.split(",",1)[1],validate=True)
    sha1 = hashlib.sha1(data_bytes).hexdigest()
    rdir = refs_dir()
    rdir.mkdir(parents=True,exist_ok=True)
    name = "ref_"+sha1+ext
    dest = rdir/name
    if not dest.exists():
        dest.write_bytes(data_bytes)
    return {"name":name,"path":str(dest),"sha1":sha1}


def keep_result(body):
    base = (req_dir(body.get("id")) / "results").resolve()
    src = (base / Path(str(body.get("name", ""))).name).resolve()
    if src.parent != base or not src.is_file() or src.suffix.lower() not in (*IMG_EXT, *VID_EXT):
        raise ValueError("その結果はありません")
    name = "%s_%s" % (body.get("id"), src.name)
    rdir = refs_dir()
    rdir.mkdir(parents=True, exist_ok=True)
    if not (rdir / name).is_file():
        shutil.copyfile(src, rdir / name)
    return {"name": name, "path": str(rdir / name), "sha1": _workspace._file_sha1(rdir / name)}


def scan_path(body):
    """登録するパスがあるかと、中のファイルの数（種類ごと）。中身は読まない"""
    p = Path(str(body.get("path", "")))
    exts = tuple(IMG_EXT) if body.get("kind") == "ref" else ASSET_EXT
    if not p.exists():
        return {"exists": False}
    if p.is_file():
        return {"exists": True, "is_dir": False, "counts": {p.suffix.lower(): 1}}
    counts, seen = {}, 0
    for _, dirs, files in os.walk(p):
        dirs[:] = [d for d in dirs if not _workspace.is_mac_metadata(d)]
        for f in files:
            if _workspace.is_mac_metadata(f):
                continue
            e = os.path.splitext(f)[1].lower()
            if e in exts:
                counts[e] = counts.get(e, 0) + 1
            seen += 1
        if seen > 20000:
            break
    return {"exists": True, "is_dir": True, "counts": counts}


def pick_folder(_body=None):
    # Finder's native dialog works even when the Python installation omits Tk.
    if sys.platform == "darwin":
        script = (
            'try\n'
            'return POSIX path of (choose folder with prompt "モデル・素材フォルダを選択 / Choose a model folder")\n'
            'on error number -128\nreturn ""\nend try'
        )
        command = ["/usr/bin/osascript", "-e", script]
    else:
        command = [sys.executable, "-c", PICK_CODE]
    r = subprocess.run(command, capture_output=True, timeout=600)
    if r.returncode:
        raise RuntimeError("フォルダ選択を開けませんでした / Could not open the folder picker")
    return {"path": r.stdout.decode("utf-8", "replace").rstrip("\r\n")}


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
    if state.get("refPolicy") != 1 and (load_project().get("state") or {}).get("refPolicy")==1:
        raise ValueError("参照素材の管理形式が更新されました。ページを再読み込みしてください。")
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


def _apply_project_progress(step=None, checked_indices=None, check_all=False, diag_updates=None, expected_len=None, face_stage=None):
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
        if face_stage in _FACE_PHASES:
            for name in list(_FACE_PHASES)[list(_FACE_PHASES).index(face_stage)+1:]:
                for idx in _FACE_PHASES[name]:
                    if idx < len(cur):
                        cur[idx]=False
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
    plan = plan_data if isinstance(plan_data, dict) else {}
    if step == 8 and plan.get("cameraReview") and plan.get("step8_sub") in ("8-1B", "8-1C") and "camera-review.md" not in refs:
        refs.append("camera-review.md")
    if step == 9 or (step == 8 and plan.get("step8_sub") in ("8-1B", "8-1C")):
        refs.extend(("dental-build.md", "chin-ink.md"))
    elif step == 4 and plan.get("step4_sub") == "4-4":
        refs.append("chin-ink.md")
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
    "faceWorkflow",
    "cameraReview",
    "expression",
    "irisShape",
    "faceFormMode",
    "convexEye",
    "localSurfaceReview",
    "keepJawShape",
    "headLayers",
    "preserveLipProfile",
    "mouthTopology",
    "expressionStyle",
    "reviewViews",
    "toonBuild",
    "outlineReview",
    "toonBaseline",
    "ueToon",
    "winkStyle",
    "mouthRigMode",
    "mouthRigResolved",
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
    # Keep the original job on disk. Never reintroduce retired references on resume.
    if req.get("status") in ("pending","running","working","waiting_user"):
        current = load_project().get("state") or {}
        if current.get("refPolicy")==1:
            previous = req.get("library") or {}
            rows, stage = stage_references(current.get("refs"),req["step"],plan_data)
            if previous.get("policy")==1:
                paths = {r["path"] for r in previous.get("references",[])}
                rows = [r for r in rows if r["path"] in paths]
            rows = with_underwear_guides(rows, stage, plan_data)
            out["library"] = {**previous, "policy":1, "stage":stage, "references":rows}
            out["text"] = reference_text(out.get("text") or "",out["library"])
    out["reference_rule"] = "工程別の library.references のみ使用。採用形、動作、検査例を区別し、同角度・同時刻の計測値、差分と未確認点を報告。"
    ref_paths, unresolved_refs = resolve_skill_references(
        plan_data,
        out["skills"],
        step=req.get("step"),
        lang=req.get("lang") or "ja",
    )
    out["skill_reference_paths"] = ref_paths
    out["unresolved_skill_refs"] = unresolved_refs
    out["plan_summary"] = _extract_plan_summary(plan_data)
    video = _policies.expression_video_settings(int(req.get("step") or 1), plan_data)
    if video:
        out["plan_summary"]["expressionVideo"] = video
    out["skill_read_rule"] = (
        "工程着手前に必ず skill_reference_paths の実ファイル本文を読み直し、要約や過去メモだけで簡略化・逸脱しないこと。"
    )
    sub_id = (plan_data or {}).get("step8_sub")
    sections = _face.read_sections(ref_paths, req.get("step"), "8-1C" if sub_id == "8-1" else sub_id)
    if sections:
        out["skill_sections"] = sections
        out["skill_read_rule"] += "skill_sections にある資料は冒頭と示した行だけを読む。載っていない作業が出たら、その章を追加で読む。"
    retopo_repo = None
    if isinstance(plan_data, dict) and plan_data.get("retopoBake") is True:
        local_retopo = find_retopo_bake_repo()
        retopo_repo = {
            "url": RETOPO_BAKE_REPO_URL,
            "local_dir": str(local_retopo) if local_retopo else None,
        }
    policies = _policies.build_agent_policies(req, plan=plan_data, retopo_bake_repo=retopo_repo)
    policies = _face.apply_policies(req, plan_data, policies)
    if req.get("step") == 8 and req.get("type") != "cleanup":
        policies = _face.trim_repeated(policies, out.get("text"))
    out.update(policies)
    if with_plan and plan_data is not None:
        out["plan"] = plan_data
    return out


def t_guide(a):
    sk = detect_skills()
    header = "Detected 3DCharaMakeSkills-Lida: %s\n\n" % (sk["skill_md"] or "not found")
    body = GUIDE_JA.read_text(encoding="utf-8") if GUIDE_JA.is_file() else "guide not found: %s" % GUIDE_JA
    try:
        step = int((a or {}).get("step") or 0)
    except (TypeError, ValueError):
        step = 0
    if 1 <= step <= 10:
        header += "Step %d に必要な節だけを表示。全文は step を付けずに取得。\n\n" % step
        body = _face.guide_for_step(body, step, str(a.get("sub") or ""))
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
    if str(a.get("step")) == "5" and (a.get("check_all") or any(
            isinstance(i, (int, float)) and 7 <= i < 9 for i in (a.get("checked_indices") or []))):
        raise ValueError("Step 5 の動作検査は complete_request で証跡を提出してください")
    if str(a.get("step")) in ("4","8"):
        protected={4,5} if str(a["step"])=="4" else {1,5,6,10}
        if a.get("check_all") or protected.intersection(a.get("checked_indices") or []):
            raise ValueError("目と顎の必須検査は complete_request で証跡を提出してください")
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


def _inspect_audit_report_json(tool, report_path, *, deferred_eye=False, minimum=False):
    try:
        doc = json.loads(Path(report_path).read_text(encoding="utf-8-sig"))
    except Exception as exc:  # noqa: BLE001
        raise ValueError("監査レポート JSON の読み込みに失敗しました (%s): %s" % (tool, exc)) from exc
    if not isinstance(doc, dict):
        raise ValueError("監査レポート JSON がオブジェクトではありません (%s): %s" % (tool, report_path))

    wp = doc.get("with_problems")
    if wp is None and isinstance(doc.get("summary"), dict):
        wp = doc["summary"].get("with_problems")
    if minimum and _face.has_itemised_findings(doc):
        return doc  # check_reference_review asks for a fix or a recorded reason.
    if _is_positive_num(wp):
        pkeys = _extract_problem_keys(doc)
        detail = (" keys=%s" % ", ".join(pkeys)) if pkeys else ""
        raise ValueError("監査レポート %s に未解消の問題があります (with_problems=%s%s)" % (tool, wp, detail))

    fc = doc.get("finding_count")
    mech = doc.get("mechanical")
    mech_fc = mech.get("finding_count") if isinstance(mech, dict) else None
    if deferred_eye:
        # Only defer the two geometric heuristics. _check_eye_detail resolves
        # each raw finding against the same saved model and motion.
        issues = doc.get("findings")
        if not (doc.get("command") == "eye-audit" and doc.get("status") == "findings"
                and isinstance(issues,list) and issues and mech_fc == len(issues)
                and fc in (None, len(issues)) and not doc.get("warnings") and not mech.get("warnings")
                and all(isinstance(f,dict) and f.get("code") in ("eyelash_inverted_normals","highlight_behind_shadow")
                        for f in issues)):
            raise ValueError("eye-detail: 未解消の監査項目があります")
        return doc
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


def _validate_audit_evidence(raw, *, eye_review=False, minimum=False):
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
        deferred = not minimum and eye_review and tool in ("eye-audit","eye_audit") and ec == 2
        if ec != 0 and not deferred and not (minimum and ec == 2):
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
        doc = _inspect_audit_report_json(tool, rp, deferred_eye=deferred, minimum=minimum)
        if ec == 2 and not deferred and not _face.open_findings(doc):
            raise ValueError("監査 %s の指摘の内訳がありません (exit_code=2)" % tool)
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
    if _face.is_fix(step, plan):
        return []  # Scored by face_review.reference_review; the next full stage runs the audits.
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
        return [("rig-audit", ("rig-audit", "rig_audit")),
                ("rig-motion", ("rig-motion",)), ("rig-motion-review", ("rig-motion-review",))]
    if step == 6:
        return [("lida_hand_rig", ("lida_hand_rig", "hand_rig", "hand-rig"))]
    if step == 8:
        if step8_sub == "8-1A":
            return [("eye-audit", ("eye-audit","eye_audit"))]
        if step8_sub == "8-1B":
            return [("shape_key_sweep", ("shape_key_sweep","shape-key-sweep"))]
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


def _verify_required_audit_tools(required_tools, cleaned_ev, ev_docs, minimum=False):
    if not required_tools:
        return
    if not cleaned_ev:
        raise ValueError(
            "この工程の完了には必須監査ツールの audit_evidence が必要です: %s"
            % ", ".join(label for label, _ in required_tools)
        )
    if any(label == "rig-motion" for label, _ in required_tools):
        import bridge_rig_motion
        bridge_rig_motion.verify(cleaned_ev, ev_docs)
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
                       and (minimum or (doc.get("status") == "ok" and doc.get("finding_count") == 0
                                        and not doc.get("findings"))) and (doc.get("groups") or doc.get("measurements"))
                       for doc in ev_docs):
                missing.append(label)
            continue
        if not any(any(tok in h for tok in tokens) for h in haystacks):
            missing.append(label)
    if missing:
        raise ValueError("必須監査ツールの証跡が不足しています: %s" % ", ".join(missing))


def _check_outline_pair(req, plan):
    # Only newly generated 4-4 plans opt in. Compare the registered snapshots,
    # never the original paths, which may have been overwritten after upload.
    if (req.get("step") != 4 or not plan or plan.get("step4_sub") != "4-4"
            or plan.get("outlineReview") != "paired-images-v1"):
        return
    folder = req_dir(req["id"]) / "results"
    pairs = {}
    for item in req.get("results", ()):
        if item.get("kind") != "image":
            continue
        label = item.get("label", "").strip()
        tag, _, view = label.partition("]")
        if tag not in ("[outline-on", "[outline-off"):
            continue
        filename = item.get("name", "")
        if not filename or Path(filename).name != filename:
            continue
        path = folder / filename
        if not path.is_file() or path.is_symlink() or not path.stat().st_size:
            continue
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(65536), b""):
                digest.update(block)
        pair = pairs.setdefault(view.strip(), {})
        pair[tag] = digest.digest()
    if not any(len(set(pair.values())) == 2 for pair in pairs.values()):
        raise ValueError("4-4 requires distinct matched images / 同一画角の輪郭線あり・なしを別画像で登録してください "
                         "([outline-on] Front, [outline-off] Front)")


def _orbit_media(path):
    """Read the registered local video, never follow playlists or remote resources."""
    from fractions import Fraction
    try:
        run = subprocess.run([
            "ffprobe", "-v", "error", "-protocol_whitelist", "file",
            "-f", "mov" if path.suffix.lower()==".mp4" else "matroska",
            "-select_streams", "v:0", "-count_frames", "-show_entries",
            "stream=avg_frame_rate,nb_read_frames,width,height", "-of", "json", str(path)
        ], capture_output=True, check=True, timeout=90)
        st = json.loads(run.stdout)["streams"][0]
        return int(st["nb_read_frames"]),float(Fraction(st["avg_frame_rate"])),st["width"],st["height"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError, ZeroDivisionError, TypeError) as exc:
        raise ValueError("eye-orbit: ffprobe で回転動画を確認できません。PATH と動画を確認してください") from exc


def _check_camera_review(plan, doc):
    """Separate the optional full-face layer from mandatory eye-orbit tests."""
    import math
    mode = _policies.camera_review_mode(plan)
    if not mode:
        return

    def need(ok, field):
        if not ok:
            raise ValueError("face_review.camera_review: " + field)

    def note(value):
        return isinstance(value, str) and bool(value.strip())

    def mm(value):
        return type(value) in (float, int) and 0 <= value < math.inf

    review = doc.get("camera_review")
    need(isinstance(review, dict) and review.get("mode") == mode, "mode " + mode)
    need(review.get("model_sha256") == doc["model_sha256"], "model_sha256")
    need(note(review.get("review")), "review")
    if mode == "inspect":
        return
    need(review.get("base_checked") is True, "画角補正OFFの基本形")
    if mode == "baseline":
        rows = review.get("cheeks")
        need(isinstance(rows, list) and len(rows) == 5, "cheeks")
        for pct, row in zip(range(0, 101, 25), rows):
            need(isinstance(row, list) and len(row) == 3 and type(row[0]) is int
                 and row[0] == pct and all(mm(v) for v in row[1:]), "cheeks [%, L mm, R mm]")
        return

    need(review.get("decision") in (("apply", "base") if mode == "compare" else (mode,)), "decision")
    need(review.get("applied") is (mode == "apply"), "applied")
    for part in ("eyes", "cheeks", "nose", "mouth", "jaw", "transitions"):
        need(note(review.get(part)), part)
    if mode == "base":
        return
    need(review.get("matched") is True, "OFF/ON")
    need(review.get("reopened") is True, "再読込")
    orbit = doc["eye_orbit"]
    rows = review.get("samples")
    need(isinstance(rows, list) and len(rows) == len(orbit["samples"]), "samples")
    # Rows are indexed by the same frames as the already validated eye orbit.
    for i, row in enumerate(rows):
        need(isinstance(row, list) and len(row) == 6 and type(row[0]) is int
             and row[0] == i and all(mm(v) for v in row[1:]), "frame, eyes, cheeks, nose, mouth, jaw")
    paired = list(zip(orbit["samples"], rows))
    need(any(abs(a[0]) <= 3 and abs(a[1]) <= 3 and max(r[1:]) <= .001
             for a, r in paired), "水平正面で解除")
    for sign in (-1, 1):
        need(any(30 <= sign*a[0] <= 60 and max(r[1:]) > .001 for a, r in paired),
             "左右斜めで追加補正の実変位が必要です")


def _check_eye_orbit(req, plan, doc, folder, checksum):
    import math
    def need(ok, msg):
        if not ok:
            raise ValueError("eye-orbit: "+msg)
    def num(v):
        return type(v) in (float,int) and math.isfinite(v)
    orbit=doc.get("eye_orbit")
    need(isinstance(orbit,dict),"連続回転動画と画角変形の記録が必要です")
    need(orbit.get("model_sha256")==doc["model_sha256"],"保存版の不一致")
    need(orbit.get("matched") is True and orbit.get("reviewed") is True and
         isinstance(orbit.get("review"),str) and orbit["review"].strip(),"同期比較・再生所見が必要です")
    rows=orbit.get("samples")
    fps=orbit.get("fps")
    need(num(fps) and fps>0 and isinstance(rows,list) and len(rows)>=9,"全コマの記録が必要です")
    need(all(isinstance(r,list) and len(r)==5 and all(num(v) for v in r)
             and abs(r[0])<=180 and abs(r[1])<=90 and 0<=r[2]<=1 and r[3]>=0 and 0<=r[4]<=0.001
             for r in rows),"角度・閉眼率・変位・髪への漏れを確認してください")
    need(all(any(abs(r[0]-a)<=3 for r in rows) for a in (-90,-45,0,45,90))
         and min(r[1] for r in rows)<=-10 and max(r[1] for r in rows)>=10,
         "左右の真横、斜め、正面通過、あおり、俯瞰が必要です")
    need(all(abs(x[0]-y[0])<=6 and abs(x[1]-y[1])<=6 for x,y in zip(rows,rows[1:])),
         "カメラの跳びがあります")
    need(sum(abs(r[0])<5 for r in rows)<len(rows)/4 and
         all(abs(r[0])>=5 or max(abs(r[0]-q[0]) for q in rows[i:i+max(2,round(fps*.4))])>.1
             for i,r in enumerate(rows[:-max(1,round(fps*.4))])),
         "正面は通過のみ。固定区間を除いてください")
    rest=_policies.resolve_mouth_mode(plan) in ("neutral","preserve")
    if not rest:
        need(all(any(test(r[2]) and abs(r[0])>=25 for r in rows) for test in
                 (lambda v:v<=.05,lambda v:.25<=v<=.75,lambda v:v>=.95)),
             "回転中の開眼、半目、閉眼が必要です")
        need(all(any(sign*r[0]>=40 and r[3]>.001 for r in rows) for sign in (-1,1)),
             "左右の画角変形の実測が必要です。カメラ移動だけでは完了できません")
        need(any(abs(r[0])<=3 and abs(r[1])<=3 and r[3]<=.001 for r in rows),
             "正面で補正が解除されることを確認してください")
    hashes=orbit.get("videos")
    need(isinstance(hashes,dict),"動画のSHA256がありません")
    seen={(doc.get("eye_base") or {}).get("video_sha256")}
    for label in ("[eye-orbit]","[eye-orbit-hair]"):
        entries=[it for it in req.get("results",[]) if it.get("kind")=="video" and it.get("label")==label]
        need(entries,label+" 動画を登録してください")
        name=entries[-1].get("name","")
        need(isinstance(name,str) and name and Path(name).name==name,label+" 動画名が不正です")
        path=folder/name
        need(path.suffix.lower() in VID_EXT and not path.is_symlink() and path.is_file(),label+" 動画がありません")
        h=checksum(path)
        need(h==hashes.get(label) and h not in seen,label+" 動画の差替・重複")
        seen.add(h)
        frames,rate,width,height=_orbit_media(path)
        need(frames==len(rows) and abs(rate-fps)<.01 and width>0 and height>0,label+" 記録と動画の尺・fpsが違います")


def _check_eye_detail(req, plan, doc, docs, folder, checksum):
    """Match the dynamic eyelid review to the source, orbit and unedited eye-audit."""
    import math
    def need(ok, reason):
        if not ok:
            raise ValueError("eye-detail: " + reason)
    def count(n):
        return type(n) is int and n >= 0
    def text(v):
        return isinstance(v, str) and bool(v.strip())
    def array(v):
        return isinstance(v, list) and all(isinstance(x, dict) for x in v)
    x = doc.get("eye_detail")
    orbit = doc["eye_orbit"]
    rows = orbit["samples"]
    need(isinstance(x, dict) and x.get("model_sha256") == doc["model_sha256"]
         and x.get("stage") == plan["step8_sub"], "同じ工程と保存版で eye_detail を提出してください")
    need(all(x.get(k) is True for k in ("synced", "hair_off", "lashes_off_id", "lid_wall_id",
                                       "line_reviewed", "colors_checked")), "表示条件・原画照合・コマ送りの確認が必要です")
    videos = [r for r in req.get("results", []) if r.get("kind") == "video" and r.get("label") == "[eye-lids]"]
    name = videos[-1].get("name") if videos else None
    need(text(name) and Path(name).name == name, "[eye-lids] 通常表示と上下瞼・内壁の色分け動画が必要です")
    path = folder / name
    need(path.suffix.lower() in VID_EXT and path.is_file() and not path.is_symlink(), "[eye-lids] 動画がありません")
    digest = checksum(path)
    need(digest == x.get("video_sha256") and digest not in orbit["videos"].values()
         and digest != doc["eye_base"].get("video_sha256"), "[eye-lids] 動画の重複または差替")
    frames, fps, width, height = _orbit_media(path)
    need(frames == len(rows) and abs(fps-orbit["fps"]) < .01 and min(width,height)>0,
         "[eye-lids] 回転動画とコマ数・fpsが異なります")
    audits = [d for d in docs if d.get("command") == "eye-audit"]
    need(len(audits) == 1, "標準 eye-audit の原本が1件必要です")
    audit = audits[0]
    need(isinstance(audit.get("input"),dict) and audit["input"].get("sha256") == doc["model_sha256"]
         and audit.get("schema") == "lida.model-tools.report.v1", "eye-audit の版が一致しません")
    findings = audit.get("findings")
    mech = audit.get("mechanical")
    need(array(findings) and isinstance(mech,dict) and count(mech.get("finding_count"))
         and mech["finding_count"] == len(findings) and audit.get("status")==("findings" if findings else "ok"),
         "eye-audit の状態と件数が一致しません")
    for key in ("eye_issues","eyelash_issues","material_and_layer_issues"):
        need(array(audit.get(key)), "未検査 " + key)
    need(audit["eye_issues"] + audit["eyelash_issues"] + audit["material_and_layer_issues"] == findings,
         "eye-audit の内訳を確認してください")
    lashes = audit.get("eyelashes")
    eyes = audit.get("eyes")
    white, glint = audit.get("eye_materials"), audit.get("highlight_materials")
    need(isinstance(lashes,dict) and isinstance(eyes,dict) and array(white) and array(glint),
         "最新の eye-audit で白目・睫毛・光点を測定してください")
    sides = x.get("sides")
    need(isinstance(sides,dict) and all(isinstance(sides.get(k),dict) for k in ("L","R")), "左右の記録が必要です")
    neutral = _policies.resolve_mouth_mode(plan) in ("neutral","preserve")
    allowed = set()
    passed = _face.accepted(doc) if _face.scored(req.get("step"), plan) else {}
    for side in ("L","R"):
        a = sides[side]
        waived = "eye_detail "+side in passed
        hint = "（見えないなら minimum.accepted に eye_detail %s を記録）" % side
        for field in ("eye","sclera","lash","glint","line_review","depth_review","normal_review"):
            need(text(a.get(field)), side+" 記録不足 "+field)
        need(a["eye"] in eyes and any(m.get("object")==a["eye"] and m.get("material")==a["sclera"]
             and m.get("has_image_texture") is True for m in white), side+" 白目画像の出力接続が必要です")
        need(any(m.get("object")==a["glint"] and m.get("alpha_linked") is True for m in glint)
             and a.get("mask_verified") is True, side+" 光点の透明度マスクを確認してください")
        normal = lashes.get(a["lash"])
        need(isinstance(normal,dict) and count(normal.get("face_count")) and normal["face_count"]>0
             and all(count(normal.get(k)) and (waived or normal[k]==0) for k in ("inward_faces","backward_faces","degenerate_faces"))
             and count(normal.get("downward_faces")) and normal["downward_faces"]<=normal["face_count"],
             side+" 睫毛の下向き傾斜と内向き・裏返りを分離してください")
        need(count(a.get("line_defects")) and (waived or a["line_defects"]==0), side+" 瞼の線のがたつき・はみ出しが残っています"+hint)
        gap = a.get("min_shadow_gap_mm")
        need(type(gap) in (int,float) and math.isfinite(gap) and (waived or gap>0) and count(a.get("paired_rays"))
             and a["paired_rays"]>0, side+" 光点と影の同一視線上の前後関係を確認してください")
        seq = a.get("frames")
        need(isinstance(seq,list) and len(seq)==frames, side+" 全コマの交差検査が必要です")
        for i, r in enumerate(seq):
            need(isinstance(r,list) and len(r)==9 and count(r[0]) and r[0]==i
                 and type(r[1]) in (float,int) and 0<=r[1]<=1 and all(count(v) for v in r[2:]),
                 f"{side} F{i} 記録形式・順番")
            need(waived or (not any(r[2:6]) and r[7]==0 and (r[1]<1 or r[8]==0)),
                 f"{side} F{i} 交差・色漏れ・法線異常・光点の遮蔽を修正してください"+hint)
        need(any(r[6]>0 for r in seq) and any(r[1]<=.05 and r[8]>0 for r in seq),
             side+" 開眼時に光点と色分けの検出を確認してください")
        if normal["downward_faces"]>0:
            allowed.add(("eyelash_inverted_normals",a["lash"]))
        allowed.add(("highlight_behind_shadow",a["glint"]))
    for field in ("eye","lash","glint"):
        need(sides["L"][field]!=sides["R"][field], "左右を別々に測定してください "+field)
    pairs = [(l[1],r[1]) for l,r in zip(sides["L"]["frames"],sides["R"]["frames"])]
    need(all(abs(max(pair)-sample[2])<=.0001 for pair,sample in zip(pairs,rows)), "閉眼率が回転記録と不一致です")
    if not neutral:
        need(all(any(l==a and r==b for l,r in pairs) for a,b in ((1,1),(1,0),(0,1)))
             and all(any(.25<=pair[j]<=.75 for pair in pairs) for j in (0,1)),
             "両目の半目・完全閉眼と左右ウインクを確認してください")
    for issue in findings:
        key = (issue.get("code"), issue.get("object"))
        if _face.open_findings({"findings":[issue]})[0] in passed:
            continue
        need(all(text(v) for v in key) and key in allowed, "未解決の警告 "+str(key))
        if key[0]=="eyelash_inverted_normals":
            need(issue.get("inverted_faces")==lashes[key[1]]["downward_faces"], "下向き以外の睫毛の異常があります")
        allowed.remove(key)


def _eye_shape(docs):
    """Hash of the rest eyes, sockets and surrounding face, from the raw eye-audit."""
    for d in docs:
        shape = d.get("eye_shape") if d.get("command") == "eye-audit" else None
        if isinstance(shape, dict) and re.fullmatch("[a-f0-9]{64}", str(shape.get("sha256"))):
            return shape["sha256"]
    return None


def _latest_face(key, value=None):
    rows = [r for r in all_reqs() if r.get("status") == "done" and r.get(key)
            and (value is None or r[key] == value)]
    return max(rows, key=lambda r: r.get("face_finished", 0), default={})


def _check_eye_base_reuse(base, docs):
    source = _latest_face("face_stage", "8-1A")
    if not (source and base.get("reuse") == source["id"] and source.get("eye_base_verified") is True):
        raise ValueError("face_review: [eye-base] 最新の 8-1A の依頼IDを reuse に指定してください")
    shape = _eye_shape(docs)
    if not shape or shape != source.get("eye_shape"):
        raise ValueError("face_review: [eye-base] 8-1A から目の形が変わったか、照合できません。段差の動画を作り直してください")


def _check_facial_review(req, plan, docs):
    import math
    step = req.get("step")
    plan = plan or {}
    if req.get("type") == "cleanup":
        return
    if step != 8 and not (step == 4 and plan.get("step4_sub") == "4-2"):
        return
    def verify(ok, reason):
        if not ok:
            raise ValueError("face_review: " + reason)
    def text_ok(s):
        return isinstance(s, str) and bool(s.strip())
    def numeric(v):
        return type(v) in (int, float) and math.isfinite(v)
    reports = [d for d in docs if d.get("tool") == "face_review"]
    verify(len(reports) == 1, "同一保存版の目と顎の検収報告が必要です")
    doc = reports[0]
    verify(doc.get("status") == "ok" and doc.get("finding_count") == 0 and not doc.get("findings"), "未解決箇所があります")
    digest = doc.get("model_sha256")
    verify(isinstance(digest,str) and re.fullmatch("[a-f0-9]{64}",digest), "model_sha256")
    def checksum(path):
        h = hashlib.sha256()
        with path.open("rb") as f:
            for block in iter(lambda: f.read(1048576), b""):
                h.update(block)
        return h.hexdigest()
    folder = req_dir(req["id"]) / "results"
    photos = {}
    model = False
    for item in req.get("results", []):
        if item.get("label") == "[face-source]" and item.get("kind") == "file":
            src = Path(item.get("path",""))
            if src.suffix.lower() == ".blend" and src.is_file() and not src.is_symlink() and checksum(src) == digest:
                model = True
        if item.get("kind") != "image":
            continue
        name = item.get("name","")
        if not name or Path(name).name != name:
            continue
        path = folder / name
        if path.is_file() and not path.is_symlink() and path.suffix.lower()==".png":
            with path.open("rb") as f:
                header = f.read(24)
            if header[:8] == bytes.fromhex("89504e470d0a1a0a") and header[12:16]==b"IHDR":
                photos[item["label"]] = (checksum(path),header[16:24])
    verify(model, "登録した [face-source] .blend の版が異なります")
    for d in docs:
        source = d.get("input")
        if isinstance(source,dict) and source.get("sha256"):
            verify(source["sha256"].lower()==digest, "監査対象の版が異なります")
    if step == 8 and not _face.review_only(plan):
        _face.check_reference_review(req, plan, doc, folder, workspace_root(), checksum, docs)
    if _face.is_fix(step, plan):
        return
    images = doc.get("images")
    verify(isinstance(images,dict) and text_ok(doc.get("reference")), "原画と画像の照合が必要です")
    used=set()
    def photo(key):
        actual = photos.get(key)
        verify(actual and actual[0]==images.get(key) and actual[0] not in used, key+" 未登録・差替・重複")
        used.add(actual[0])
        return actual[1]
    stage=plan.get("step8_sub")
    views=doc.get("eyes")
    if step==4 or stage!="8-1B":
        for view in ("front","L45","R45","L90","R90"):
            verify(isinstance(views,dict) and text_ok(views.get(view)), view+" 目の造形の所見がありません")
            verify(photo("[hair-off] "+view)==photo("[hair-on] "+view), view+" 比較画像の寸法が違います")
        verify(doc.get("eyes_checked") is True, "髪なしと髪ありの目視確認が必要です")
    if step==4 or stage in ("8-1A","8-1C"):
        base=doc.get("eye_base")
        reuse=isinstance(base,dict) and "reuse" in base
        if reuse:
            verify(step==8 and stage=="8-1C", "[eye-base] 前の結果は 8-1C でのみ使えます")
            _check_eye_base_reuse(base,docs)
    if (step==4 or stage in ("8-1A","8-1C")) and not reuse:
        verify(isinstance(base,dict) and base.get("model_sha256")==digest, "[eye-base] 補正前の保存版を確認してください")
        verify(all(base.get(k) is True for k in ("view_disabled","hair_off","clay","wall_id","step_free"))
               and all(text_ok(base.get(k)) for k in ("L90","R90")),
               "[eye-base] 画角補正前にクレイと内壁の色分けで左右の段差を解消してください")
        angles=base.get("yaw")
        verify(isinstance(angles,list) and angles and all(numeric(a) and abs(a)<=180 for a in angles)
               and all(any(abs(a-target)<=3 for a in angles) for target in (-90,-45,0,45,90))
               and all(abs(a-b)<=6 for a,b in zip(angles,angles[1:]))
               and sum(abs(a)<5 for a in angles)<len(angles)/4,"[eye-base] 左右の横顔を結ぶ連続回転が必要です")
        files=[it.get("name") for it in req.get("results",[]) if it.get("kind")=="video" and it.get("label")=="[eye-base]"]
        verify(files and text_ok(files[-1]) and Path(files[-1]).name==files[-1],"[eye-base] 回転動画がありません")
        clip=folder/files[-1]
        verify(clip.suffix.lower() in VID_EXT and not clip.is_symlink() and clip.is_file()
               and checksum(clip)==base.get("video_sha256"),"[eye-base] 動画の差替・欠落")
        frames,rate,width,height=_orbit_media(clip)
        verify(frames==len(angles) and min(rate,width,height)>0,"[eye-base] 動画と角度の記録が一致しません")
    if step==8 and stage in ("8-1A","8-1C"):
        _check_eye_orbit(req,plan,doc,folder,checksum)
        _check_eye_detail(req,plan,doc,docs,folder,checksum)
    if step == 8 and stage in ("8-1B","8-1C"):
        _check_camera_review(plan,doc)
    if stage=="8-1A":
        return
    if step!=8 or _policies.resolve_mouth_mode(plan) in ("neutral","preserve"):
        return
    if stage=="8-1C":
        photo("[combined] smile-blink")
        combo=doc.get("combined")
        verify(isinstance(combo,dict) and text_ok(combo.get("review")), "統合表情の記録が必要です")
        for name in ("aa+blink","ih+blinkLeft","ou+blink","ee+blinkRight","oh+blink","happy+blink"):
            sample=combo.get(name)
            verify(isinstance(sample,dict) and type(sample.get("samples")) is int and sample["samples"]>=5
                   and all(type(sample.get(k)) is int and (sample[k]==0 or "combined "+name in _face.accepted(doc))
                           for k in ("folds","collapsed")), name+" 中間変形の再検査が必要です（見えないなら minimum.accepted に combined "+name+" を記録）")
        for field in ("overlap_mm","residual_gap_mm"):
            verify(numeric(combo.get(field)) and 0<=combo[field]<=0.05,"笑顔と閉眼の重ね合わせを確認してください")
    photo("[jaw] profile")
    verify(text_ok(doc.get("jaw_bone")) and text_ok(doc.get("jaw_review")), "顎ボーンと目視結果が必要です")
    fields=("deg","upper_mm","lower_mm","chin_mm","gap_mm","follow_error_mm")
    for mode in ("bone","corrective","combined"):
        rows=(doc.get("jaw") or {}).get(mode)
        verify(isinstance(rows,list) and len(rows)==9, mode+" 往復9点が必要です")
        for t,r in zip((0,25,50,75,100,75,50,25,0),rows):
            verify(isinstance(r,dict) and r.get("pct")==t and all(numeric(r.get(k)) and r[k]>=0 for k in fields), mode+" 測定不備")
            verify(r["upper_mm"]<=0.05 and r["follow_error_mm"]<=0.1, mode+" 上歯固定・下歯追従を確認")
            if not t:
                verify(max(r[k] for k in fields)<=0.05, mode+" ゼロに戻りません")
            elif mode=="corrective":
                verify(max(r["deg"],r["lower_mm"],r["chin_mm"])<=0.1, "補正に顎の二重変形")
            else:
                verify(min(r["deg"],r["chin_mm"],r["lower_mm"],r["gap_mm"])>0.01, mode+" 顎骨で開口していません")
        if mode!="corrective":
            verify(all(rows[i]["deg"]<rows[i+1]["deg"] for i in range(4)), mode+" 回転角")
            for i in range(4):
                verify(all(abs(rows[i][k]-rows[8-i][k])<=0.05 for k in fields), mode+" 復路差")
    for a,b in zip(doc["jaw"]["bone"],doc["jaw"]["combined"]):
        verify(max(abs(a[k]-b[k]) for k in ("deg","chin_mm","lower_mm"))<=0.1, "合成で顎と下歯が二重に動いています")
    checks = doc.get("poses")
    for name in ("aa","ih","ou","ee","oh","happy"):
        row=checks.get(name) if isinstance(checks,dict) else None
        verify(isinstance(row,dict) and all(numeric(row.get(k)) and 0<=row[k]<=0.1 for k in ("upper_mm","follow_error_mm","reset_mm")) and row["upper_mm"]<=0.05 and numeric(row.get("deg")) and row["deg"]>0, name+" 顎・歯の測定が必要です")



_FACE_PHASES = {"8-1A":[0,1], "8-1B":[3,4,6], "8-1C":[2,5], "8-2":[7,8,9,10]}


def _face_sequence(req,plan,docs):
    stage=(plan or {}).get("step8_sub")
    if req.get("step")!=8 or stage not in _FACE_PHASES or req.get("type")=="cleanup":
        return
    if _face.is_fix(8,plan):
        req.update(face_fix=stage,face_finished=time.time())
        return
    fixed=_latest_face("face_fix")
    if stage=="8-2" and fixed and fixed["face_fix"]!="8-2":
        whole=_latest_face("face_stage","8-1C")
        if whole and whole.get("face_finished",0)<fixed["face_finished"]:
            raise ValueError("部分修正のあとに 8-1C で全体を検査してください")
    prior=[r for r in all_reqs() if r.get("status")=="done" and r.get("face_stage") in _FACE_PHASES]
    last=max(prior,key=lambda r:r.get("face_finished",0),default={})
    order=list(_FACE_PHASES)
    # A fresh review invalidates older downstream checks. Historical 8-2 projects
    # retain their stand-alone extension path until a split review is started.
    if stage!="8-1A" and (stage!="8-2" or prior or (plan or {}).get("faceWorkflow")=="split-v1"):
        if not last or order.index(last["face_stage"])+1 < order.index(stage):
            raise ValueError("先に "+order[order.index(stage)-1]+" の検収が必要です")
    doc=next(d for d in docs if d.get("tool")=="face_review")
    if stage in ("8-1A","8-1C"):
        req["eye_base_verified"]=True
        req["eye_orbit_verified"]=True
        req["eye_detail_verified"]=True
        req["eye_shape"]=_eye_shape(docs)
    latest_eye = max((r for r in prior if r.get("face_stage")=="8-1A"),
                     key=lambda r:r.get("face_finished",0), default={})
    if stage in ("8-1B","8-1C") and not all(latest_eye.get(k) is True for k in
            ("eye_base_verified","eye_orbit_verified","eye_detail_verified")):
        raise ValueError("先に 8-1A の連続回転動画で目頭・画角変形・閉眼の再検査を完了してください")
    if _policies.camera_review_mode(plan):
        req["camera_review"] = {k: v for k, v in doc["camera_review"].items()
                                if k in ("mode", "decision", "applied", "review")}
    req.update(face_stage=stage,face_finished=time.time(),face_model=doc["model_sha256"])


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
    _check_outline_pair(req, plan)
    cleaned_ev, ev_docs = [], []
    minimum = _face.scored(req.get("step"), plan, req.get("type")) and not _face.is_fix(req.get("step"), plan)
    if a.get("audit_evidence") is not None:
        detail = (req.get("step")==8 and req.get("type")!="cleanup"
                  and (plan or {}).get("step8_sub") in ("8-1A","8-1C"))
        cleaned_ev, ev_docs = _validate_audit_evidence(a.get("audit_evidence"), eye_review=detail, minimum=minimum)
    _verify_required_audit_tools(_required_audit_tools_for_request(req, plan), cleaned_ev, ev_docs, minimum)
    _check_facial_review(req, plan, ev_docs)
    _face_sequence(req,plan,ev_docs)
    if a.get("audit_evidence") is not None:
        req["audit_evidence"] = cleaned_ev
    if a.get("read_refs") is not None and isinstance(a.get("read_refs"), list):
        req["read_refs"] = [str(x).strip()[:400] for x in a.get("read_refs")[:50] if isinstance(x, str) and x.strip()]
    req["status"] = "done"
    add_message(req, a.get("summary") or "完了しました")
    save_req(req)
    out = {"ok": True}
    remaining = [n for d in ev_docs if minimum and d.get("tool") == "face_review" for n in _face.accepted(d)]
    if remaining:
        req["accepted_findings"] = remaining
        save_req(req)
        out["accepted_findings"] = remaining
        out["note"] = "見えない指摘として残した項目です。完了報告に件数と内容を書いてください。"
    checked_idxs = a.get("checked_indices")
    if req.get("face_stage") in _FACE_PHASES:
        checked_idxs=_FACE_PHASES[req["face_stage"]]
        a=dict(a,check_all=False)
    elif req.get("face_fix"):
        checked_idxs=None
        a=dict(a,check_all=False)
        out["note"]="部分修正のため、工程のチェックは更新していません。"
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
            face_stage=req.get("face_stage"),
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
    ("get_workflow_guide", "Returns the workflow guide of 3D Chara Make Studio and the detected path to 3DCharaMakeSkills-Lida. Pass step (1-10) and sub (e.g. 8-1A) to get only the sections that step needs.", S({"step": {"type": "integer"}, "sub": {"type": "string"}}), t_guide),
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
