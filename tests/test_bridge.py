"""Unit tests for 3D Chara Make Studio bridge (Python standard library only)."""

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRIDGE_DIR = ROOT / "bridge"
if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))

import chara_bridge  # noqa: E402

# Minimal valid 1x1 transparent PNG
PNG_1X1_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)
PNG_1X1_BYTES = base64.b64decode(PNG_1X1_B64)
PNG_1X1_DATA_URL = "data:image/png;base64," + PNG_1X1_B64


def reference_review_fixture(req, sub, before=None):
    """Independent scores with one registered comparison sheet."""
    import hashlib
    import bridge_face_review
    folder = chara_bridge.req_dir(req["id"])
    ref = folder / "reference.png"
    ref.write_bytes(b"art")
    files = {}
    for label in ("[compare] sheet", "[kept] face"):
        path = folder / "sheet.png"
        path.write_bytes(label.encode())
        files[label] = hashlib.sha256(path.read_bytes()).hexdigest()
        chara_bridge.t_result({"id": req["id"], "path": str(path), "label": label})
    names = bridge_face_review.MINIMUM_ITEMS.get(sub, bridge_face_review.MINIMUM_ITEMS["8-1C"])
    return dict(fixer="main", reviewer="reviewer-1", references=[str(ref)], files=files,
                items={k: dict(angles={a: 96 for a in bridge_face_review.ANGLES}, before=before, reason="matched",
                               compare=["[compare] sheet"]) for k in bridge_face_review.SCORED},
                minimum=dict({k: "no visible breakage" for k in names}, accepted=[]),
                kept=dict(review="unchanged", compare=["[kept] face"]))


class _IsolatedDataMixin:
    def face_fixture(self, req):
        import hashlib,struct,zlib
        folder = chara_bridge.req_dir(req["id"])
        src=folder/"fixture.blend"
        src.write_bytes(b"test-snapshot")
        chara_bridge.t_result({"id":req["id"],"path":str(src),"label":"[face-source]"})
        d=dict(tool="face_review",status="ok",finding_count=0,model_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),images={},eyes_checked=True,reference="art",eyes={})
        tmp=folder/"clay.mp4"
        tmp.write_bytes(b"socket")
        chara_bridge.t_result({"id":req["id"],"path":str(tmp),"label":"[eye-base]"})
        d["eye_base"]=dict(model_sha256=d["model_sha256"],video_sha256=hashlib.sha256(tmp.read_bytes()).hexdigest(),
            view_disabled=True,hair_off=True,clay=True,wall_id=True,step_free=True,L90="smooth left",R90="smooth right",yaw=list(range(-90,91,5)))
        def chunk(k,b):
            return struct.pack(">I",len(b))+k+b+struct.pack(">I",zlib.crc32(k+b))
        for v in ("front","L45","R45","L90","R90","profile"):
            d["eyes"][v]="checked contours"
            for label in (["[jaw] profile","[combined] smile-blink"] if v=="profile" else ["[hair-on] "+v,"[hair-off] "+v]):
                path=folder/"fixture.png"
                data=bytes.fromhex("89504e470d0a1a0a")+chunk(b"IHDR",struct.pack(">IIBBBBB",1,1,8,0,0,0,0))+chunk(b"IDAT",zlib.compress(bytes([0,len(d["images"])])))+chunk(b"IEND",b"")
                path.write_bytes(data)
                d["images"][label]=hashlib.sha256(data).hexdigest()
                chara_bridge.t_result({"id":req["id"],"path":str(path),"label":label})
        d.update(jaw_bone="Jaw",jaw_review="checked",jaw={},poses={k:dict(upper_mm=0,follow_error_mm=0,reset_mm=0,deg=4) for k in ["aa","ih","ou","ee","oh","happy"]})
        for key in ["bone","corrective","combined"]:
            d["jaw"][key]=[]
            for pct in (0,25,50,75,100,75,50,25,0):
                val=pct/10 if key!="corrective" else 0
                d["jaw"][key].append(dict(pct=pct,deg=val,upper_mm=0,lower_mm=val,chin_mm=val,gap_mm=val,follow_error_mm=0))
        d["combined"]={name:dict(samples=5,folds=0,collapsed=0) for name in ("aa+blink","ih+blinkLeft","ou+blink","ee+blinkRight","oh+blink","happy+blink")}
        d["combined"].update(review="checked",overlap_mm=0,residual_gap_mm=0)
        if req.get("step")==8:
            plan=json.loads(Path(req["files"]["plan"]).read_text(encoding="utf-8"))
            d["reference_review"]=reference_review_fixture(req,plan.get("step8_sub"))
        report=folder/"review.json"
        report.write_text(json.dumps(d),encoding="utf8")
        return [{"tool":"face_review","exit_code":0,"report_path":str(report)}]

    """Redirect bridge data directories into a temporary directory."""

    def _isolate_data(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        tmp = Path(self._tmpdir.name)
        self._orig_paths = {
            "DATA": chara_bridge.DATA,
            "REQS": chara_bridge.REQS,
            "REFS": chara_bridge.REFS,
            "SEEN": chara_bridge.SEEN,
            "CREDITS": chara_bridge.CREDITS,
            "SETTINGS": chara_bridge.SETTINGS,
            "SECRETS": chara_bridge.SECRETS,
            "PROJECT": chara_bridge.PROJECT,
            "HEALTH": chara_bridge.HEALTH,
            "IH_CONN": chara_bridge.IH_CONN,
            "TOKEN_FILE": chara_bridge.TOKEN_FILE,
            "WAIT_HB": chara_bridge.WAIT_HB,
        }
        self._orig_ih = dict(chara_bridge.IH)
        chara_bridge.IH.clear()
        chara_bridge.IH.update(chara_bridge._default_ih_state())
        chara_bridge.DATA = tmp / "data"
        chara_bridge.REQS = chara_bridge.DATA / "requests"
        chara_bridge.REFS = chara_bridge.DATA / "library" / "refs"
        chara_bridge.SEEN = chara_bridge.DATA / "agent_seen.json"
        chara_bridge.CREDITS = chara_bridge.DATA / "credits.json"
        chara_bridge.SETTINGS = chara_bridge.DATA / "settings.json"
        chara_bridge.SECRETS = chara_bridge.DATA / "secrets.json"
        chara_bridge.PROJECT = chara_bridge.DATA / "project.json"
        chara_bridge.HEALTH = chara_bridge.DATA / "health.json"
        chara_bridge.IH_CONN = tmp / "infheart_conn.json"
        chara_bridge.TOKEN_FILE = chara_bridge.DATA / ".bridge_token"
        chara_bridge.WAIT_HB = chara_bridge.DATA / "wait_heartbeat.json"
        chara_bridge.DATA.mkdir(parents=True, exist_ok=True)
        self.addCleanup(self._restore_data)

    def _restore_data(self):
        for k, v in self._orig_paths.items():
            setattr(chara_bridge, k, v)
        chara_bridge.IH.clear()
        chara_bridge.IH.update(self._orig_ih)
        self._tmpdir.cleanup()


class TestDetectSkills(_IsolatedDataMixin, unittest.TestCase):
    def setUp(self):
        self._isolate_data()

    def test_detect_adjacent_skills_repo(self):
        sk = chara_bridge.detect_skills()
        self.assertTrue(sk["found"], "Adjacent 3DCharaMakeSkills-Lida should be detected")
        self.assertIsNotNone(sk["skill_md"])
        skill_md = Path(sk["skill_md"])
        self.assertTrue(skill_md.is_file())
        self.assertEqual(skill_md.name, "SKILL.md")
        self.assertIsInstance(sk["tools"], list)
        self.assertGreater(len(sk["tools"]), 0, "Expected lida_*.py tools in scripts/")
        for name in sk["tools"]:
            self.assertTrue(name.startswith("lida_") and name.endswith(".py"), name)


class TestHTTPBridge(_IsolatedDataMixin, unittest.TestCase):
    def setUp(self):
        self._isolate_data()
        self._orig_token = chara_bridge.Handler.token
        self._orig_port = chara_bridge.Handler.port
        self.srv = chara_bridge.start_http(0, quiet=True)
        self.assertIsNotNone(self.srv, "Failed to start ephemeral HTTP server")
        self.port = self.srv.server_address[1]
        chara_bridge.Handler.port = self.port
        self.token = chara_bridge.Handler.token
        self.base_url = "http://127.0.0.1:%d" % self.port
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.addCleanup(self._stop_server)

    def _stop_server(self):
        self.srv.shutdown()
        self.srv.server_close()
        chara_bridge.Handler.token = self._orig_token
        chara_bridge.Handler.port = self._orig_port

    def _req(self, method, path, body=None, headers=None):
        hdrs = dict(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json; charset=utf-8")
        req = urllib.request.Request(self.base_url + path, data=data, headers=hdrs, method=method)
        try:
            with self.opener.open(req, timeout=5) as resp:
                raw = resp.read()
                ctype = resp.headers.get("Content-Type", "")
                parsed = json.loads(raw.decode("utf-8")) if "application/json" in ctype else raw
                return resp.status, parsed
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except Exception:
                parsed = raw
            return e.code, parsed

    def test_ping(self):
        code, data = self._req("GET", "/api/ping")
        self.assertEqual(code, 200)
        self.assertEqual(data["app"], "3d-chara-make-studio")
        self.assertIn("stamp", data)
        self.assertIn("pid", data)
        self.assertEqual(data["workspaceId"], chara_bridge._http._workspace_id())

    def test_launch_from_new_folder_avoids_other_project(self):
        # The first bridge is already listening. Start a second process from an empty folder.
        folder = Path(self._tmpdir.name) / "新しい キャラ"
        folder.mkdir()
        app = folder.parent / "app"
        shutil.copytree(BRIDGE_DIR, app / "bridge", ignore=shutil.ignore_patterns("__pycache__"))
        chara_bridge.write_json(app / "data/settings.json", {"workspace_dir": str(folder.parent / "old")})
        base = [sys.executable, str(app / "bridge/chara_bridge.py")]
        log = folder.parent / "server.log"
        with log.open("wb") as output:
            child = subprocess.Popen(base + ["serve", "--port", str(self.port)], cwd=folder,
                                     stderr=output, stdout=subprocess.DEVNULL)
        try:
            for _ in range(100):
                lines = log.read_bytes().splitlines()
                urls = [line.split()[-1] for line in lines if b"app: http://" in line]
                if urls or child.poll() is not None:
                    break
                time.sleep(0.05)
            self.assertTrue(urls, lines)
            url = urls[0].decode("ascii")
            port = urllib.parse.urlparse(url).port
            self.assertNotEqual(port, self.port)
            info = chara_bridge.ping(port)
            self.assertEqual(info["pid"], child.pid)
            with patch.object(chara_bridge, "SESSION_WORKSPACE", folder):
                self.assertEqual(info["workspaceId"], chara_bridge._http._workspace_id())
            self.assertEqual(chara_bridge.ping(self.port)["pid"], chara_bridge.os.getpid())
            result = subprocess.check_output(base + ["tool", "open_app", '{"open_browser":false}',
                                                     "--port", str(self.port)], cwd=folder)
            self.assertEqual(json.loads(result)["url"], url)
            self.assertTrue((folder / ".chara_studio/seen.json").is_file())
            self.assertFalse((folder.parent / "old").exists())
            previous = folder.parent / "別プロジェクト"
            previous.mkdir()
            subprocess.check_call(base + ["tool", "report_connection_status", '{"agent_name":"Codex"}',
                                          "--workspace", str(previous)], cwd=folder, stdout=subprocess.DEVNULL)
            self.assertTrue((previous / ".chara_studio/health.json").is_file())
            self.assertFalse((folder / ".chara_studio/health.json").exists())
            with patch.object(chara_bridge, "SESSION_WORKSPACE", previous):
                previous_id = chara_bridge._http._workspace_id()
            self.assertNotEqual(info["workspaceId"], previous_id)
            old_token = app / "data" / (".bridge_token." + previous_id)
            old_token.write_text("previous-session-token", encoding="utf-8")
            request = urllib.request.Request(url + "api/project", data=b'{"state":{}}',
                                             headers={"X-Bridge-Token": old_token.read_text()})
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.opener.open(request, timeout=3)
            self.assertEqual(error.exception.code, 403)
            self.assertFalse((folder / ".chara_studio/project.json").exists())
        finally:
            child.terminate()
            child.wait(timeout=5)

    def test_workspace_id_injection_and_isolation(self):
        import re

        def fetch_bridge_obj():
            code, raw = self._req("GET", "/")
            self.assertEqual(code, 200)
            html = raw.decode("utf-8")
            m = re.search(r"<script>window\.BRIDGE=(\{.*?\});</script>", html)
            self.assertIsNotNone(m, "window.BRIDGE injection missing")
            raw_json = m.group(1)
            return raw_json, json.loads(raw_json)

        auth = {"X-Bridge-Token": self.token}
        with tempfile.TemporaryDirectory() as td1, tempfile.TemporaryDirectory() as td2:
            chara_bridge.write_json(chara_bridge.SETTINGS, {"workspace_dir": str(td1)})
            raw1, obj1 = fetch_bridge_obj()
            wid1 = obj1.get("workspaceId", "")
            self.assertRegex(wid1, r"^[0-9a-f]{16}$")
            self.assertNotIn(str(Path(td1).resolve()), raw1)
            self.assertNotIn(Path(td1).name, raw1)
            code, st1 = self._req("GET", "/api/state", headers=auth)
            self.assertEqual(code, 200)
            self.assertEqual(st1.get("workspaceId"), wid1)
            code, pr1 = self._req("GET", "/api/project", headers=auth)
            self.assertEqual(code, 200)
            self.assertEqual(pr1.get("workspaceId"), wid1)

            chara_bridge.write_json(chara_bridge.SETTINGS, {"workspace_dir": str(td2)})
            raw2, obj2 = fetch_bridge_obj()
            wid2 = obj2.get("workspaceId", "")
            self.assertRegex(wid2, r"^[0-9a-f]{16}$")
            self.assertNotEqual(wid1, wid2)
            self.assertNotIn(str(Path(td2).resolve()), raw2)
            code, pr2 = self._req("GET", "/api/project", headers=auth)
            self.assertEqual(code, 200)
            self.assertEqual(pr2.get("workspaceId"), wid2)

    def test_workspace_bound_state_isolation_reset_and_exclusion(self):
        auth = {"X-Bridge-Token": self.token}
        with tempfile.TemporaryDirectory() as tda, tempfile.TemporaryDirectory() as tdb:
            ws_a = Path(tda)
            ws_b = Path(tdb)
            # Switch to workspace A, save project + request + model asset
            chara_bridge.write_json(chara_bridge.SETTINGS, {"workspace_dir": str(ws_a)})
            hero = ws_a / "02_model_final" / "hero.glb"
            hero.parent.mkdir(parents=True, exist_ok=True)
            hero.write_bytes(b"glTF\x02\x00\x00\x00" + b"A" * 32)
            code, _ = self._req("POST", "/api/project", body={"state": {"charaName": "CharA", "activeStep": 6}}, headers=auth)
            self.assertEqual(code, 200)
            code, req_a = self._req("POST", "/api/request", body={"step": 6, "title": "A req"}, headers=auth)
            self.assertEqual(code, 200)
            self.assertTrue((ws_a / ".chara_studio" / "project.json").is_file())
            self.assertTrue((ws_a / ".chara_studio" / "requests" / req_a["id"] / "request.json").is_file())

            # Put a fake .glb and .png inside .chara_studio -> must be excluded from workspace scan
            internal_glb = ws_a / ".chara_studio" / "internal_only.glb"
            internal_glb.write_bytes(b"glTF\x02\x00\x00\x00" + b"Z" * 32)
            internal_png = ws_a / ".chara_studio" / "01_design" / "secret.png"
            internal_png.parent.mkdir(parents=True, exist_ok=True)
            internal_png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 32)
            code, mods = self._req("GET", "/api/models", headers=auth)
            self.assertEqual(code, 200)
            self.assertEqual([m["name"] for m in mods["models"]], ["hero.glb"])
            code, sref = self._req("POST", "/api/sync_refs", body={}, headers=auth)
            self.assertEqual(code, 200)
            self.assertEqual(sref["added"], [])

            # Switch to brand-new workspace B -> completely clean (exists=False, requests=[])
            code, st_a = self._req("GET", "/api/state", headers=auth)
            chara_bridge.write_json(chara_bridge.SETTINGS, {"workspace_dir": str(ws_b)})
            code, pr_b = self._req("GET", "/api/project", headers=auth)
            self.assertEqual(code, 200)
            self.assertFalse(pr_b["exists"])
            self.assertIsNone(pr_b["state"])
            self.assertNotEqual(pr_b["workspaceId"], st_a["workspaceId"])
            code, st_b = self._req("GET", "/api/state", headers=auth)
            self.assertEqual(code, 200)
            self.assertEqual(st_b["requests"], [])

            # Switch back to A -> A state intact, then POST /api/project/reset clears only .chara_studio
            chara_bridge.write_json(chara_bridge.SETTINGS, {"workspace_dir": str(ws_a)})
            code, pr_a = self._req("GET", "/api/project", headers=auth)
            self.assertTrue(pr_a["exists"])
            self.assertEqual(pr_a["state"]["charaName"], "CharA")

            code, rst = self._req("POST", "/api/project/reset", body={}, headers=auth)
            self.assertEqual(code, 200)
            self.assertTrue(rst["ok"])
            code, pr_a2 = self._req("GET", "/api/project", headers=auth)
            self.assertFalse(pr_a2["exists"])
            code, st_a2 = self._req("GET", "/api/state", headers=auth)
            self.assertEqual(st_a2["requests"], [])
            # Model file & settings.json remain completely untouched
            self.assertTrue(hero.is_file())
            self.assertTrue(chara_bridge.SETTINGS.is_file())

    def test_token_required_for_state_and_post(self):
        code, data = self._req("GET", "/api/state")
        self.assertEqual(code, 403)
        self.assertEqual(data.get("error"), "token")

        code, data = self._req("GET", "/api/state", headers={"X-Bridge-Token": "wrong-token"})
        self.assertEqual(code, 403)

        code, data = self._req("POST", "/api/request", body={"step": 1, "title": "no token"})
        self.assertEqual(code, 403)

    def test_state_request_upload_ref_and_cancel(self):
        auth = {"X-Bridge-Token": self.token}

        # /api/state
        code, st = self._req("GET", "/api/state", headers=auth)
        self.assertEqual(code, 200)
        self.assertTrue(st["skills"]["found"])
        self.assertEqual(st["requests"], [])

        # /api/request (saves request.json and plan.json)
        payload = {
            "lang": "ja",
            "step": 2,
            "type": "step",
            "title": "3Dベース生成テスト",
            "character_name": "TestChara",
            "text": "テスト依頼",
            "prompt": "anime girl, T-pose",
            "credit_limit": 200,
            "tripo": {"mode": "image_to_model", "smartmesh": "P2.0", "pose": "T-pose"},
            "plan": {"character": "TestChara", "steps": [1, 2, 3]},
            "library": {
                "references": [
                    {"role": "concept", "part": "全身", "label": "front", "path": "ref1.png"}
                ],
                "model_folders": [],
            },
        }
        code, res = self._req("POST", "/api/request", body=payload, headers=auth)
        self.assertEqual(code, 200)
        rid = res["id"]
        req_folder = chara_bridge.REQS / rid
        self.assertTrue((req_folder / "request.json").is_file())
        self.assertTrue((req_folder / "plan.json").is_file())

        saved_req = json.loads((req_folder / "request.json").read_text(encoding="utf-8"))
        saved_plan = json.loads((req_folder / "plan.json").read_text(encoding="utf-8"))
        self.assertEqual(saved_req["character_name"], "TestChara")
        self.assertEqual(saved_req["library"]["references"][0]["part"], "全身")
        self.assertEqual(saved_plan["character"], "TestChara")

        # /api/upload_ref + /api/ref
        code, up = self._req(
            "POST",
            "/api/upload_ref",
            body={"name": "front_view.png", "data": PNG_1X1_DATA_URL},
            headers=auth,
        )
        self.assertEqual(code, 200)
        self.assertTrue((chara_bridge.REFS / up["name"]).is_file())

        q = urllib.parse.urlencode({"name": up["name"], "t": self.token})
        code, raw = self._req("GET", "/api/ref?" + q)
        self.assertEqual(code, 200)
        self.assertEqual(raw, PNG_1X1_BYTES)

        # Invalid image rejected
        code, _ = self._req(
            "POST",
            "/api/upload_ref",
            body={"name": "bad.txt", "data": "data:text/plain;base64,aGk="},
            headers=auth,
        )
        self.assertEqual(code, 400)

        # t_result (.glb/.vrm previewable model) + /api/file delivery
        glb_src = Path(self._tmpdir.name) / "preview_model.glb"
        glb_bytes = b"glTF\x02\x00\x00\x00"
        glb_src.write_bytes(glb_bytes)
        r_glb = chara_bridge.t_result({"id": rid, "path": str(glb_src), "label": "3Dモデル"})
        self.assertTrue(r_glb["ok"])
        self.assertTrue(r_glb["shown_in_app"])
        saved_req_after = chara_bridge.load_req(rid)
        model_item = saved_req_after["results"][-1]
        self.assertEqual(model_item["kind"], "model")
        self.assertTrue(model_item["name"].endswith(".glb"))
        q_file = urllib.parse.urlencode({"id": rid, "name": model_item["name"], "t": self.token})
        code, raw_glb = self._req("GET", "/api/file?" + q_file)
        self.assertEqual(code, 200)
        self.assertEqual(raw_glb, glb_bytes)

        # /api/cancel (also works on waiting_user) and /api/resume (waiting_user -> working)
        chara_bridge.t_progress({"id": rid, "message": "承認待ち", "waiting_user": True})
        self.assertEqual(chara_bridge.load_req(rid)["status"], "waiting_user")
        code, rsm = self._req("POST", "/api/resume", body={"id": rid}, headers=auth)
        self.assertEqual(code, 200)
        self.assertTrue(rsm["ok"])
        self.assertEqual(rsm["status"], "working")
        self.assertEqual(chara_bridge.load_req(rid)["status"], "working")
        code, _ = self._req("POST", "/api/resume", body={"id": rid}, headers=auth)
        self.assertEqual(code, 400)
        code, _ = self._req("POST", "/api/resume", body={"id": "20260101-000000-0000"}, headers=auth)
        self.assertEqual(code, 404)

        retex_req = chara_bridge.create_request({"step": 4, "type": "retexture", "tripo": {"mode": "retexture", "backend": "TripoMCP（既定）"}})
        agent_retex = chara_bridge.for_agent(retex_req)
        self.assertIn("infheart_cli", agent_retex)
        self.assertNotIn("Tripo InfHeartOS の起動・接続は不要", agent_retex["tripo_rule"])
        for kw in ("lida_retexture_kit.py export", "Tripo InfHeartOS", "fit-refs", "tripo_texture_model", "4 層立体眼球"):
            self.assertIn(kw, agent_retex["tripo_rule"])
        retex_sub43 = chara_bridge.create_request({"step": 4, "type": "step", "plan": {"step4_sub": "4-3"}})
        agent_sub43 = chara_bridge.for_agent(retex_sub43)
        self.assertIn("infheart_cli", agent_sub43)
        self.assertIn("fit-refs", agent_sub43["tripo_rule"])

        chara_bridge.t_progress({"id": rid, "message": "再度承認待ち", "waiting_user": True})
        self.assertEqual(chara_bridge.load_req(rid)["status"], "waiting_user")
        code, cres = self._req("POST", "/api/cancel", body={"id": rid}, headers=auth)
        self.assertEqual(code, 200)
        self.assertTrue(cres["ok"])
        cancelled = chara_bridge.load_req(rid)
        self.assertEqual(cancelled["status"], "cancelled")

        # Unknown id cancel -> 404
        code, _ = self._req("POST", "/api/cancel", body={"id": "20260101-000000-0000"}, headers=auth)
        self.assertEqual(code, 404)

        # /api/retry: cancelled -> pending (200), pending -> 400, error -> pending (200), unknown -> 404
        code, rres = self._req("POST", "/api/retry", body={"id": rid}, headers=auth)
        self.assertEqual(code, 200)
        self.assertTrue(rres["ok"])
        self.assertEqual(rres["status"], "pending")
        self.assertEqual(chara_bridge.load_req(rid)["status"], "pending")

        code, _ = self._req("POST", "/api/retry", body={"id": rid}, headers=auth)
        self.assertEqual(code, 400)

        chara_bridge.t_fail({"id": rid, "reason": "一時エラー"})
        code, rres2 = self._req("POST", "/api/retry", body={"id": rid}, headers=auth)
        self.assertEqual(code, 200)
        self.assertEqual(rres2["status"], "pending")

        code, _ = self._req("POST", "/api/retry", body={"id": "20260101-000000-0000"}, headers=auth)
        self.assertEqual(code, 404)

        # InfHeartOS endpoint and startup script
        self.assertTrue((BRIDGE_DIR / "infheart_start.py").is_file())
        code, ih = self._req("POST", "/api/infheart", body={}, headers=auth)
        self.assertEqual(code, 200)
        self.assertIn(ih.get("state"), ("ready", "signin", "starting", "stopped", "no_addon", "no_blender"))

        # /api/secrets: save, masked in /api/state (no raw key leak), reject invalid provider, delete
        raw_secret = "sk-test-secret-key-9876"
        code, sec = self._req(
            "POST",
            "/api/secrets",
            body={"provider": "openai_gpt_image_26", "api_key": raw_secret},
            headers=auth,
        )
        self.assertEqual(code, 200)
        self.assertNotIn(raw_secret, json.dumps(sec))
        self.assertTrue(sec["openai_gpt_image_26"]["configured"])
        self.assertEqual(sec["openai_gpt_image_26"]["masked"], "****9876")

        code, st2 = self._req("GET", "/api/state", headers=auth)
        self.assertEqual(code, 200)
        self.assertNotIn(raw_secret, json.dumps(st2))
        self.assertTrue(st2["secrets"]["openai_gpt_image_26"]["configured"])

        code, _ = self._req(
            "POST",
            "/api/secrets",
            body={"provider": "../invalid", "api_key": "abc"},
            headers=auth,
        )
        self.assertEqual(code, 400)

        code, sec_del = self._req(
            "POST",
            "/api/secrets",
            body={"provider": "openai_gpt_image_26", "api_key": ""},
            headers=auth,
        )
        self.assertEqual(code, 200)
        self.assertFalse((sec_del.get("openai_gpt_image_26") or {}).get("configured", False))

        # GET / POST /api/project (auth, save, secret stripping, reload, invalid state)
        code, _ = self._req("GET", "/api/project")
        self.assertEqual(code, 403)

        code, p0 = self._req("GET", "/api/project", headers=auth)
        self.assertEqual(code, 200)
        self.assertFalse(p0["exists"])
        self.assertIsNone(p0["state"])

        code, psave = self._req(
            "POST",
            "/api/project",
            body={
                "state": {
                    "step": 4,
                    "charaName": "Fighter",
                    "api_key": "must-strip",
                    "nested": {"secret": "must-strip-too", "ok": 1},
                }
            },
            headers=auth,
        )
        self.assertEqual(code, 200)
        self.assertTrue(psave["ok"])
        self.assertIn("saved_at", psave)

        code, p1 = self._req("GET", "/api/project", headers=auth)
        self.assertEqual(code, 200)
        self.assertTrue(p1["exists"])
        self.assertEqual(p1["state"]["charaName"], "Fighter")
        self.assertNotIn("api_key", p1["state"])
        self.assertNotIn("secret", p1["state"]["nested"])
        self.assertEqual(p1["state"]["nested"]["ok"], 1)

        code, _ = self._req("POST", "/api/project", body={"state": "not-a-dict"}, headers=auth)
        self.assertEqual(code, 400)

        # POST /api/check_connection & GET /api/state connection
        code, conn = self._req("POST", "/api/check_connection", body={}, headers=auth)
        self.assertEqual(code, 200)
        self.assertIn("tripo_config", conn)
        self.assertIsInstance(conn["tripo_config"]["detected"], bool)
        for src in conn["tripo_config"]["sources"]:
            self.assertNotIn(":", src)
            self.assertNotIn("/", src)
            self.assertNotIn("\\", src)
        self.assertIsNotNone(conn.get("check_requested_at"))

        code, st3 = self._req("GET", "/api/state", headers=auth)
        self.assertEqual(code, 200)
        self.assertIn("connection", st3)

        # POST /api/init_folders (creates 6-folder workspace inside isolated DATA / workspace)
        code, finit = self._req("POST", "/api/init_folders", body={}, headers=auth)
        self.assertEqual(code, 200)
        self.assertTrue(finit["ok"])
        self.assertEqual(finit["total"], len(chara_bridge.WORKSPACE_FOLDERS))
        ws = Path(finit["workspace"])
        self.assertTrue((ws / "01_design" / "parts_threeview").is_dir())
        self.assertTrue((ws / "05_tripo" / "rig_returned").is_dir())
        self.assertTrue((ws / "99_work" / "iterations").is_dir())

        # POST /api/mcp_balance (set & clear)
        code, mb = self._req("POST", "/api/mcp_balance", body={"balance": 1200}, headers=auth)
        self.assertEqual(code, 200)
        self.assertEqual(mb["mcp_balance"], 1200.0)
        code, mb_clr = self._req("POST", "/api/mcp_balance", body={"balance": ""}, headers=auth)
        self.assertEqual(code, 200)
        self.assertIsNone(mb_clr["mcp_balance"])

    def test_stage_library(self):
        base = dict(role="目標・了承形", part="顔・頭", path="head.png")
        refs = [base, dict(base, part="口・口内",path="teeth.png"),
                dict(base,part="目・睫毛",path="eye.png"),dict(base,stages=[],path="none.png"),
                dict(base,role="旧版・不採用",path="reject.png"),dict(base,role="候補",path="pending.png")]
        plan = dict(step8_sub="8-1B")
        chara_bridge.save_project(dict(state=dict(refPolicy=1, refs=refs)))
        job = chara_bridge.create_request(dict(step=8,plan=plan,library=dict(policy=1,references=refs),
            text="【参照画像】reject.png\\n【登録モデルフォルダ】test"))
        self.assertEqual([r["path"] for r in job["library"]["references"]], ["head.png","teeth.png"])
        self.assertNotIn("reject.png",job["text"])
        self.assertEqual(chara_bridge.create_request(dict(step=6))["library"]["references"],[])
        self.assertEqual(chara_bridge.create_request(dict(step=8))["library"]["references"],[])
        base["role"]="旧版・不採用"
        chara_bridge.save_project(dict(state=dict(refPolicy=1, refs=refs)))
        view = chara_bridge.for_agent(job)
        self.assertEqual([r["path"] for r in view["library"]["references"]], ["teeth.png"])
        self.assertNotIn("head.png",view["text"])
        self.assertIn("head.png",job["text"])
        with self.assertRaises(ValueError):
            chara_bridge.save_project(dict(state={"refs":[]}))



    def test_sync_refs_and_workspace_models(self):
        import hashlib

        auth = {"X-Bridge-Token": self.token}
        ws = Path(self._tmpdir.name) / "ws"
        (ws / "01_design" / "head_hair").mkdir(parents=True, exist_ok=True)
        (ws / "01_design" / "props").mkdir(parents=True, exist_ok=True)
        (ws / "99_work" / "temp").mkdir(parents=True, exist_ok=True)
        (ws / "05_tripo" / "outfit_segmented").mkdir(parents=True, exist_ok=True)

        chara_bridge.write_json(chara_bridge.SETTINGS, {"workspace_dir": str(ws)})

        b_sheet = PNG_1X1_BYTES + b"sheet"
        b_head = PNG_1X1_BYTES + b"head3v"
        b_front = PNG_1X1_BYTES + b"front"
        b_work = PNG_1X1_BYTES + b"work"
        b_rej = PNG_1X1_BYTES + b"rejected"
        b_ribbon = PNG_1X1_BYTES + b"ribbon"

        (ws / "01_design" / "character_design_sheet.png").write_bytes(b_sheet)
        (ws / "01_design" / "head_hair" / "head_hair_3view.png").write_bytes(b_head)
        (ws / "01_design" / "head_hair" / "front.png").write_bytes(b_front)
        (ws / "99_work" / "temp" / "ignore.png").write_bytes(b_work)
        (ws / "01_design" / "rejected_concept.png").write_bytes(b_rej)

        # /api/sync_refs auto-registers design sheet + head_hair_3view (skipping front.png split, 99_work, rejected_)
        code, sync1 = self._req("POST", "/api/sync_refs", body={}, headers=auth)
        self.assertEqual(code, 200)
        self.assertTrue(sync1["ok"])
        rels = {item["source_rel"]: item for item in sync1["added"]}
        self.assertIn("01_design/character_design_sheet.png", rels)
        self.assertIn("01_design/head_hair/head_hair_3view.png", rels)
        self.assertNotIn("01_design/head_hair/front.png", rels)
        self.assertNotIn("99_work/temp/ignore.png", rels)
        self.assertNotIn("01_design/rejected_concept.png", rels)
        self.assertEqual(rels["01_design/character_design_sheet.png"]["part"], "全身")
        self.assertEqual(rels["01_design/head_hair/head_hair_3view.png"]["part"], "顔・頭")
        self.assertTrue(rels["01_design/character_design_sheet.png"]["auto"])
        self.assertTrue(all(r["role"]=="候補" for r in rels.values()))

        # Calling again deduplicates via REFS sha1
        code, sync2 = self._req("POST", "/api/sync_refs", body={}, headers=auth)
        self.assertEqual(code, 200)
        self.assertEqual(sync2["added"], [])

        # dismissed_hashes prevents re-adding deleted auto-refs
        ribbon_path = ws / "01_design" / "props" / "ribbon.png"
        ribbon_path.write_bytes(b_ribbon)
        ribbon_sha1 = hashlib.sha1(b_ribbon).hexdigest()
        code, sync3 = self._req(
            "POST",
            "/api/sync_refs",
            body={"dismissed_hashes": [ribbon_sha1]},
            headers=auth,
        )
        self.assertEqual(code, 200)
        self.assertEqual(sync3["added"], [])

        code, sync4 = self._req("POST", "/api/sync_refs", body={}, headers=auth)
        self.assertEqual(code, 200)
        self.assertEqual(len(sync4["added"]), 1)
        self.assertEqual(sync4["added"][0]["part"], "小物・飾り")

        # /api/models + /api/workspace_file (with 99_work exclusion and traversal block)
        glb_bytes = b"glTF\x02\x00\x00\x00\x14\x00\x00\x00"
        (ws / "05_tripo" / "outfit_segmented" / "body.glb").write_bytes(glb_bytes)
        (ws / "99_work" / "temp" / "bad.glb").write_bytes(glb_bytes)

        code, mod_res = self._req("GET", "/api/models", headers=auth)
        self.assertEqual(code, 200)
        self.assertTrue(mod_res["ok"])
        names = [m["name"] for m in mod_res["models"]]
        self.assertIn("body.glb", names)
        self.assertNotIn("bad.glb", names)

        q_ok = urllib.parse.urlencode({"rel": "05_tripo/outfit_segmented/body.glb", "t": self.token})
        code, raw = self._req("GET", "/api/workspace_file?" + q_ok)
        self.assertEqual(code, 200)
        self.assertEqual(raw, glb_bytes)

        q_trav = urllib.parse.urlencode({"rel": "../data/settings.json", "t": self.token})
        code, _ = self._req("GET", "/api/workspace_file?" + q_trav)
        self.assertEqual(code, 404)

        # /api/motions + /api/motion (valid + invalid ID rejection)
        mdir = Path(self._tmpdir.name) / "motions_lib"
        mdir.mkdir(parents=True, exist_ok=True)
        (mdir / "index.json").write_text(
            json.dumps({"motions": [{"id": "K001", "name": "回し蹴り", "fps": 30, "frames": 10}]}),
            encoding="utf-8",
        )
        (mdir / "K001.json").write_text(
            json.dumps({"id": "K001", "fps": 30, "frames": 1, "hips_pos": [[0, 0, 0]], "rot": {"hips": [[0, 0, 0, 1]]}}),
            encoding="utf-8",
        )
        chara_bridge.write_json(chara_bridge.SETTINGS, {"workspace_dir": str(ws), "motion_library_dir": str(mdir)})
        code, mlist = self._req("GET", "/api/motions", headers=auth)
        self.assertEqual(code, 200)
        self.assertTrue(mlist["ok"])
        self.assertEqual(mlist["motions"][0]["id"], "K001")

        code, mitem = self._req("GET", "/api/motion?id=K001", headers=auth)
        self.assertEqual(code, 200)
        self.assertEqual(mitem["id"], "K001")

        code, _ = self._req("GET", "/api/motion?id=../secret", headers=auth)
        self.assertEqual(code, 400)
        code, _ = self._req("GET", "/api/motion?id=MISSING", headers=auth)
        self.assertEqual(code, 404)


class TestMCPTools(_IsolatedDataMixin, unittest.TestCase):
    def setUp(self):
        self._isolate_data()

    @patch.dict(os.environ, {"CLAUDECODE": "1", "CODEX_THREAD_ID": "inherited"})
    def test_claude_wait_pickup_and_progress_replace_codex(self):
        chara_bridge.t_connection({"agent_name": "Codex", "tripo_state": "ready"})
        chara_bridge._touch_wait_hb()
        listening = chara_bridge.load_connection_state()
        self.assertEqual(listening["agent_name"], "Claude Code")
        self.assertFalse(listening["is_codex"])
        self.assertEqual(listening["agent_state"], "listening")
        req = chara_bridge.create_request({"step": 3, "title": "交代"})
        chara_bridge.t_wait({"timeout_seconds": 0})
        self.assertFalse(chara_bridge.WAIT_HB.exists())
        for action in (None, chara_bridge.t_progress, chara_bridge.t_confirm):
            if action:
                action({"id": req["id"], "message": "確認"})
            state = chara_bridge.load_connection_state()
            self.assertEqual(state["agent_name"], "Claude Code")
            self.assertFalse(state["is_codex"])
        chara_bridge.t_connection({"tripo_state": "ready"})
        self.assertEqual(chara_bridge._load_health()["agent_name"], "Claude Code")
        self.assertFalse(chara_bridge._load_health()["is_codex"])

    def test_codex_excludes_antigravity_and_duplicate_waiters(self):
        folder = Path(self._tmpdir.name)
        state = folder / ".chara_studio"
        base = [sys.executable, str(BRIDGE_DIR / "chara_bridge.py")]
        env = dict(os.environ, CLAUDECODE="", CLAUDE_CODE_ENTRYPOINT="", ANTIGRAVITY_AGENT="",
                   ANTIGRAVITY_CLI="", CODEX_THREAD_ID="test")
        def cli(*args, agent_env=env):
            return subprocess.run(base + list(args), cwd=folder, env=agent_env,
                                  capture_output=True, timeout=10)
        def wait_for_pid(proc):
            for _ in range(100):
                try:
                    if json.loads((state / "wait_heartbeat.json").read_text())["pid"] == proc.pid:
                        return
                except (FileNotFoundError, PermissionError):
                    pass
                time.sleep(0.05)
            self.fail("waiter did not start")
        def stop(proc):
            if proc.poll() is None:
                proc.terminate()
            proc.communicate(timeout=5)
        anti = dict(env, ANTIGRAVITY_AGENT="1")
        old = subprocess.Popen(base + ["wait"], cwd=folder, env=anti, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(stop, old)
        wait_for_pid(old)
        current = subprocess.Popen(base + ["wait"], cwd=folder, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(stop, current)
        wait_for_pid(current)
        self.assertEqual(old.wait(timeout=6), 3)
        self.assertEqual(cli("wait", "--timeout", "0.1").returncode, 3)
        other = dict(env, CODEX_THREAD_ID="other-chat")
        self.assertEqual(cli("tool", "list_requests", agent_env=other).returncode, 3)
        wait_for_pid(current)
        rid = "20261211-000000-abcd"
        path = state / "requests" / rid / "request.json"
        chara_bridge.write_json(path, {"id": rid, "status": "pending", "step": 3, "messages": []})
        self.assertIn(rid.encode(), current.communicate(timeout=6)[0])
        self.assertNotIn(rid.encode(), old.communicate()[0])
        for tool in ("list_requests", "report_progress", "fail_request", "report_connection_status"):
            denied = cli("tool", tool, json.dumps({"id": rid, "agent_name": "Codex"}), agent_env=anti)
            self.assertEqual(denied.returncode, 3, denied.stderr)
        self.assertEqual(json.loads(path.read_text())["status"], "pending")
        result = cli("tool", "report_progress", json.dumps({"id": rid, "message": "working"}))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(path.read_text(encoding="utf8"))["worker_name"], "Codex")
        self.assertEqual(cli("tool", "fail_request", json.dumps({"id": rid}), agent_env=other).returncode, 3)
        messages = [{"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "Antigravity"}}},
                    {"id": 2, "method": "tools/call", "params": {"name": "wait_for_request",
                                                                  "arguments": {"timeout_seconds": 0}}}]
        raw = subprocess.check_output(base + ["mcp"], cwd=folder, env=env, timeout=8,
                                      input="".join(json.dumps(m) + "\n" for m in messages).encode())
        self.assertIn("AGENT_BUSY", json.loads(raw.splitlines()[-1])["result"]["content"][0]["text"])

    def test_mouth_mode_resolved_per_stage(self):
        request = {"step": 8, "type": "blender_only"}
        def check(expected, **changes):
            plan = dict(expressionStyle="cel", step8_sub="8-1", mouthRigMode="auto",
                        expression="フェイシャルリグ＋フル表情（映像・UE/Unity向け）")
            plan.update(changes)
            result = chara_bridge._policies.build_agent_policies(request, plan)
            self.assertEqual(result["mouth_rig_resolved"], expected)
            self.assertIn("全身接続", result["mouth_performance_policy"])
            if expected in ("neutral", "preserve"):
                self.assertNotIn("face_weight_policy", result)
                self.assertNotIn("基本5母音", result["facial_staged_policy"])
        for style in ("cel", "anime3d", "semi_real"):
            check("bone_hybrid", expressionStyle=style)
        check("bone_hybrid", expressionStyle="doll")
        check("bone_hybrid", expressionStyle="auto")
        check("bone_hybrid", step8_sub="8-2")
        check("bone_hybrid", step8_sub="8-2", mouthRigMode="jaw_fixed")
        check("bone_hybrid", expressionStyle="doll", mouthRigMode="jaw_morph")
        check("bone_hybrid", step8_sub="8-2", expression="パーフェクトシンク対応（VRM / ARKit 52種）")
        check("neutral", expression="通常顔のみ", mouthRigMode="bone_hybrid")
        check("preserve", expressionStyle="preserve", mouthRigMode="jaw_morph")
        check("preserve", expressionStyle="preserve", step8_sub="8-2")
        self.assertNotIn("mouth_performance_policy", chara_bridge._policies.build_agent_policies({"step": 3}, {}))

    def test_arkit_gaze_policy_scope(self):
        plan = {"step8_sub": "8-2", "expression": "パーフェクトシンク対応（VRM / ARKit 52種）"}
        req = chara_bridge.create_request({"step": 8, "plan": plan, "title": "視線"})
        policies = chara_bridge._policies.build_agent_policies
        self.assertIn("eyeLook", policies(req, plan)["arkit_policy"])
        self.assertNotIn("face_weight_policy", policies(req, plan))
        for change in (dict(step8_sub="8-1"), dict(expressionStyle="preserve"), dict(expression="通常顔のみ")):
            self.assertNotIn("arkit_policy", policies(req, dict(plan, **change)))

    def test_face_weights_required_only_for_extended_face_rig(self):
        plan = {"step8_sub": "8-2", "expression": "フェイシャルリグ＋フル表情（映像・UE/Unity向け）"}
        req = chara_bridge.create_request({"step": 8, "plan": plan, "title": "顔リグ"})
        required = chara_bridge._required_audit_tools_for_request(req, plan)
        self.assertEqual([t[0] for t in required], ["shape_key_sweep", "face_weights"])
        self.assertIn("face_weight_policy", chara_bridge._policies.build_agent_policies(req, plan))
        basic = chara_bridge._required_audit_tools_for_request(req, dict(plan, expression="ARKit 52"))
        self.assertEqual([t[0] for t in basic], ["shape_key_sweep"])
        evidence = [{"tool": "shape_key_sweep"}, {"tool": "face_weights"}]
        report = {"tool": "face_weights", "status": "ok", "finding_count": 0,
                  "measurements": {"corner_width_mm": [18, 19]}}
        for incomplete in ({}, dict(report, finding_count=1), dict(report, measurements={})):
            with self.assertRaisesRegex(ValueError, "face_weights"):
                chara_bridge._verify_required_audit_tools(required, evidence, [{}, incomplete])
        chara_bridge._verify_required_audit_tools(required, evidence, [{}, report])

    def test_explicit_transfer_blocks_old_agent(self):
        with patch.object(chara_bridge, "_current_agent", return_value="Codex"):
            chara_bridge._call_agent_tool(chara_bridge.t_list, {})
        with patch.object(chara_bridge, "_current_agent", return_value="Antigravity"):
            with patch.object(chara_bridge._http, "select_port", return_value=(8766, True)):
                chara_bridge._call_agent_tool(chara_bridge.t_open, {"take_over": True, "open_browser": False})
        with patch.object(chara_bridge, "_current_agent", return_value="Codex"):
            with self.assertRaises(chara_bridge.AgentBusy):
                chara_bridge.t_wait({"timeout_seconds": 0})

    def test_mcp_client_name_overrides_inherited_environment(self):
        for client, expected in [("claude-code", "Claude Code"), ("codex_cli", "Codex")]:
            folder = Path(self._tmpdir.name) / client
            health = folder / ".chara_studio/health.json"
            chara_bridge.write_json(health, {"agent_name": "Codex", "is_codex": True})
            messages = [
                {"id": 1, "method": "initialize", "params": {"clientInfo": {"name": client}}},
                {"id": 2, "method": "tools/call", "params": {"name": "report_connection_status",
                                                            "arguments": {"tripo_state": "ready"}}},
            ]
            raw = subprocess.check_output(
                [sys.executable, str(BRIDGE_DIR / "chara_bridge.py"), "mcp"], cwd=folder,
                input="".join(json.dumps(dict(m, jsonrpc="2.0")) + "\n" for m in messages).encode(),
                env=dict(os.environ, CLAUDECODE="0" if client == "claude-code" else "1",
                         CLAUDE_CODE_ENTRYPOINT="", CODEX_THREAD_ID="inherited"), timeout=10)
            result = json.loads(raw.splitlines()[-1])["result"]["content"][0]["text"]
            state = json.loads(result)["connection"]
            self.assertEqual(state["agent_name"], expected)
            self.assertEqual(state["is_codex"], expected == "Codex")

    @patch.dict(os.environ, {"CLAUDECODE": "", "CLAUDE_CODE_ENTRYPOINT": ""})
    @patch.object(chara_bridge, "_detect_codex_env", return_value=True)
    def test_codex_replaces_stale_agent_during_wait_and_work(self, detect):
        chara_bridge.t_connection({"agent_name": "Antigravity", "tripo_state": "ready"})
        chara_bridge._touch_wait_hb()
        listening = chara_bridge.load_connection_state()
        self.assertEqual(listening["agent_state"], "listening")
        self.assertEqual(listening["agent_name"], "Codex")
        self.assertTrue(listening["is_codex"])

        req = chara_bridge.create_request({"step": 3, "title": "接続確認"})
        chara_bridge.t_wait({"timeout_seconds": 0})
        detect.return_value = False  # HTTP server runs outside Codex
        working = chara_bridge.load_connection_state()
        self.assertFalse(working["wait_active"])
        self.assertEqual(working["agent_state"], "working")
        self.assertEqual(working["agent_name"], "Codex")
        self.assertTrue(working["is_codex"])
        self.assertEqual(working["tripo_state"], "ready")
        chara_bridge.t_fail({"id": req["id"], "reason": "test"})
        self.assertFalse(chara_bridge.load_connection_state()["is_codex"])

    @patch.dict(os.environ, {"CLAUDECODE": "", "CLAUDE_CODE_ENTRYPOINT": ""})
    @patch.object(chara_bridge, "_detect_codex_env", return_value=True)
    def test_codex_cli_progress_and_unnamed_report(self, detect):
        chara_bridge.t_connection({"agent_name": "Antigravity"})
        req = chara_bridge.create_request({"step": 3, "title": "CLI"})
        chara_bridge.t_progress({"id": req["id"], "message": "開始"})
        self.assertEqual(chara_bridge.load_connection_state()["agent_name"], "Codex")
        chara_bridge.t_connection({"tripo_state": "ready"})
        self.assertEqual(chara_bridge._load_health()["agent_name"], "Codex")

    def test_mcp_tool_lifecycle(self):
        # t_guide
        guide = chara_bridge.t_guide({})
        self.assertIn("Detected 3DCharaMakeSkills-Lida:", guide)
        self.assertIn("SKILL.md", guide)

        # Create request
        req = chara_bridge.create_request(
            {
                "step": 3,
                "type": "step",
                "title": "メッシュ診断",
                "character_name": "Kitsune",
                "credit_limit": 100,
                "credit_limit_infheart": 50,
                "credit_limit_mcp": 120,
                "estimated_mcp_credits": 160,
                "plan": {"goal": "VRM", "step_checklist": ["a", "b", "c"]},
                "design_config": {
                    "model": "外部MCPサービス（Higgsfield等）",
                    "mcp_service": "Higgsfield",
                    "mcp_note": "アニメ調立ち絵",
                    "api_key": "should-be-stripped",
                },
            }
        )
        rid = req["id"]

        # t_list
        items = chara_bridge.t_list({})
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], rid)

        # t_get
        detail = chara_bridge.t_get({"id": rid, "include_plan": True})
        self.assertEqual(detail["id"], rid)
        self.assertEqual(detail["plan"]["goal"], "VRM")
        self.assertEqual(detail["credit_limit_infheart"], 50.0)
        self.assertEqual(detail["credit_limit_mcp"], 120.0)
        self.assertEqual(detail["estimated_mcp_credits"], 160.0)
        self.assertIn("checklist_rule", detail)
        self.assertIn("update_project_progress", detail["checklist_rule"])
        self.assertIn("parts_policy", detail)
        self.assertIn("request_user_confirmation", detail["parts_policy"])
        self.assertIn("instruction_review_policy", detail)
        self.assertIn("request_user_confirmation", detail["instruction_review_policy"])
        self.assertIn("image_audit_policy", detail)
        self.assertIn("キャラクターデザインシート", detail["image_audit_policy"])
        self.assertIn("request_user_confirmation", detail["image_audit_policy"])
        self.assertIn("workspace_root", detail)
        self.assertIn("folder_rule", detail)
        self.assertNotIn("cleanup_rule", detail)

        # cleanup request gets cleanup_rule
        creq = chara_bridge.create_request({"step": 3, "type": "cleanup", "title": "不要データ整理診断"})
        cdetail = chara_bridge.t_get({"id": creq["id"], "include_plan": False})
        self.assertIn("cleanup_rule", cdetail)
        self.assertIn("lida_reference_check.py", cdetail["cleanup_rule"])
        self.assertIn("request_user_confirmation", cdetail["cleanup_rule"])
        chara_bridge.t_complete({"id": creq["id"], "summary": "cleanup test done"})
        self.assertEqual(detail["design_config"]["mcp_service"], "Higgsfield")
        self.assertNotIn("api_key", detail["design_config"])
        self.assertIn("external_auth", detail)
        self.assertIn("secrets_status", detail["external_auth"])
        self.assertIn("secrets_file", detail["external_auth"])
        self.assertTrue(detail["skills"]["found"])
        self.assertIn("InfHeartOS", detail["tripo_rule"])
        self.assertIn("TripoMCP", detail["tripo_rule"])
        self.assertIn("画像生成", detail["tripo_rule"])
        self.assertIn("Smartmesh P2.0", detail["tripo_rule"])
        self.assertIn("T-pose", detail["tripo_rule"])
        self.assertIn("Codex（画像生成）", detail["tripo_rule"])
        self.assertIn("Gemini API（Nanobanana3）", detail["tripo_rule"])
        self.assertIn("Antigravityで生成する", detail["tripo_rule"])
        self.assertIn("image-generator", detail["tripo_rule"])
        self.assertNotIn("expression_sheet_policy", detail)
        self.assertNotIn("infheart_cli", detail)
        self.assertIn("Higgsfield", detail["image_generation_rule"])
        self.assertIn("アニメ調立ち絵", detail["image_generation_rule"])
        self.assertIn("TripoMCP", chara_bridge.INSTRUCTIONS)
        self.assertIn("Smartmesh P2.0", chara_bridge.INSTRUCTIONS)
        self.assertIn("credit_rule", detail)

        # t_progress & request_user_confirmation (waiting_user <-> working)
        pr = chara_bridge.t_progress({"id": rid, "message": "診断を実行中"})
        self.assertTrue(pr["ok"])
        self.assertEqual(chara_bridge.load_req(rid)["status"], "working")

        tool_map_early = {n: fn for n, _, _, fn in chara_bridge.TOOLS}
        self.assertIn("request_user_confirmation", tool_map_early)
        uc = tool_map_early["request_user_confirmation"]({"id": rid, "message": "クレジット確認をお願いします"})
        self.assertTrue(uc["ok"])
        self.assertEqual(uc["status"], "waiting_user")
        self.assertEqual(chara_bridge.load_req(rid)["status"], "waiting_user")
        self.assertTrue(chara_bridge.load_connection_state()["agent_connected"])
        self.assertTrue(chara_bridge.load_connection_state()["agent_working"])

        pr_resume = chara_bridge.t_progress({"id": rid, "message": "再開します", "waiting_user": False})
        self.assertTrue(pr_resume["ok"])
        self.assertEqual(chara_bridge.load_req(rid)["status"], "working")

        # t_result (image + non-image file)
        img_src = Path(self._tmpdir.name) / "preview.png"
        img_src.write_bytes(PNG_1X1_BYTES)
        r_img = chara_bridge.t_result({"id": rid, "path": str(img_src), "label": "正面プレビュー"})
        self.assertTrue(r_img["ok"])
        self.assertTrue(r_img["shown_in_app"])

        glb_src = Path(self._tmpdir.name) / "model.glb"
        glb_src.write_bytes(b"glTF\x02\x00\x00\x00")
        r_glb = chara_bridge.t_result({"id": rid, "path": str(glb_src), "label": "出力GLB"})
        self.assertTrue(r_glb["ok"])
        self.assertTrue(r_glb["shown_in_app"])

        vrm_src = Path(self._tmpdir.name) / "avatar.vrm"
        vrm_src.write_bytes(b"glTF\x02\x00\x00\x00")
        r_vrm = chara_bridge.t_result({"id": rid, "path": str(vrm_src), "label": "出力VRM"})
        self.assertTrue(r_vrm["ok"])
        self.assertTrue(r_vrm["shown_in_app"])

        blend_src = Path(self._tmpdir.name) / "work.blend"
        blend_src.write_bytes(b"BLENDER")
        r_blend = chara_bridge.t_result({"id": rid, "path": str(blend_src), "label": "作業Blend"})
        self.assertTrue(r_blend["ok"])
        self.assertFalse(r_blend["shown_in_app"])

        # t_credits (backend split: mcp + infheart + auto-decrement mcp_balance)
        cr = chara_bridge.t_credits(
            {"id": rid, "balance": 500, "used": 40, "kind": "model", "count": 1, "model": "P2.0", "backend": "mcp"}
        )
        self.assertTrue(cr["ok"])
        self.assertEqual(cr["credits"]["mcp_balance"], 500.0)
        self.assertEqual(chara_bridge.load_req(rid)["credits_used_mcp"], 40.0)

        cr_dec = chara_bridge.t_credits(
            {"id": rid, "used": 130, "kind": "model", "count": 1, "backend": "mcp"}
        )
        self.assertTrue(cr_dec["ok"])
        self.assertEqual(cr_dec["credits"]["mcp_balance"], 370.0)

        cr_ih = chara_bridge.t_credits(
            {"id": rid, "balance": 2300, "used": 15, "kind": "image", "count": 1, "backend": "infheart"}
        )
        self.assertTrue(cr_ih["ok"])
        self.assertEqual(cr_ih["credits"]["balance"], 2300.0)
        self.assertEqual(chara_bridge.load_req(rid)["credits_used_infheart"], 15.0)

        # update_project_progress & t_complete auto-check
        tool_map_upd = {n: fn for n, _, _, fn in chara_bridge.TOOLS}
        self.assertIn("update_project_progress", tool_map_upd)
        up_res = tool_map_upd["update_project_progress"](
            {
                "step": 3,
                "checked_indices": [0, 2],
                "diag_updates": {
                    "mesh": {"status": "済", "note": "OK"},
                    "chin": {"status": "済", "note": "H/W OK"},
                },
            }
        )
        self.assertTrue(up_res["ok"])
        proj = json.loads(chara_bridge.PROJECT.read_text(encoding="utf-8"))
        self.assertTrue(proj["checks"]["3"][0])
        self.assertTrue(proj["checks"]["3"][2])
        self.assertEqual(proj["diag"]["mesh"]["status"], "済")
        self.assertEqual(proj["diag"]["chin"]["status"], "済")
        self.assertEqual(proj["diag"]["chin"]["note"], "H/W OK")

        # t_complete with check_all
        comp = chara_bridge.t_complete(
            {"id": rid, "summary": "5項目診断完了", "check_all": True, "diag_updates": {"eye": {"status": "済"}}}
        )
        self.assertTrue(comp["ok"])
        self.assertEqual(chara_bridge.load_req(rid)["status"], "done")
        proj2 = json.loads(chara_bridge.PROJECT.read_text(encoding="utf-8"))
        self.assertTrue(all(proj2["checks"]["3"]))
        self.assertEqual(proj2["diag"]["eye"]["status"], "済")

        # t_fail on second request
        req2 = chara_bridge.create_request({"step": 4, "title": "失敗ケース"})
        fl = chara_bridge.t_fail({"id": req2["id"], "reason": "テスト失敗"})
        self.assertTrue(fl["ok"])
        self.assertEqual(chara_bridge.load_req(req2["id"])["status"], "error")

        # report_connection_status + t_wait tripo_check_needed
        w1 = chara_bridge.t_wait({"timeout_seconds": 0})
        self.assertTrue(w1.get("tripo_check_needed"))

        tool_map = {n: fn for n, _, _, fn in chara_bridge.TOOLS}
        self.assertIn("report_connection_status", tool_map)
        rc = tool_map["report_connection_status"](
            {"agent_name": "Antigravity", "tripo_state": "ready", "tripo_note": "OK", "credits": 777}
        )
        self.assertTrue(rc.get("ok"))
        cs = chara_bridge.load_connection_state()
        self.assertFalse(cs["agent_connected"])
        self.assertEqual(cs["agent_state"], "stopped")
        self.assertEqual(cs["tripo_state"], "ready")
        self.assertEqual(cs["agent_name"], "Antigravity")
        self.assertEqual(chara_bridge.load_credits()["balance"], 777.0)

        # Fresh WAIT_HB -> listening
        chara_bridge.write_json(chara_bridge.WAIT_HB, {"t": 1e12, "pid": 12345})
        cs_listen = chara_bridge.load_connection_state()
        self.assertTrue(cs_listen["wait_active"])
        self.assertTrue(cs_listen["agent_connected"])
        self.assertEqual(cs_listen["agent_state"], "listening")
        chara_bridge.WAIT_HB.unlink()

        # Codex detection via agent_name
        tool_map["report_connection_status"]({"agent_name": "Codex", "tripo_state": "ready"})
        cs_codex = chara_bridge.load_connection_state()
        self.assertTrue(cs_codex["is_codex"])

        w2 = chara_bridge.t_wait({"timeout_seconds": 0})
        self.assertFalse(w2.get("tripo_check_needed"))

    def test_outline_comparison(self):
        img = Path(self._tmpdir.name) / "ink.png"
        img.write_bytes(PNG_1X1_BYTES)
        req = chara_bridge.create_request({"step": 4, "type": "blender_only",
            "plan": {"step4_sub": "4-4", "outlineReview": "paired-images-v1"}})
        rid = req["id"]
        def put(label):
            chara_bridge.t_result({"id": rid, "path": str(img), "label": label})
        def finish():
            return chara_bridge.t_complete({"id": rid, "summary": "checked"})
        with self.assertRaisesRegex(ValueError, "outline-on"):
            finish()
        put("[outline-on] Front")
        put("[outline-off] Front")
        with self.assertRaisesRegex(ValueError, "outline-on"):
            finish()
        img.write_bytes(PNG_1X1_BYTES + b"another snapshot")
        put("[outline-off] Side")
        with self.assertRaisesRegex(ValueError, "outline-on"):
            finish()
        put("[outline-off] Front")
        self.assertTrue(finish()["ok"])

    def test_step4_substep_and_full_check_counts(self):
        dummy_img = Path(self._tmpdir.name) / "step4_result.png"
        dummy_img.write_bytes(PNG_1X1_BYTES)
        # 4-3 sub-step request with check_all=True marks only index 8
        req_sub = chara_bridge.create_request(
            {
                "step": 4,
                "type": "step",
                "title": "Step 4-3",
                "plan": {"step4_sub_check_indices": [8]},
            }
        )
        chara_bridge.t_result({"id": req_sub["id"], "path": str(dummy_img), "label": "4-3 check"})
        comp_sub = chara_bridge.t_complete({"id": req_sub["id"], "summary": "4-3 done", "check_all": True})
        self.assertTrue(comp_sub["ok"])
        proj_sub = json.loads(chara_bridge.PROJECT.read_text(encoding="utf-8"))
        checks4_sub = proj_sub["checks"]["4"]
        self.assertEqual(len(checks4_sub), 9)
        self.assertEqual(checks4_sub, [False, False, False, False, False, False, False, False, True])

        shader = chara_bridge.create_request({"step": 4, "type": "blender_only", "plan": {"step4_sub": "4-4"}})
        chara_bridge.t_result({"id": shader["id"], "path": str(dummy_img), "label": "4-4 check"})
        chara_bridge.t_complete({"id": shader["id"], "summary": "4-4 done", "check_all": True})
        project = json.loads(chara_bridge.PROJECT.read_text(encoding="utf-8"))
        self.assertEqual(project["checks"]["4"], [False] * 8 + [True] * 3)

        # Full Step 4 now includes the shader checks.
        req_full = chara_bridge.create_request(
            {
                "step": 4,
                "type": "step",
                "title": "Step 4 Full",
                "plan": {"goal": "Complete Step 4"},
            }
        )
        chara_bridge.t_result({"id": req_full["id"], "path": str(dummy_img), "label": "step4 check"})
        comp_full = chara_bridge.t_complete({"id": req_full["id"], "summary": "Step 4 done", "check_all": True})
        self.assertTrue(comp_full["ok"])
        proj_full = json.loads(chara_bridge.PROJECT.read_text(encoding="utf-8"))
        self.assertEqual(proj_full["checks"]["4"], [True] * 11)


class TestInfHeartConnection(_IsolatedDataMixin, unittest.TestCase):
    def setUp(self):
        self._isolate_data()
        self.state = {
            "token": "test-ih-token",
            "init_count": 0,
            "tool_count": 0,
            "sessions": set(),
            "used_sids": [],
            "force_fail": False,
        }
        st = self.state

        class MockMCPHandler(BaseHTTPRequestHandler):
            def log_message(self, _fmt, *_args):
                return

            def _send_json(self, code, payload, extra_headers=None):
                body = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                for k, v in (extra_headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                if self.headers.get("Authorization") != f"Bearer {st['token']}":
                    self._send_json(401, {"error": "Unauthorized"})
                    return
                n = int(self.headers.get("Content-Length", "0"))
                req = json.loads(self.rfile.read(n).decode("utf-8"))
                method = req.get("method")
                rid = req.get("id")
                if method == "initialize":
                    st["init_count"] += 1
                    sid = f"sess-{st['init_count']}"
                    st["sessions"].add(sid)
                    self._send_json(
                        200,
                        {"jsonrpc": "2.0", "id": rid, "result": {"protocolVersion": "2025-06-18"}},
                        {"Mcp-Session-Id": sid},
                    )
                    return
                if method == "notifications/initialized":
                    sid = self.headers.get("Mcp-Session-Id", "")
                    if sid not in st["sessions"]:
                        self._send_json(404, {"error": "Unknown session"})
                        return
                    self.send_response(202)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if method == "tools/call":
                    if st["force_fail"]:
                        self._send_json(503, {"error": "Blender busy"})
                        return
                    sid = self.headers.get("Mcp-Session-Id", "")
                    if sid not in st["sessions"]:
                        self._send_json(404, {"error": "Unknown session"})
                        return
                    st["tool_count"] += 1
                    st["used_sids"].append(sid)
                    text = json.dumps({"account": {"logged_in": True, "credits": 123.0}})
                    self._send_json(
                        200,
                        {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": text}]}},
                    )
                    return
                self._send_json(404, {"error": "Unknown method"})

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), MockMCPHandler)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_srv)

        self.port = self.srv.server_address[1]
        chara_bridge.IH_CONN.write_text(
            json.dumps({"endpoint": f"http://127.0.0.1:{self.port}/mcp", "token": st["token"]}),
            encoding="utf-8",
        )

    def _stop_srv(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.thread.join(timeout=2)

    def test_session_reuse_and_auto_reinit_on_404(self):
        for _ in range(3):
            out = chara_bridge.infheart_call("get_infheartos_capabilities")
            self.assertEqual(out["account"]["credits"], 123.0)
        self.assertEqual(self.state["init_count"], 1)
        self.assertEqual(self.state["tool_count"], 3)
        self.assertEqual(self.state["used_sids"], ["sess-1", "sess-1", "sess-1"])

        # Drop session on server -> automatic 404 recovery with single re-initialize
        self.state["sessions"].clear()
        out2 = chara_bridge.infheart_call("get_infheartos_capabilities")
        self.assertEqual(out2["account"]["credits"], 123.0)
        self.assertEqual(self.state["init_count"], 2)
        self.assertEqual(self.state["tool_count"], 4)
        self.assertEqual(self.state["used_sids"][-1], "sess-2")

    def test_status_cache_ttl_and_grace_hysteresis(self):
        orig_addon = chara_bridge.infheart_addon
        orig_blender = chara_bridge.find_blender
        chara_bridge.infheart_addon = lambda: Path("C:/Fake/InfHeartOS")
        chara_bridge.find_blender = lambda: Path("C:/Fake/blender.exe")
        self.addCleanup(lambda: setattr(chara_bridge, "infheart_addon", orig_addon))
        self.addCleanup(lambda: setattr(chara_bridge, "find_blender", orig_blender))

        st1 = chara_bridge.infheart_status()
        self.assertEqual(st1["state"], "ready")
        self.assertEqual(st1["credits"], 123.0)
        self.assertEqual(self.state["tool_count"], 1)

        # Cached within 15s TTL
        st2 = chara_bridge.infheart_status()
        self.assertEqual(st2["state"], "ready")
        self.assertEqual(self.state["tool_count"], 1)

        # force=True bypasses cache
        st3 = chara_bridge.infheart_status(force=True)
        self.assertEqual(st3["state"], "ready")
        self.assertEqual(self.state["tool_count"], 2)

        # Temporary failure stays ready (reconnecting=True) for 1st & 2nd failure, then stopped on 3rd
        self.state["force_fail"] = True
        chara_bridge.IH["cache_at"] = time.time() - 20.0
        f1 = chara_bridge.infheart_status()
        self.assertEqual(f1["state"], "ready")
        self.assertTrue(f1.get("reconnecting"))

        chara_bridge.IH["cache_at"] = time.time() - 10.0
        f2 = chara_bridge.infheart_status()
        self.assertEqual(f2["state"], "ready")
        self.assertTrue(f2.get("reconnecting"))

        chara_bridge.IH["cache_at"] = time.time() - 10.0
        f3 = chara_bridge.infheart_status()
        self.assertEqual(f3["state"], "stopped")
        self.assertTrue(f3.get("reason"))


class TestAuditGatesAndRefactoring(_IsolatedDataMixin, unittest.TestCase):
    def detail_fixture(self,req,doc):
        import hashlib
        tmp=chara_bridge.req_dir(req["id"])/"lids.mp4"
        tmp.write_bytes(b"lids")
        chara_bridge.t_result({"id":req["id"],"path":str(tmp),"label":"[eye-lids]"})
        audit=dict(schema="lida.model-tools.report.v1",command="eye-audit",status="ok",input={"sha256":doc["model_sha256"]},
                   eyes={},eyelashes={},eye_materials=[],highlight_materials=[],mechanical=dict(finding_count=0),
                   eye_issues=[],eyelash_issues=[],material_and_layer_issues=[],findings=[])
        x=doc["eye_detail"]=dict(model_sha256=doc["model_sha256"],video_sha256=hashlib.sha256(tmp.read_bytes()).hexdigest(),
             stage=req.get("title") if req.get("title") in ("8-1A","8-1C") else "8-1A",sides={},synced=True,hair_off=True,
             lashes_off_id=True,lid_wall_id=True,line_reviewed=True,colors_checked=True)
        for side in "LR":
            eye,lash,point="eye"+side,"lash"+side,"point"+side
            audit["eyes"][eye]={}
            audit["eyelashes"][lash]=dict(face_count=20,inward_faces=0,backward_faces=0,downward_faces=8,degenerate_faces=0)
            audit["eye_materials"].append(dict(object=eye,material="white",has_image_texture=True))
            audit["highlight_materials"].append(dict(object=point,alpha_linked=True))
            series=[]
            for i,row in enumerate(doc["eye_orbit"]["samples"]):
                blink=int(side=="L") if i==5 else int(side=="R") if i==7 else row[2]
                series.append([i,blink,0,0,0,0,int(blink<1),0,int(blink<1)])
            x["sides"][side]=dict(eye=eye,lash=lash,glint=point,sclera="white",mask_verified=True,line_defects=0,
                   line_review="smooth",normal_review="tilt",depth_review="clear",paired_rays=12,min_shadow_gap_mm=.1,frames=series)
        return audit

    @patch.object(chara_bridge,"_orbit_media",return_value=(37,30,1920,1080))
    def test_eye_detail(self,media):
        from copy import deepcopy
        for stage in ("8-1A","8-1C"):
            plan={"step8_sub":stage}
            req=chara_bridge.create_request({"step":8,"title":stage,"plan":plan})
            doc=json.loads(Path(self.face_fixture(req)[0]["report_path"]).read_text())
            audit=self.orbit_fixture(req,doc)
            req=chara_bridge.load_req(req["id"])
            def check(d,a):
                chara_bridge._check_facial_review(req,plan,[d,a])
            check(doc,audit)
            for k in ("synced","lashes_off_id","video_sha256","stage","model_sha256","line_reviewed","sides"):
                bad=deepcopy(doc)
                del bad["eye_detail"][k]
                with self.assertRaisesRegex(ValueError,"eye-detail"):check(bad,audit)
            for col in (0,1,2,3,4,5,7,8):
                bad=deepcopy(doc)
                bad["eye_detail"]["sides"]["L"]["frames"][5][col]=.5 if col==1 else 3
                with self.assertRaisesRegex(ValueError,"eye-detail"):check(bad,audit)
            for k,v in (("frames",[]),("line_defects",1),("line_review",""),("mask_verified",False),("paired_rays",0),("min_shadow_gap_mm",-1)):
                bad=deepcopy(doc)
                bad["eye_detail"]["sides"]["R"][k]=v
                with self.assertRaisesRegex(ValueError,"eye-detail"):check(bad,audit)
            for k,v in (("eye_materials","has_image_texture"),("highlight_materials","alpha_linked")):
                bad=deepcopy(audit)
                bad[k][0][v]=False
                with self.assertRaisesRegex(ValueError,"eye-detail"):check(doc,bad)
            warn=deepcopy(audit)
            warn["eyelash_issues"]=[dict(code="eyelash_inverted_normals",object="lashL",inverted_faces=8)]
            warn["material_and_layer_issues"]=[dict(code="highlight_behind_shadow",object="pointL")]
            warn.update(findings=warn["eyelash_issues"]+warn["material_and_layer_issues"],status="findings",mechanical=dict(finding_count=2))
            check(doc,warn)
            source=chara_bridge.req_dir(req["id"])/"warnings.json"
            source.write_text(json.dumps(warn))
            raw=[dict(tool="eye-audit",report_path=str(source),exit_code=2)]
            with self.assertRaises(ValueError):chara_bridge._validate_audit_evidence(raw)
            self.assertEqual(chara_bridge._validate_audit_evidence(raw,eye_review=True)[1],[warn])
            warn["eyelashes"]["lashL"]["inward_faces"]=1
            with self.assertRaisesRegex(ValueError,"eye-detail"):check(doc,warn)
            # A measured problem may stay only when the reviewer recorded it as invisible.
            hidden=deepcopy(doc)
            hidden["eye_detail"]["sides"]["L"]["frames"][5][2]=1
            with self.assertRaisesRegex(ValueError,"eye_detail L"):check(hidden,audit)
            hidden["reference_review"]["minimum"]["accepted"]=[dict(finding="eye_detail L",reason="behind the lashes",compare=["[compare] sheet"])]
            check(hidden,audit)
            hidden["eye_detail"]["sides"]["R"]["frames"][5][2]=1
            with self.assertRaisesRegex(ValueError,"eye_detail R"):check(hidden,audit)
            warn["findings"][1]["code"]="highlight_alpha_unlinked"
            source.write_text(json.dumps(warn))
            with self.assertRaises(ValueError):chara_bridge._validate_audit_evidence(raw,eye_review=True)

    def orbit_fixture(self,req,doc):
        import hashlib
        folder=chara_bridge.req_dir(req["id"])
        samples=[[a, 15 if a>70 else -15 if a<-70 else 0, 1 if a==45 else .5 if a==40 else 0,abs(a)/90,0] for a in range(-90,91,5)]
        for row in samples:row[1]=round(row[0]/6,3)
        samples[5][2]=samples[7][2]=1
        videos={}
        for name in ("eye-orbit","eye-orbit-hair"):
            tmp=folder/(name+".mp4")
            tmp.write_bytes(name.encode())
            label="["+name+"]"
            chara_bridge.t_result({"id":req["id"],"path":str(tmp),"label":label})
            videos[label]=hashlib.sha256(tmp.read_bytes()).hexdigest()
        doc["eye_orbit"]=dict(model_sha256=doc["model_sha256"],samples=samples,matched=True,reviewed=True,
            review="compared both sweeps",fps=30,videos=videos)
        return self.detail_fixture(req,doc)

    @patch.object(chara_bridge,"_orbit_media",return_value=(37,30,1920,1080))
    def test_eye_orbit(self,media):
        import copy
        plan={"step8_sub":"8-1A"}
        for sub in ["8-1A","8-1B","8-1C"]:
            pol=chara_bridge._policies.build_agent_policies({"step":8},{"step8_sub":sub})
            self.assertEqual("[eye-orbit]" in pol["face_review_policy"],sub!="8-1B")
        r=chara_bridge.create_request({"step":8,"title":"orbit","plan":plan})
        d=json.loads(Path(self.face_fixture(r)[0]["report_path"]).read_text())
        audit={}
        def check(doc):
            chara_bridge._check_facial_review(chara_bridge.load_req(r["id"]),plan,[doc,audit])
        for edit in (dict(step_free=False),dict(view_disabled=False),dict(L90=""),dict(R90=""),dict(wall_id=False),dict(clay=False),
                     dict(model_sha256="stale"),dict(video_sha256="wrong"),dict(yaw=[0]*37)):
            with self.assertRaisesRegex(ValueError,"eye-base"):check(dict(d,eye_base=dict(d["eye_base"],**edit)))
        for flag in (False,True):
            plan42=dict(step4_sub="4-2",convexEye=flag)
            self.assertIn("[eye-base]",chara_bridge._policies.build_agent_policies({"step":4},plan42)["face_review_policy"])
            with self.assertRaisesRegex(ValueError,"eye-base"):
                chara_bridge._check_facial_review(dict(chara_bridge.load_req(r["id"]),step=4),plan42,[dict(d,eye_base=None)])
        with self.assertRaisesRegex(ValueError,"eye-orbit"):check(d)
        audit=self.orbit_fixture(r,d)
        check(d)
        for field,value in (("reviewed",False),("matched",False),("model_sha256","stale"),("videos",{}),("fps",24)):
            bad=copy.deepcopy(d)
            bad["eye_orbit"][field]=value
            with self.assertRaisesRegex(ValueError,"eye-orbit"):check(bad)
        for index in range(5):
            bad=copy.deepcopy(d)
            for row in bad["eye_orbit"]["samples"]:row[index]=0 if index!=4 else 1
            with self.assertRaisesRegex(ValueError,"eye-orbit"):check(bad)
        bad=copy.deepcopy(d)
        bad["eye_orbit"]["samples"][9][0]=50
        with self.assertRaisesRegex(ValueError,"eye-orbit"):check(bad)
        bad=copy.deepcopy(d)
        bad["eye_orbit"]["samples"][17:20]=[[0,0,0,0,0]]*20
        with self.assertRaisesRegex(ValueError,"eye-orbit"):check(bad)
        media.side_effect=[(37,30,1920,1080),(38,30,1920,1080)]
        with self.assertRaisesRegex(ValueError,"eye-orbit"):check(d)
        media.side_effect=ValueError("eye-orbit: bad stream")
        with self.assertRaisesRegex(ValueError,"eye-orbit"):check(d)

    @patch.object(chara_bridge,"_orbit_media",return_value=(37,30,1920,1080))
    def test_phase_order(self,media):
        with self.assertRaises(ValueError):
            chara_bridge.t_update_progress({"step":8,"checked_indices":[1,5,6]})
        def finish(phase):
            req=chara_bridge.create_request({"step":8,"title":phase,"plan":{"step8_sub":phase}})
            ev=self.face_fixture(req)
            report=Path(ev[0]["report_path"])
            doc=json.loads(report.read_text())
            audit=self.orbit_fixture(req,doc) if phase in ("8-1A","8-1C") else None
            if phase=="8-1A":del doc["jaw"]
            if phase=="8-1B":del doc["eyes"]
            report.write_text(json.dumps(doc))
            other=report.parent/"audit.json"
            other.write_text('{"status":"ok"}')
            if audit:
                eye=report.parent/"eye.json"
                eye.write_text(json.dumps(audit))
                ev.append(dict(tool="eye-audit",exit_code=0,report_path=str(eye)))
            ev.append(dict(tool="shape_key_sweep",exit_code=0,report_path=str(other)))
            return chara_bridge.t_complete({"id":req["id"],"check_all":True,"audit_evidence":ev})
        with self.assertRaisesRegex(ValueError,"8-1A"):finish("8-1B")
        finish("8-1A")
        with self.assertRaisesRegex(ValueError,"8-1B"):finish("8-1C")
        finish("8-1B")
        finish("8-1C")
        self.assertTrue(all(json.loads(chara_bridge.PROJECT.read_text())["checks"]["8"][:7]))
        finish("8-1A")
        self.assertFalse(json.loads(chara_bridge.PROJECT.read_text())["checks"]["8"][5])

    def test_face_gate(self):
        import copy
        plan=dict(step8_sub="8-1",expressionStyle="cel")
        req=chara_bridge.create_request({"step":8,"plan":plan})
        ev=self.face_fixture(req)
        req=chara_bridge.load_req(req["id"])
        report=json.loads(Path(ev[0]["report_path"]).read_text())
        check=chara_bridge._check_facial_review
        check(req,plan,[report])
        with self.assertRaises(ValueError):
            check(req,dict(plan,step8_sub="8-1C"),[dict(report,combined=dict(report["combined"],overlap_mm=2.90))])
        with self.assertRaises(ValueError):check(req,plan,[])
        for key,val in (("upper_mm",2.61),("deg",0),("gap_mm",0),("chin_mm",float("nan")),("follow_error_mm",1)):
            d=copy.deepcopy(report)
            d["jaw"]["bone"][4][key]=val
            with self.assertRaises(ValueError):check(req,plan,[d])
        for edit in [dict(images={}),dict(eyes_checked=False),dict(model_sha256="a"*64),dict(poses={}),dict(eyes={})]:
            with self.assertRaises(ValueError):check(req,plan,[dict(report,**edit)])
        with self.assertRaises(ValueError):check(dict(req,results=req["results"][:-3]),plan,[report])


    def setUp(self):
        self._isolate_data()

    def test_quality_audit_gates_and_8_point_diagnostics(self):
        # Step 1 should not receive Step 4/8/10 audit gates or facial/parts noise
        req1 = chara_bridge.create_request({"step": 1, "title": "デザイン案"})
        fa1 = chara_bridge.for_agent(req1)
        self.assertEqual(fa1.get("active_audit_gates"), [])
        self.assertNotIn("quality_audit_gates", fa1)
        self.assertNotIn("facial_staged_policy", fa1)
        self.assertNotIn("parts_policy", fa1)
        self.assertIn("image_audit_policy", fa1)

        # Step 4-1: neck-audit + 5-joint hollow audit
        req41 = chara_bridge.create_request({"step": 4, "title": "4-1 首結合", "plan": {"step4_sub": "4-1"}})
        fa41 = chara_bridge.for_agent(req41)
        gates41 = fa41.get("quality_audit_gates", "")
        self.assertIn("neck-audit", gates41)
        self.assertIn("裸首状態", gates41)
        self.assertIn("着衣状態", gates41)
        self.assertIn("2モード", gates41)
        self.assertNotIn("eye-audit", gates41)
        self.assertNotIn("poly-optimize", gates41)

        # Step 4-2: 4-layer eye modeling only (eyelashes & bangs locked/protected, eyelash rebuild deferred to Step 8)
        req42 = chara_bridge.create_request({"step": 4, "title": "4-2 眼球", "plan": {"step4_sub": "4-2"}})
        fa42 = chara_bridge.for_agent(req42)
        gates42 = fa42.get("quality_audit_gates", "")
        gate_ids42 = [g["id"] for g in fa42.get("active_audit_gates", [])]
        self.assertIn("step4_2_eye_audit", gate_ids42)
        self.assertIn("face-form.md", chara_bridge.STEP_DEFAULT_REFS["4-2"])
        for keyword in ("眼球全体", "顎ライン", "目尻だけ", "plan.faceFormMode"):
            self.assertIn(keyword, gates42)
        self.assertNotIn("step8_eyelash_rebuild_audit", gate_ids42)
        for kw in (
            "4層立体眼球モデリング",
            "eye-audit",
            "L4ハイライト黒化防止",
            "Principled BSDF",
            "Mix Shader",
            "旧目メッシュ",
            "新規プロシージャル描画禁止",
            "plan.irisShape",
            "白目から色が連続する眼窩内壁",
            "socket_material_contrast",
            "--socket-objects",
            "二重ハイライト防止",
            "ロック・保護",
            "Step 8 へ集約",
        ):
            self.assertIn(kw, gates42)
        self.assertNotIn("neck-audit", gates42)
        self.assertNotIn("poly-optimize", gates42)

        # Step 5: rig-audit knee hinge / toe roll / canonical diag key "bone"
        req5 = chara_bridge.create_request({"step": 5, "title": "リグ・ボーン監査"})
        fa5 = chara_bridge.for_agent(req5)
        gates5 = fa5.get("quality_audit_gates", "")
        gate_ids5 = [g["id"] for g in fa5.get("active_audit_gates", [])]
        self.assertIn("step5_rig_hinge_audit", gate_ids5)
        self.assertIn("layer_motion_review", gate_ids5)
        for stage in (5, 7, 10):
            self.assertIn("secondary-motion.md", chara_bridge.STEP_DEFAULT_REFS[stage])
        for kw in ("rig-audit", "knee_hinge_inverted", "toe_roll_sideways", '"bone"'):
            self.assertIn(kw, gates5)
        self.assertNotIn("step4_2_eye_audit", gate_ids5)
        self.assertNotIn("step8_eyelash_rebuild_audit", gate_ids5)

        # Step 6: lida_hand_rig.py audit gate + model-tools.md in STEP_DEFAULT_REFS[6]
        req6 = chara_bridge.create_request({"step": 6, "title": "手・指リグ監査"})
        fa6 = chara_bridge.for_agent(req6)
        gates6 = fa6.get("quality_audit_gates", "")
        gate_ids6 = [g["id"] for g in fa6.get("active_audit_gates", [])]
        self.assertIn("step6_hand_rig_audit", gate_ids6)
        for kw in ("lida_hand_rig.py", "--z-toward palm", "thumb.gap_mm", "collapsed_faces_max", "左右両手", '"hand"'):
            self.assertIn(kw, gates6)
        self.assertIn("model-tools.md", chara_bridge.STEP_DEFAULT_REFS[6])
        ref_names6 = [Path(p).name for p in fa6.get("skill_reference_paths", [])]
        self.assertIn("model-tools.md", ref_names6)
        self.assertIn("hand-rig.md", ref_names6)

        # Step 8: side profile + 1:1 macro + packed texture UV bleed + eyelash rebuild (no WebGL/neck/poly noise)
        req8 = chara_bridge.create_request({"step": 8, "title": "表情監査"})
        fa8 = chara_bridge.for_agent(req8)
        self.assertNotIn("quality_audit_gates", fa8)  # Same rules as active_audit_gates.
        gates8 = "".join(g["rule"] for g in fa8["active_audit_gates"])
        gate_ids8 = [g["id"] for g in fa8.get("active_audit_gates", [])]
        self.assertIn("step8_eyelash_rebuild_audit", gate_ids8)
        self.assertNotIn("step4_2_eye_audit", gate_ids8)
        for kw in (
            "真横90°",
            "顎段差",
            "1:1等倍・非クロップ",
            "両目端〜端",
            "パック済みテクスチャ先祖返り",
            "極小UV三角形",
            "eye-audit --eyelash",
            "旧3Dまつ毛突起",
            "単色肌色ベタ塗り禁止",
            "強引な頂点クランプ禁止",
            "rim_pts",
            "スプライン密着",
            "裏返り0",
            "全表情",
        ):
            self.assertIn(kw, gates8)
        self.assertNotIn("WebGL", gates8)
        self.assertNotIn("neck-audit", gates8)
        self.assertNotIn("poly-optimize", gates8)
        self.assertIn("facial_staged_policy", fa8)
        # Step 8 default refs include eye-modeling.md
        ref_names8 = [Path(p).name for p in fa8.get("skill_reference_paths", [])]
        self.assertIn("eye-modeling.md", ref_names8)
        for sub8 in ("8-1", "8-2"):
            self.assertIn("eye-modeling.md", chara_bridge.STEP_DEFAULT_REFS[sub8])

        # Step 10: WebGL viewer + poly-optimize
        req10 = chara_bridge.create_request({"step": 10, "title": "最終確認"})
        fa10 = chara_bridge.for_agent(req10)
        gates10 = fa10.get("quality_audit_gates", "")
        self.assertIn("WebGL", gates10)
        self.assertIn("視線追従", gates10)
        self.assertIn("poly-optimize", gates10)
        self.assertIn("完全保護", gates10)
        self.assertIn("LW_StrandUV", gates10)
        self.assertNotIn("真横90°", gates10)
        self.assertEqual(chara_bridge.STEP_CHECK_COUNTS[4], 11)
        self.assertEqual(chara_bridge.STEP_CHECK_COUNTS[10], 6)

        expected_keys = ("mesh", "chin", "penetration", "material", "bone", "hand", "eye", "expression")
        self.assertEqual(chara_bridge.DIAG_KEYS, expected_keys)
        upd_tool = next(d for n, d, _, _ in chara_bridge.TOOLS if n == "update_project_progress")
        self.assertIn("8-point", upd_tool)

        diag_payload = {k: {"status": "ok", "note": f"{k}-ok"} for k in expected_keys}
        diag_payload["unknown_key"] = {"status": "ng", "note": "ignored"}
        res = chara_bridge.t_update_progress({"step": 8, "diag_updates": diag_payload})
        for k in expected_keys:
            self.assertEqual(res["diag"][k]["status"], "ok")
        self.assertNotIn("unknown_key", res["diag"])

    def motion_fixture(self):
        import bridge_rig_motion as motion
        import hashlib
        folder = Path(self._tmpdir.name)
        source = dict(sha256="a"*64, unchanged_after_command=True)
        static = dict(command="rig-audit", status="inspected", input=source, rig="Rig",
                      mechanical=dict(finding_count=0, findings=[]), meshes={"Body": {}},
                      humanoid_mapping={"source": dict(sha256="b"*64)})
        report = dict(command="rig-motion", schema=motion.SCHEMA, status="inspected", findings=[],
                      finding_count=0, input=source, map_sha256="b"*64, rig="Rig", objects=["Body"],
                      steps=4, cases={}, bones={k: k for k in motion.BONES},
                      probe_count=dict.fromkeys(motion.BONES, 6), limits_mm=dict.fromkeys(motion.BONES, 8))
        for name in motion.CASES:
            frames = []
            for i in range(17):
                t = min(i % 8, 8 - i % 8)/4
                frames.append(dict(phase=int(i>=8), amount=t, return_mm=0, edges={},
                                   turns_deg=dict.fromkeys(motion.BONES, 60*t),
                                   rotations=dict.fromkeys(motion.BONES, [0, 15]),
                                   tracking={k: dict(median_mm=0, peak_mm=1, vertex=["Body", 0])
                                             for k in motion.BONES}))
            report["cases"][name] = frames
        review = dict(command="rig-motion-review", status="ok", model_sha256=source["sha256"],
                      playback="walk and turn 0-10s", case_notes={k: k+" check at peak" for k in motion.CASES})
        evidence = []
        for doc in (static, report, review):
            path = folder / (doc["command"] + ".json")
            path.write_text(json.dumps(doc), encoding="utf8")
            if doc is report:
                review["motion_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            evidence.append(dict(tool=doc["command"], exit_code=0, report_path=str(path)))
        return evidence

    def test_motion_gate_needs_matching_coverage_and_playback(self):
        evidence = self.motion_fixture()
        tools = chara_bridge._required_audit_tools_for_request({"step": 5}, {})
        entries, docs = chara_bridge._validate_audit_evidence(evidence)
        check = chara_bridge._verify_required_audit_tools
        check(tools, entries, docs)
        with self.assertRaises(ValueError):
            check(tools, entries[:1], docs[:1])
        for bad in ({"model_sha256": "f"*64}, {"playback": ""}, {"status": "pending"},
                    {"motion_sha256": "e"*64}, {"case_notes": {}}):
            with self.assertRaises(ValueError):
                check(tools, entries, docs[:2] + [dict(docs[2], **bad)])
        for bad in ({"cases": {}}, {"map_sha256": "c"*64}, {"objects": ["Other"]}):
            with self.assertRaises(ValueError):
                check(tools, entries, [docs[0], dict(docs[1], **bad), docs[2]])
        for key, value in (("return_mm", 1), ("amount", 1), ("tracking", {}), ("rotations", {})):
            row = docs[1]["cases"]["spread"][0]
            with patch.dict(row, {key: value}), self.assertRaises(ValueError):
                check(tools, entries, docs)
        docs[1]["cases"]["left_wrist"][4]["turns_deg"]["leftHand"] = 0
        with self.assertRaises(ValueError):
            check(tools, entries, docs)
        for payload in (dict(check_all=True), dict(checked_indices=[7,8])):
            with self.assertRaises(ValueError):
                chara_bridge.t_update_progress(dict(step=5, **payload))

    def test_dynamic_checklist_length_bool_exclusion_and_step4_guard(self):
        # bool must not be coerced to int index 1
        res = chara_bridge.t_update_progress({"step": 2, "checked_indices": [True, False, 0]})
        self.assertEqual(res["checks"]["2"], [True])

        # plan.step_checklist length takes precedence over static STEP_CHECK_COUNTS
        custom_list = [f"item-{i}" for i in range(10)]
        req_s5 = chara_bridge.create_request({
            "step": 5,
            "title": "リグ検証",
            "plan": {
                "step_checklist": custom_list,
                # Even if leftover step4_sub_check_indices exists, step != 4 must ignore it
                "step4_sub_check_indices": [0, 1],
            },
        })
        dummy_img = Path(self._tmpdir.name) / "s5_result.png"
        dummy_img.write_bytes(PNG_1X1_BYTES)
        s5_rep = Path(self._tmpdir.name) / "s5_rig_audit.json"
        s5_rep.write_text(json.dumps({"status": "inspected", "mechanical": {"finding_count": 0, "findings": []}}), encoding="utf-8")
        chara_bridge.t_result({"id": req_s5["id"], "path": str(dummy_img), "label": "s5 check"})
        with self.assertRaises(ValueError):
            chara_bridge.t_complete({"id": req_s5["id"], "summary": "static only", "check_all": True,
                "audit_evidence": [{"tool": "rig-audit", "exit_code": 0, "report_path": str(s5_rep)}]})
        comp = chara_bridge.t_complete({
            "id": req_s5["id"],
            "summary": "done",
            "check_all": True,
            "audit_evidence": self.motion_fixture(),
        })
        self.assertEqual(comp["project_updated"]["checks"]["5"], [True] * 10)

    def test_no_private_absolute_paths_in_bridge_modules(self):
        import re

        bridge_dir = Path(chara_bridge.__file__).resolve().parent
        pattern = re.compile(r"[C-Z]:\\【|Users\\Lida", re.IGNORECASE)
        checked = 0
        for py in sorted(bridge_dir.glob("*.py")):
            checked += 1
            text = py.read_text(encoding="utf-8")
            self.assertIsNone(pattern.search(text), f"Private absolute path found in {py.name}")
        self.assertGreaterEqual(checked, 5)

    def test_legacy_v13_non_destructive_migration_and_external_ws_isolation(self):
        # Simulate default DATA/workspace mode by restoring PROJECT/REQS/REFS/SEEN to _DEFAULT_*
        orig_root = chara_bridge.ROOT
        orig_proj, orig_reqs, orig_refs, orig_seen = (
            chara_bridge.PROJECT,
            chara_bridge.REQS,
            chara_bridge.REFS,
            chara_bridge.SEEN,
        )
        try:
            with tempfile.TemporaryDirectory() as td:
                tdp = Path(td)
                # Adjacent 3DCharaMakeSkills-Lida makes workspace_root() return DATA / "workspace"
                (tdp / "3DCharaMakeSkills-Lida").mkdir(parents=True, exist_ok=True)
                chara_bridge.ROOT = tdp / "3DCharaMakeStudio"
                chara_bridge.ROOT.mkdir(parents=True, exist_ok=True)
                chara_bridge.PROJECT = chara_bridge._DEFAULT_PROJECT
                chara_bridge.REQS = chara_bridge._DEFAULT_REQS
                chara_bridge.REFS = chara_bridge._DEFAULT_REFS
                chara_bridge.SEEN = chara_bridge._DEFAULT_SEEN

                # Seed legacy v1.3 files directly under DATA
                legacy_proj = chara_bridge.DATA / "project.json"
                chara_bridge.write_json(legacy_proj, {"charaName": "LegacyHero", "activeStep": 5})
                legacy_req = chara_bridge.DATA / "requests" / "20261207-010203-abcd" / "request.json"
                chara_bridge.write_json(legacy_req, {"id": "20261207-010203-abcd", "step": 5, "status": "done", "title": "old"})

                # First load migrates non-destructively into DATA/workspace/.chara_studio/
                loaded = chara_bridge.load_project()
                self.assertTrue(loaded["exists"])
                self.assertEqual(loaded["state"]["charaName"], "LegacyHero")
                migrated_dir = chara_bridge.DATA / "workspace" / ".chara_studio"
                self.assertTrue((migrated_dir / "project.json").is_file())
                self.assertTrue((migrated_dir / ".migrated_v14").is_file())
                self.assertEqual(len(chara_bridge.all_reqs()), 1)
                # Original legacy files remain intact as backup
                self.assertTrue(legacy_proj.is_file())

                # Resetting does NOT re-migrate legacy files
                chara_bridge.reset_project()
                self.assertFalse(chara_bridge.load_project()["exists"])
                self.assertTrue(legacy_proj.is_file())

                # Switching to a brand-new external workspace_dir NEVER copies legacy DATA/project.json
                ext_ws = tdp / "new_chara_folder"
                ext_ws.mkdir(parents=True, exist_ok=True)
                chara_bridge.write_json(chara_bridge.SETTINGS, {"workspace_dir": str(ext_ws)})
                self.assertFalse(chara_bridge.load_project()["exists"])
                self.assertEqual(chara_bridge.all_reqs(), [])
        finally:
            chara_bridge.ROOT = orig_root
            chara_bridge.PROJECT = orig_proj
            chara_bridge.REQS = orig_reqs
            chara_bridge.REFS = orig_refs
            chara_bridge.SEEN = orig_seen

    def test_skill_reference_paths_and_resumed_wait_pickup(self):
        # 1-B: for_agent resolves existing plan.refs under detected skills/references and blocks traversal
        req = chara_bridge.create_request(
            {
                "step": 4,
                "title": "4-2 眼球",
                "plan": {
                    "refs": ["eye-modeling.md", "model-tools.md", "../SKILL.md", "nonexistent.md"],
                    "irisShape": "平ら（アニメ・VRM標準）",
                },
            }
        )
        fa = chara_bridge.for_agent(req, with_plan=True)
        ref_paths = fa.get("skill_reference_paths", [])
        names = [Path(rp).name for rp in ref_paths]
        self.assertEqual(names, ["eye-modeling.md", "model-tools.md"])
        for rp in ref_paths:
            self.assertTrue(Path(rp).is_file())
        self.assertIn("skill_reference_paths", fa.get("skill_read_rule", ""))

        # 1-D: waiting_user -> working resume is picked up once by t_wait
        w0 = chara_bridge.t_wait({"timeout_seconds": 0})
        self.assertEqual(w0["request"]["id"], req["id"])
        self.assertFalse(w0["resumed"])

        chara_bridge.t_confirm({"id": req["id"], "message": "虹彩比較を確認してください"})
        self.assertEqual(chara_bridge.load_req(req["id"])["status"], "waiting_user")

        # Simulate /api/resume transition
        r_obj = chara_bridge.load_req(req["id"])
        r_obj["status"] = "working"
        r_obj["resumed_at"] = time.time()
        r_obj["resume_pending"] = True
        r_obj["user_answer"] = "案Aで進めてください"
        chara_bridge.save_req(r_obj)

        w1 = chara_bridge.t_wait({"timeout_seconds": 0})
        self.assertIsNotNone(w1["request"])
        self.assertEqual(w1["request"]["id"], req["id"])
        self.assertTrue(w1["resumed"])
        self.assertEqual(w1["request"].get("user_answer"), "案Aで進めてください")

        # Second t_wait must not pick it up again
        w2 = chara_bridge.t_wait({"timeout_seconds": 0})
        self.assertIsNone(w2["request"])

    def test_step8_substeps_and_facial_staged_policy(self):
        self.assertEqual(chara_bridge.STEP_CHECK_COUNTS[8], 11)
        req81 = chara_bridge.create_request({
            "step": 8,
            "title": "8-1 基本表情",
            "plan": {
                "step8_sub": "8-1",
                "step8_sub_check_indices": [0, 1, 2, 3, 4, 5, 6],
                "step_checklist": [f"s8-{i}" for i in range(11)],
            },
        })
        fa = chara_bridge.for_agent(req81)
        pol = fa.get("facial_staged_policy", "")
        self.assertIn("8-1", pol)
        self.assertIn("8-2", pol)
        self.assertIn("①4層ボーン基盤", pol)
        self.assertIn("②目・眉系", pol)
        self.assertIn("③頬・鼻・顎系", pol)
        self.assertIn("④口・唇・舌系", pol)

        # 8-1 completion marks only 0..6 and leaves 7..10 unchecked
        dummy_img = Path(self._tmpdir.name) / "s8_result.png"
        dummy_img.write_bytes(PNG_1X1_BYTES)
        s8_sweep = Path(self._tmpdir.name) / "s8_sweep.json"
        s8_sweep.write_text(json.dumps({"status": "ok", "with_problems": 0}), encoding="utf-8")
        s8_eye = Path(self._tmpdir.name) / "s8_eye.json"
        s8_eye.write_text(json.dumps({"status": "inspected", "mechanical": {"finding_count": 0, "findings": []}}), encoding="utf-8")
        chara_bridge.t_result({"id": req81["id"], "path": str(dummy_img), "label": "8-1 check"})
        comp1 = chara_bridge.t_complete({
            "id": req81["id"],
            "summary": "8-1 done",
            "check_all": True,
            "audit_evidence": self.face_fixture(req81) + [
                {"tool": "lida_shape_key_sweep.py", "exit_code": 0, "report_path": str(s8_sweep)},
                {"tool": "lida_model_tools.py eye-audit", "exit_code": 0, "report_path": str(s8_eye)},
            ],
        })
        self.assertEqual(comp1["project_updated"]["checks"]["8"], [True] * 7)

        # 8-2 completion merges 7..10 without clearing 0..6
        req82 = chara_bridge.create_request({
            "step": 8,
            "title": "8-2 ARKit 52種 / フェイシャルリグ",
            "plan": {
                "step8_sub": "8-2",
                "step8_sub_check_indices": [7, 8, 9, 10],
                "step_checklist": [f"s8-{i}" for i in range(11)],
            },
        })
        chara_bridge.t_result({"id": req82["id"], "path": str(dummy_img), "label": "8-2 check"})
        comp2 = chara_bridge.t_complete({
            "id": req82["id"],
            "summary": "8-2 done",
            "check_all": True,
            "audit_evidence": self.face_fixture(req82) + [
                {"tool": "lida_shape_key_sweep.py", "exit_code": 0, "report_path": str(s8_sweep)},
            ],
        })
        self.assertEqual(comp2["project_updated"]["checks"]["8"], [True] * 11)

    def test_retopo_bake_optional_policy_and_repo_detection(self):
        import os
        # Default OFF / unspecified -> no retopo_bake_policy or retopo_bake_repo
        req_off = chara_bridge.create_request({"step": 4, "title": "4-2 整備", "plan": {"retopoBake": False}})
        fa_off = chara_bridge.for_agent(req_off, with_plan=True)
        self.assertNotIn("retopo_bake_policy", fa_off)
        self.assertNotIn("retopo_bake_repo", fa_off)

        # ON without local checkout (isolated ROOT and cleared env)
        orig_root = chara_bridge.ROOT
        orig_env = os.environ.pop("CHARA_STUDIO_RETOPO_BAKE_DIR", None)
        try:
            with tempfile.TemporaryDirectory() as td:
                chara_bridge.ROOT = Path(td) / "studio"
                chara_bridge.ROOT.mkdir(parents=True, exist_ok=True)
                req_on = chara_bridge.create_request({"step": 4, "title": "4-2 リトポ", "plan": {"retopoBake": True}})
                fa_on = chara_bridge.for_agent(req_on, with_plan=True)
                pol = fa_on.get("retopo_bake_policy", "")
                self.assertIn("原本", pol)
                self.assertIn("100%クワッド化", pol)
                self.assertIn("Cyclesベイク", pol)
                self.assertIn("Before/After 3段階監査ゲート", pol)
                self.assertIn("即却下", pol)
                self.assertIn(chara_bridge.RETOPO_BAKE_REPO_URL, pol)
                self.assertEqual(
                    fa_on.get("retopo_bake_repo"),
                    {"url": chara_bridge.RETOPO_BAKE_REPO_URL, "local_dir": None},
                )

                # ON with CHARA_STUDIO_RETOPO_BAKE_DIR pointing to an existing directory
                fake_repo = Path(td) / "custom_retopo_repo"
                fake_repo.mkdir(parents=True, exist_ok=True)
                os.environ["CHARA_STUDIO_RETOPO_BAKE_DIR"] = str(fake_repo)
                fa_local = chara_bridge.for_agent(req_on, with_plan=True)
                self.assertEqual(
                    fa_local.get("retopo_bake_repo"),
                    {"url": chara_bridge.RETOPO_BAKE_REPO_URL, "local_dir": str(fake_repo.resolve())},
                )
        finally:
            chara_bridge.ROOT = orig_root
            if orig_env is not None:
                os.environ["CHARA_STUDIO_RETOPO_BAKE_DIR"] = orig_env
            else:
                os.environ.pop("CHARA_STUDIO_RETOPO_BAKE_DIR", None)

    def test_skill_reference_fallback_en_prefix_and_unresolved(self):
        # Empty/missing plan.refs falls back to STEP_DEFAULT_REFS (step & substep)
        req_empty = chara_bridge.create_request({"step": 4, "title": "4-2 眼球", "plan": {"step4_sub": "4-2", "refs": []}})
        fa_empty = chara_bridge.for_agent(req_empty)
        names_empty = [Path(p).name for p in fa_empty["skill_reference_paths"]]
        self.assertIn("eye-modeling.md", names_empty)
        self.assertIn("texture-touchup.md", names_empty)
        self.assertEqual(fa_empty["unresolved_skill_refs"], [])

        # Leading references/ prefix normalization + unresolved reporting
        req_pref = chara_bridge.create_request({
            "step": 4,
            "title": "prefix test",
            "plan": {"refs": ["references/eye-modeling.md", "../SKILL.md", "does-not-exist.md"]},
        })
        fa_pref = chara_bridge.for_agent(req_pref)
        self.assertEqual([Path(p).name for p in fa_pref["skill_reference_paths"]], ["eye-modeling.md"])
        self.assertEqual(fa_pref["unresolved_skill_refs"], ["../SKILL.md", "does-not-exist.md"])

        # English UI prefers references/en/<rel> when present
        req_en = chara_bridge.create_request({
            "lang": "en",
            "step": 4,
            "title": "EN eye",
            "plan": {"refs": ["eye-modeling.md"]},
        })
        fa_en = chara_bridge.for_agent(req_en)
        self.assertEqual(len(fa_en["skill_reference_paths"]), 1)
        en_path = Path(fa_en["skill_reference_paths"][0])
        self.assertEqual(en_path.name, "eye-modeling.md")
        self.assertEqual(en_path.parent.name, "en")

    @patch.object(chara_bridge,"_orbit_media",return_value=(37,30,1920,1080))
    def test_completion_gate_status_guard_evidence_and_empty_results_warning(self,media):
        # check_all=True with 0 results must NOT auto-check and must return warning
        req_nores = chara_bridge.create_request({"step": 2, "title": "結果なしテスト"})
        comp_nores = chara_bridge.t_complete({"id": req_nores["id"], "summary": "no res", "check_all": True})
        self.assertTrue(comp_nores["ok"])
        self.assertIn("warning", comp_nores)
        self.assertNotIn("project_updated", comp_nores)

        # Already done request cannot be completed or failed again
        with self.assertRaises(ValueError):
            chara_bridge.t_complete({"id": req_nores["id"], "summary": "dup"})
        with self.assertRaises(ValueError):
            chara_bridge.t_fail({"id": req_nores["id"], "reason": "dup fail"})

        # Cancelled request cannot be completed or failed
        req_can = chara_bridge.create_request({"step": 4, "title": "キャンセル済み"})
        r_obj = chara_bridge.load_req(req_can["id"])
        r_obj["status"] = "cancelled"
        chara_bridge.save_req(r_obj)
        with self.assertRaises(ValueError):
            chara_bridge.t_complete({"id": req_can["id"], "summary": "override cancelled"})
        with self.assertRaises(ValueError):
            chara_bridge.t_fail({"id": req_can["id"], "reason": "override cancelled"})

        # audit_evidence validation: nonzero exit_code and missing report_path rejected
        req_ev = chara_bridge.create_request({"step": 4, "title": "監査証跡テスト"})
        with self.assertRaises(ValueError):
            chara_bridge.t_complete({
                "id": req_ev["id"],
                "summary": "bad exit",
                "audit_evidence": [{"tool": "eye-audit", "exit_code": 2}],
            })
        with self.assertRaises(ValueError):
            chara_bridge.t_complete({
                "id": req_ev["id"],
                "summary": "missing report",
                "audit_evidence": [{"tool": "eye-audit", "exit_code": 0, "report_path": str(Path(self._tmpdir.name) / "nope.json")}],
            })
        # Forged exit_code=0 with failing JSON report contents must be physically rejected
        bad_json_file = Path(self._tmpdir.name) / "broken.json"
        bad_json_file.write_text("{not valid json", encoding="utf-8")
        with self.assertRaises(ValueError):
            chara_bridge.t_complete({
                "id": req_ev["id"],
                "summary": "broken json",
                "audit_evidence": [{"tool": "eye-audit", "exit_code": 0, "report_path": str(bad_json_file)}],
            })

        sweep_fail_file = Path(self._tmpdir.name) / "sweep_fail.json"
        sweep_fail_file.write_text(json.dumps({
            "status": "completed_with_findings",
            "with_problems": 12,
            "keys": [
                {"name": "blink", "problems": ["self_intersection"]},
                {"name": "aa", "problems": ["chin_moved"]},
            ],
        }), encoding="utf-8")
        with self.assertRaises(ValueError) as ctx_sweep:
            chara_bridge.t_complete({
                "id": req_ev["id"],
                "summary": "forged sweep pass",
                "audit_evidence": [{"tool": "lida_shape_key_sweep.py", "exit_code": 0, "report_path": str(sweep_fail_file)}],
            })
        self.assertIn("with_problems=12", str(ctx_sweep.exception))
        self.assertIn("blink", str(ctx_sweep.exception))

        rig_fail_file = Path(self._tmpdir.name) / "rig_fail.json"
        rig_fail_file.write_text(json.dumps({
            "status": "findings",
            "mechanical": {
                "finding_count": 4,
                "findings": [
                    {"code": "knee_hinge_inverted"},
                    {"code": "toe_roll_sideways"},
                ],
            },
        }), encoding="utf-8")
        with self.assertRaises(ValueError) as ctx_rig:
            chara_bridge.t_complete({
                "id": req_ev["id"],
                "summary": "forged rig pass",
                "audit_evidence": [{"tool": "rig-audit", "exit_code": 0, "report_path": str(rig_fail_file)}],
            })
        self.assertIn("finding_count=4", str(ctx_rig.exception))
        self.assertIn("knee_hinge_inverted", str(ctx_rig.exception))

        # Status-only failure without counts must also be rejected
        status_fail_file = Path(self._tmpdir.name) / "status_fail.json"
        status_fail_file.write_text(json.dumps({"status": "error"}), encoding="utf-8")
        with self.assertRaises(ValueError):
            chara_bridge.t_complete({
                "id": req_ev["id"],
                "summary": "forged status error",
                "audit_evidence": [{"tool": "eye-audit", "exit_code": 0, "report_path": str(status_fail_file)}],
            })

        # Alias key "report" (and "path"/"file") must also be inspected and rejected if failing
        with self.assertRaises(ValueError) as ctx_alias:
            chara_bridge.t_complete({
                "id": req_ev["id"],
                "summary": "alias bypass attempt",
                "audit_evidence": [{"tool": "lida_shape_key_sweep.py", "exit_code": 0, "report": str(sweep_fail_file)}],
            })
        self.assertIn("with_problems=12", str(ctx_alias.exception))

        # Missing report path must be rejected (report_path is mandatory)
        with self.assertRaises(ValueError):
            chara_bridge.t_complete({
                "id": req_ev["id"],
                "summary": "no path bypass attempt",
                "audit_evidence": [{"tool": "lida_shape_key_sweep.py", "exit_code": 0}],
            })

        # Non-empty warnings list (top-level or mechanical.warnings) must be rejected
        warn_top = Path(self._tmpdir.name) / "warn_top.json"
        warn_top.write_text(json.dumps({"status": "ok", "warnings": ["thumb_gap_exceeded"]}), encoding="utf-8")
        with self.assertRaises(ValueError) as ctx_wt:
            chara_bridge.t_complete({
                "id": req_ev["id"],
                "summary": "top warnings bypass",
                "audit_evidence": [{"tool": "lida_hand_rig.py", "exit_code": 0, "report_path": str(warn_top)}],
            })
        self.assertIn("warnings=1", str(ctx_wt.exception))

        warn_mech = Path(self._tmpdir.name) / "warn_mech.json"
        warn_mech.write_text(json.dumps({"status": "inspected", "mechanical": {"finding_count": 0, "warnings": [{"code": "vrm_budget_exceeded"}]}}), encoding="utf-8")
        with self.assertRaises(ValueError) as ctx_wm:
            chara_bridge.t_complete({
                "id": req_ev["id"],
                "summary": "mech warnings bypass",
                "audit_evidence": [{"tool": "lida_vrm_check.py", "exit_code": 0, "report_path": str(warn_mech)}],
            })
        self.assertIn("vrm_budget_exceeded", str(ctx_wm.exception))

        # Step-level required audit tool enforcement (4-1, 4-2, 5, 6, 8-1, 8-2)
        ok_rep = Path(self._tmpdir.name) / "generic_ok.json"
        ok_rep.write_text(json.dumps({"status": "ok", "with_problems": 0, "finding_count": 0, "warnings": []}), encoding="utf-8")
        cases = [
            (4, {"step4_sub": "4-1"}, "neck-audit", "wrong-tool"),
            (4, {"step4_sub": "4-2"}, "eye-audit", "neck-audit"),
            (5, {}, "rig-audit", "eye-audit"),
            (6, {}, "lida_hand_rig.py", "rig-audit"),
        ]
        for step_n, plan_d, good_tool, wrong_tool in cases:
            r_step = chara_bridge.create_request({"step": step_n, "title": f"step-{step_n}", "plan": plan_d})
            # Omitting audit_evidence must fail
            with self.assertRaises(ValueError):
                chara_bridge.t_complete({"id": r_step["id"], "summary": "skip audit"})
            # Providing wrong tool must fail
            with self.assertRaises(ValueError):
                chara_bridge.t_complete({
                    "id": r_step["id"],
                    "summary": "wrong tool",
                    "audit_evidence": [{"tool": wrong_tool, "exit_code": 0, "report_path": str(ok_rep)}],
                })
            # Providing required tool passes
            ok_out = chara_bridge.t_complete({
                "id": r_step["id"],
                "summary": "valid audit",
                "audit_evidence": self.motion_fixture() if step_n == 5 else (self.face_fixture(r_step) if plan_d.get("step4_sub")=="4-2" else []) + [{"tool": good_tool, "exit_code": 0, "report_path": str(ok_rep)}],
            })
            self.assertTrue(ok_out["ok"])

        # Step 8-1 requires BOTH shape_key_sweep AND eye-audit
        r_s81 = chara_bridge.create_request({"step": 8, "title": "8-1", "plan": {"step8_sub": "8-1"}})
        with self.assertRaises(ValueError):
            chara_bridge.t_complete({"id": r_s81["id"], "summary": "no evidence"})
        with self.assertRaises(ValueError):
            chara_bridge.t_complete({
                "id": r_s81["id"],
                "summary": "only sweep",
                "audit_evidence": [{"tool": "lida_shape_key_sweep.py", "exit_code": 0, "report_path": str(ok_rep)}],
            })
        ok_s81 = chara_bridge.t_complete({
            "id": r_s81["id"],
            "summary": "both present",
            "audit_evidence": self.face_fixture(r_s81) + [
                {"tool": "lida_shape_key_sweep.py", "exit_code": 0, "report_path": str(ok_rep)},
                {"tool": "lida_model_tools.py eye-audit", "exit_code": 0, "report_path": str(ok_rep)},
            ],
        })
        self.assertTrue(ok_s81["ok"])

        # cleanup requests on Step 6/8 are exempt from step-tool requirement
        r_cln = chara_bridge.create_request({"step": 6, "type": "cleanup", "title": "cleanup step 6"})
        self.assertTrue(chara_bridge.t_complete({"id": r_cln["id"], "summary": "cleanup done"})["ok"])

        # Valid audit_evidence (status=ok/inspected, with_problems=0, finding_count=0) + read_refs passes
        rep_file = Path(self._tmpdir.name) / "eye_audit.json"
        rep_file.write_text(json.dumps({"status": "inspected", "with_problems": 0, "mechanical": {"finding_count": 0, "findings": []}}), encoding="utf-8")
        comp_ok = chara_bridge.t_complete({
            "id": req_ev["id"],
            "summary": "audit passed",
            "audit_evidence": [{"tool": "eye-audit", "exit_code": 0, "report_path": str(rep_file)}],
            "read_refs": ["eye-modeling.md"],
        })
        self.assertTrue(comp_ok["ok"])
        saved_ev = chara_bridge.load_req(req_ev["id"])
        self.assertEqual(saved_ev["audit_evidence"][0]["tool"], "eye-audit")
        self.assertEqual(saved_ev["read_refs"], ["eye-modeling.md"])

    def test_mouth_scope_and_model_toon(self):
        for step, sub, enabled, expected in [
            (4, "4-2", False, None), (4, "4-2", "false", None),
            (4, "4-1", True, None), (4, "4-3", True, None),
            (4, "4-2", True, "mouth_topology"), (8, "8-1", True, "mouth_motion_review"),
            (4, "4-4", True, "model_specific_toon"), (9, None, False, None),
        ]:
            plan = {"mouthTopology": enabled, "step%d_sub" % step: sub}
            req = chara_bridge.create_request({"step": step, "plan": plan})
            info = chara_bridge.for_agent(req)
            ids = {g["id"] for g in info["active_audit_gates"]}
            special = ids & {"mouth_topology", "mouth_motion_review", "model_specific_toon"}
            self.assertEqual(special, {expected} if expected else set())
            refs = {Path(p).name for p in info["skill_reference_paths"]}
            self.assertEqual("mouth-topology.md" in refs, expected in ("mouth_topology", "mouth_motion_review"))
            self.assertEqual("model-toon.md" in refs, step in (8, 9) or sub == "4-4")
            if step == 8:
                self.assertIn("toon_expression_review", ids)
            if step == 9:
                self.assertIn("toon_finish", ids)
            if sub == "4-4":
                self.assertNotIn("tripo_rule", info)
                self.assertNotIn("retopo_bake_policy", info)

    def test_mouth_style(self):
        for style, phrase in [("cel", "不要な頂点"), ("anime3d", "厚み"), ("doll", "補助ループ"),
                              ("semi_real", "口輪筋"), ("preserve", None), ([], None)]:
            plan = {"mouthTopology": True, "expressionStyle": style, "step4_sub": "4-2"}
            req = chara_bridge.create_request({"step": 4, "plan": plan})
            rules = [g["rule"] for g in chara_bridge.for_agent(req)["active_audit_gates"] if g["id"] == "mouth_topology"]
            self.assertEqual(bool(rules), bool(phrase))
            if phrase:
                self.assertIn(phrase, rules[0])

    def test_image_settings_reach_agent_and_do_not_require_unselected_services(self):
        config = {"model": "外部MCPサービス（Higgsfield等）", "mcp_service": "Studio MCP",
                  "mcp_note": "model-X", "api_key": "must-not-persist"}
        for step in (1, 3, 4, 5, 6, 7, 8, 9):
            plan = {"design_config": config}
            if step == 4:
                plan["step4Sub"] = "4-1"
            req = chara_bridge.create_request({"step": step, "plan": plan})
            detail = chara_bridge.for_agent(req, with_plan=True)
            self.assertEqual(detail["design_config"], detail["plan"]["design_config"])
            self.assertNotIn("api_key", detail["design_config"])
            # Step 8 sends each sentence once, so the route stays in image_generation_rule only.
            self.assertIn("Studio MCP", detail["image_generation_rule" if step == 8 else "tripo_rule"])
            self.assertIn("model-X", detail["image_generation_rule"])
            self.assertNotIn("infheart_cli", detail)
            if step == 4:
                self.assertEqual(detail["plan_summary"]["step4_sub"], "4-1")

    def test_blank_credit_limits_are_independent_and_zero_is_a_cap(self):
        for free, capped in (("mcp", "infheart"), ("infheart", "mcp")):
            req = chara_bridge.create_request({
                "step": 3, "credit_limit": 12, "credit_limit_" + free: None,
                "credit_limit_" + capped: 0, "estimated_mcp_credits": 390,
            })
            self.assertIsNone(req["credit_limit"])
            rule = chara_bridge.for_agent(req)["credit_rule"]
            self.assertIn("上限なし", rule)
            self.assertIn("事前承認不要", rule)
            self.assertNotIn("budget", chara_bridge.t_credits({"id": req["id"], "backend": free, "used": 15}))
            budget = chara_bridge.t_credits({"id": req["id"], "backend": capped, "used": 0})["budget"]
            self.assertEqual(budget["left"], 0)
        req = chara_bridge.create_request({"step": 1})
        self.assertIn("事前承認不要", chara_bridge.for_agent(req)["credit_rule"])
        legacy = chara_bridge.create_request({"step": 3, "credit_limit": 100})
        chara_bridge.t_credits({"id": legacy["id"], "backend": "mcp", "used": 15})
        self.assertEqual(chara_bridge.t_credits({"id": legacy["id"], "backend": "infheart", "used": 5})["budget"]["left"], 80)

    def test_build_guide_routing(self):
        for lang in ("ja", "en"):
            for step, sub, count in [(4, "4-4", 1), (8, "8-1A", 0), (8, "8-1B", 2), (8, "8-1C", 2), (9, "", 2)]:
                plan = {"step%d_sub" % step: sub, "refs": ["model-toon.md"]}
                paths, missing = chara_bridge.resolve_skill_references(plan, {"path": str(ROOT / "skills/lida-avatar-workflow")}, step, lang)
                guides = [Path(f) for f in paths if Path(f).name in ("dental-build.md", "chin-ink.md")]
                self.assertEqual(missing, [])
                self.assertEqual(len(guides), count)
                self.assertTrue(all((f.parent.name == "en") == (lang == "en") for f in guides))

    def test_expression_review_loop(self):
        import bridge_policies as policies
        page = (ROOT / "3DCharaMakeStudio.html").read_text(encoding="utf8")
        guide = (ROOT / "docs" / "AGENT_GUIDE.ja.md").read_text(encoding="utf8")
        for name in ("EXPRESSION_REVIEW_PROMPT", "EXPRESSION_REVIEW_RULES"):
            text, _ = json.JSONDecoder().raw_decode(page.split("const %s = " % name, 1)[1])
            self.assertEqual(text, getattr(policies, name))
            self.assertIn(text, guide)
        loop = policies.EXPRESSION_REVIEW_PROMPT + policies.EXPRESSION_REVIEW_RULES
        def build(step=8, kind="", **plan):
            return policies.build_agent_policies({"step": step, "type": kind}, plan)
        for sub in ("8-1", "8-1A", "8-1B", "8-1C", "8-2"):
            self.assertEqual(build(step8_sub=sub).get("expression_review_loop"), loop)
            for review_only in (dict(expression="通常顔のみ"), dict(expressionStyle="preserve")):
                self.assertNotIn("expression_review_loop", build(step8_sub=sub, **review_only))
        self.assertNotIn("expression_review_loop", build(kind="cleanup", step8_sub="8-1A"))
        for step in (3, 4, 7, 9):
            self.assertNotIn("expression_review_loop", build(step))

    def test_expression_cues_match_offline_studio(self):
        import bridge_policies as policies
        page = (ROOT / "3DCharaMakeStudio.html").read_text(encoding="utf8")
        rows, _ = json.JSONDecoder().raw_decode(page.split("const EXPRESSION_CUES = ", 1)[1])
        self.assertEqual(tuple((t, ja) for t, ja, en in rows), policies.EXPRESSION_CUES)
        for duration in range(20, 46):
            lines = policies.expression_cue_text(duration).splitlines()
            self.assertEqual(len(lines), 9)
            self.assertTrue(lines[-1].split("秒")[0].endswith("–" + str(duration)))
        for sub in ("8-1B", "8-1C"):
            for mode in ("通常顔のみ", "基本表情"):
                plan = dict(step8_sub=sub, expression=mode)
                policy = policies.build_agent_policies({"step": 8, "plan": plan}, plan)["facial_staged_policy"]
                self.assertEqual("顎下の補助線" in policy, mode == "基本表情")
                self.assertEqual("判別不能" in policy, sub == "8-1C" and mode == "基本表情")

    def test_expression_reference_video(self):
        def request(model, duration, resolution, sub="8-1", step=8, provider="higgsfield", lang="ja", **extra):
            params = dict(model=model, duration=duration, resolution=resolution, count=1, aspect_ratio="16:9")
            if model == "kling_4_5_preview":
                params["draft"] = resolution == "480p"
            else:
                params["generate_audio"] = False
            params.update(extra)
            video = {"params": params}
            if provider is not None:
                video["provider"] = provider
            plan = {"step8_sub": sub, "expressionVideo": video}
            return chara_bridge.for_agent(chara_bridge.create_request({"step": step, "plan": plan, "lang": lang}))
        for model, duration, size in [("happy_wan", 30, "480p"), ("happy_wan", 45, "720p"),
                                      ("kling_4_5_preview", 3, "480p"), ("kling_4_5_preview", 45, "1080p"),
                                      ("magi_2", 30, "1080p")]:
            result = request(model, duration, size)
            self.assertEqual(result["plan_summary"]["expressionVideo"]["params"]["duration"], duration)
            self.assertIn("estimate_video_cost", result["expression_video_policy"])
            for rule in ("正面に戻さない", "固有の特徴を2点以上", "振幅・順序・速さ"):
                self.assertIn(rule, result["expression_video_policy"])
        policy = request("happy_wan", 30, "480p", sub="8-1A")["expression_video_policy"]
        for duration in (4, 8, 12, 30, 45):
            video = request("happy_wan", duration, "480p")["expression_video_policy"]
            for cue in ("3Dビュー", "固定支点", "一定半径", "上下の平行移動", "顎と鼻の下面", "頭頂と前髪の上面", "ホッピング", "左右に回り続ける", "煽り", "俯瞰", "距離と画角", "振り幅" if duration < 8 else "前方180度"):
                self.assertIn(cue, video)
            self.assertNotRegex(video, r"左横顔 [0-9]|[0-9]+往復|正面通過[0-9]+回|軌道を時刻ごと")
        for cue in ("15–18秒 困惑", "18–21秒 怒り", "21–24秒 悲しみ", "24–26秒 困り顔", "送信した全文", "欠落・判別不能"):
            self.assertIn(cue, policy)
        self.assertNotIn("18–21秒", request("happy_wan", 7, "480p")["expression_video_policy"])
        for lang in ("ja", "en"):
            result = request("happy_wan", 30, "480p", provider="  動画 Studio-X  ", lang=lang)
            self.assertEqual(result["plan_summary"]["expressionVideo"]["provider"], "動画 Studio-X")
            policy = result["expression_video_policy"]
            for required in ("動画 Studio-X", "非対応・見積もり不可なら中止", "自動変更", "承認を得るまで"):
                self.assertIn(required, policy)
            for forbidden in ("Higgsfield", "models_get", "estimate_video_cost"):
                self.assertNotIn(forbidden, policy)
        for provider in (None, "", "   ", 1, [], "!!!", "X" * 101, "MCP\nother", "MCP\u202eX"):
            result = request("happy_wan", 30, "480p", provider=provider)
            self.assertNotIn("expressionVideo", result["plan_summary"])
            self.assertIn("課金はしない", result["expression_video_policy"])
        config = {"model": "外部MCPサービス（Higgsfield等）", "mcp_service": " "}
        result = chara_bridge.for_agent(chara_bridge.create_request({"step": 8, "design_config": config, "plan": {"step8_sub": "8-1"}}))
        self.assertIn("画像の送信・生成・課金は禁止", result["image_generation_rule"])
        self.assertIn("課金はしない", result["expression_video_policy"])
        self.assertIn("expressionVideo",request("happy_wan",30,"480p","8-1A")["plan_summary"])
        for args in [("happy_wan",30,"480p","8-1B"), ("happy_wan",30,"480p","8-1C"), ("happy_wan", 30, "480p", "8-2"), ("happy_wan", 30, "480p", "8-1", 3),
                     ("magi_2", 31, "1080p"), ("magi_2", 30, "480p"), ("happy_wan", 1, "720p"),
                     ("kling_4_5_preview", 30, "720p"), ("fake", 10, "480p")]:
            self.assertNotIn("expressionVideo", request(*args)["plan_summary"])
        for bad in [{"count": 2}, {"prompt": "extra"}, {"draft": False}]:
            result = request("kling_4_5_preview", 30, "480p", **bad)
            self.assertNotIn("expressionVideo", result["plan_summary"])
            self.assertIn("課金はしない", result["expression_video_policy"])

    def test_expression_sheet_policy_and_new_image_models(self):
        # Step 3: expression_sheet_policy must NOT be emitted even if flags are set (Step 8 only)
        req_s3 = chara_bridge.create_request({
            "step": 3,
            "title": "三面図",
            "plan": {"exprSheet3dMulti": True, "exprSheetMaps": True, "exprSheetImageModel": "Gemini API（Nanobanana3）"},
        })
        fa_s3 = chara_bridge.for_agent(req_s3, with_plan=False)
        self.assertNotIn("expression_sheet_policy", fa_s3)
        self.assertIn("Gemini API（Nanobanana3）", fa_s3["tripo_rule"])
        self.assertIn("Antigravityで生成する", fa_s3["tripo_rule"])
        self.assertIn("image-generator", fa_s3["tripo_rule"])

        # Step 8 OFF -> no expression_sheet_policy
        req_s8_off = chara_bridge.create_request({
            "step": 8,
            "title": "表情シートOFF",
            "plan": {"exprSheet3dMulti": False, "exprSheetMaps": False},
        })
        fa_s8_off = chara_bridge.for_agent(req_s8_off, with_plan=False)
        self.assertNotIn("expression_sheet_policy", fa_s8_off)
        self.assertFalse(fa_s8_off["plan_summary"]["exprSheet3dMulti"])
        self.assertFalse(fa_s8_off["plan_summary"]["exprSheetMaps"])

        # Step 8 exprSheet3dMulti ON only
        req_multi = chara_bridge.create_request({
            "step": 8,
            "title": "表情シート3D多角度",
            "plan": {"exprSheet3dMulti": True, "exprSheetMaps": False},
        })
        fa_multi = chara_bridge.for_agent(req_multi, with_plan=False)
        self.assertIn("expression_sheet_policy", fa_multi)
        self.assertIn("2D アニメ風 3D キャラクターベース", fa_multi["expression_sheet_policy"])
        self.assertIn("斜め45°", fa_multi["expression_sheet_policy"])
        self.assertNotIn("ノーマル／デプスガイド版", fa_multi["expression_sheet_policy"])
        self.assertTrue(fa_multi["plan_summary"]["exprSheet3dMulti"])
        self.assertFalse(fa_multi["plan_summary"]["exprSheetMaps"])
        for style in ("doll", "semi_real", "anime3d"):
            styled = chara_bridge.create_request({
                "step": 8, "title": "Style", "plan": {"exprSheet3dMulti": True, "expressionStyle": style},
            })
            policy = chara_bridge.for_agent(styled, with_plan=False)["expression_sheet_policy"]
            self.assertIn("画風と立体感を維持", policy)
            self.assertNotIn("2D アニメ風", policy)

        # Step 8 + 3 allowed models + exprSheetMaps ON -> includes normal/depth guide warning
        for allowed_model in ("Gemini API（Nanobanana3）", "Antigravityで生成する", "外部MCPサービス（Higgsfield等）"):
            req_maps_ok = chara_bridge.create_request({
                "step": 8,
                "title": "表情シート3D多角度＋マップ",
                "plan": {
                    "step8_sub": "8-1",
                    "exprSheet3dMulti": True,
                    "exprSheetMaps": True,
                    "exprSheetImageModel": allowed_model,
                },
            })
            fa_maps_ok = chara_bridge.for_agent(req_maps_ok, with_plan=False)
            self.assertEqual(fa_maps_ok["plan_summary"]["exprSheetImageModel"], allowed_model)
            self.assertIn("ノーマル／デプスガイド版", fa_maps_ok["expression_sheet_policy"])
            self.assertIn("Gemini API（Nanobanana3）／Antigravity／外部MCPサービス専用", fa_maps_ok["expression_sheet_policy"])
            self.assertIn("視覚参照のみ", fa_maps_ok["expression_sheet_policy"])
            self.assertTrue(fa_maps_ok["plan_summary"]["exprSheetMaps"])

        # Step 8 + another model (e.g. GPT-Image 2.6) + exprSheetMaps ON -> normal/depth guide must be suppressed
        req_maps_other = chara_bridge.create_request({
            "step": 8,
            "title": "表情シート(別モデル)",
            "plan": {
                "step8_sub": "8-1",
                "exprSheet3dMulti": True,
                "exprSheetMaps": True,
                "exprSheetImageModel": "GPT-Image 2.6（APIキー）",
            },
        })
        fa_maps_other = chara_bridge.for_agent(req_maps_other, with_plan=False)
        self.assertIn("expression_sheet_policy", fa_maps_other)
        self.assertIn("GPT-Image 2.6（APIキー）", fa_maps_other["expression_sheet_policy"])
        self.assertNotIn("ノーマル／デプスガイド版", fa_maps_other["expression_sheet_policy"])

        for step, plan, flag, section, hint in [
            (4, {"step4_sub": "4-2", "convexEye": True}, "convexEye", "parts_policy", "目の凸構造"),
            (8, {"step8_sub": "8-1", "localSurfaceReview": True}, "localSurfaceReview", "expression_sheet_policy", "カメラ空間法線"),
        ]:
            req = chara_bridge.create_request({"step": step, "title": "Style defaults", "plan": plan})
            result = chara_bridge.for_agent(req, with_plan=False)
            self.assertTrue(result["plan_summary"][flag])
            self.assertIn(hint, result[section])
            self.assertNotIn("ノーマル／デプスガイド版", result[section])

        # Step 4-3 retexture with plan.retextureImageModel
        req_retex_model = chara_bridge.create_request({
            "step": 4,
            "type": "retexture",
            "title": "4-3 再テクスチャ",
            "plan": {"step4_sub": "4-3", "retextureImageModel": "Gemini API（Nanobanana3）"},
        })
        fa_retex_model = chara_bridge.for_agent(req_retex_model, with_plan=False)
        self.assertEqual(fa_retex_model["plan_summary"]["retextureImageModel"], "Gemini API（Nanobanana3）")
        self.assertIn("Gemini API（Nanobanana3）", fa_retex_model["tripo_rule"])

    def test_underwear_guides_survive_project_filter_and_resume(self):
        chara_bridge.save_project(dict(state=dict(refPolicy=1, refs=[])))
        guides = chara_bridge.UNDERWEAR_GUIDES
        library = dict(policy=1, references=[
            dict(role="造形補助", part="衣装", stages=["4-2"], path=p)
            for p in (*guides, "unregistered.jpeg")
        ])
        plan = dict(step4_sub="4-2", underwearModeling=True)
        req = chara_bridge.create_request(dict(step=4, title="4-2", plan=plan, library=library))
        expected = [str(chara_bridge.ROOT / p) for p in guides]
        for status in ("pending", "waiting_user", "running"):
            result = chara_bridge.for_agent(dict(req, status=status))
            self.assertEqual([r["path"] for r in result["library"]["references"]], expected)
        for change in (dict(underwearModeling=False), dict(step4_sub="4-1")):
            result = chara_bridge.request_library(dict(library=library), 4, {**plan, **change})
            self.assertEqual(result["references"], [])

    @patch.object(chara_bridge,"_orbit_media",return_value=(37,30,1920,1080))
    def test_underwear_modeling_audit_gate_and_step4_2_cloth_fit_requirement(self,media):
        ok_rep = Path(self._tmpdir.name) / "underwear_ok.json"
        ok_rep.write_text(json.dumps({"status": "ok", "with_problems": 0, "finding_count": 0, "warnings": []}), encoding="utf-8")

        # Default OFF: no underwear_fit_audit, Step 4-2 completes with eye-audit only
        req_off = chara_bridge.create_request({
            "step": 4,
            "title": "4-2 下着OFF",
            "plan": {"step4_sub": "4-2", "underwearModeling": False},
        })
        fa_off = chara_bridge.for_agent(req_off, with_plan=False)
        self.assertNotIn("underwear_audit_policy", fa_off)
        self.assertNotIn("underwear_fit_audit", [g["id"] for g in fa_off["active_audit_gates"]])
        self.assertFalse(fa_off["plan_summary"]["underwearModeling"])
        self.assertTrue(chara_bridge.t_complete({
            "id": req_off["id"],
            "summary": "4-2 eye only ok",
            "audit_evidence": self.face_fixture(req_off) + [{"tool": "eye-audit", "exit_code": 0, "report_path": str(ok_rep)}],
        })["ok"])

        # ON: Step 4-2 / 5 / 7 all fire underwear_fit_audit + underwear_audit_policy
        for step_n, plan_d in (
            (4, {"step4_sub": "4-2", "underwearModeling": True, "underwearWear": "bottom_only"}),
            (5, {"underwearModeling": True, "underwearWear": "bottom_only"}),
            (7, {"underwearModeling": True, "underwearWear": "both"}),
        ):
            r_on = chara_bridge.create_request({"step": step_n, "title": f"step-{step_n} underwear", "plan": plan_d})
            fa_on = chara_bridge.for_agent(r_on, with_plan=False)
            refs = (fa_on.get("library") or {}).get("references", [])
            self.assertEqual(len(refs), 2 if step_n == 4 else 0)
            for guide in refs:
                self.assertEqual(guide["role"], "造形補助")
                self.assertTrue(Path(guide["path"]).read_bytes().startswith(b"\xff\xd8"))
            self.assertTrue(fa_on["plan_summary"]["underwearModeling"])
            self.assertEqual(fa_on["plan_summary"]["underwearWear"], plan_d["underwearWear"])
            self.assertIn("underwear_audit_policy", fa_on)
            self.assertIn("underwear_fit_audit", [g["id"] for g in fa_on["active_audit_gates"]])
            for kw in (
                "Nanobanana3",
                "TripoMCP",
                "単体 3D アセット形式の下着三面図",
                "参照画像として添付", "正面・斜め前（3/4）・背面", "着用範囲と型", "採用済み下着を再利用",
                "lida_cloth_fit.py inspect",
                "lida_penetration_check.py",
                "裏面非表示",
                "Hips / UpperLeg",
            ):
                self.assertIn(kw, fa_on["underwear_audit_policy"])
                self.assertIn(kw, fa_on["quality_audit_gates"])
            if plan_d["underwearWear"] == "both":
                self.assertIn("上下両方", fa_on["underwear_audit_policy"])
            else:
                self.assertIn("下（ボトムス／ショーツ等）のみ", fa_on["underwear_audit_policy"])

        # Step 4-2 with underwearModeling=True requires BOTH eye-audit AND lida_cloth_fit
        req_42_on = chara_bridge.create_request({
            "step": 4,
            "title": "4-2 下着ON",
            "plan": {"step4_sub": "4-2", "underwearModeling": True},
        })
        with self.assertRaises(ValueError) as ctx_miss:
            chara_bridge.t_complete({
                "id": req_42_on["id"],
                "summary": "missing cloth_fit",
                "audit_evidence": [{"tool": "eye-audit", "exit_code": 0, "report_path": str(ok_rep)}],
            })
        self.assertIn("lida_cloth_fit", str(ctx_miss.exception))
        self.assertTrue(chara_bridge.t_complete({
            "id": req_42_on["id"],
            "summary": "eye + cloth_fit ok",
            "audit_evidence": self.face_fixture(req_42_on) + [
                {"tool": "eye-audit", "exit_code": 0, "report_path": str(ok_rep)},
                {"tool": "lida_cloth_fit.py inspect", "exit_code": 0, "report_path": str(ok_rep)},
            ],
        })["ok"])

    def test_lifecycle_run_wait_t_get_list_plan_summary_and_resume_retry_cleanup(self):
        import io
        from contextlib import redirect_stdout

        req = chara_bridge.create_request({
            "step": 4,
            "title": "ライフサイクル検証",
            "plan": {
                "step4_sub": "4-2",
                "irisShape": "くぼみ型",
                "retopoBake": True,
                "tripoPartSplit": False,
                "goal": "VRChat",
            },
        })
        rid = req["id"]

        # plan_summary is present even when with_plan=False
        fa_min = chara_bridge.for_agent(req, with_plan=False)
        self.assertNotIn("plan", fa_min)
        self.assertEqual(fa_min["plan_summary"]["step4_sub"], "4-2")
        self.assertEqual(fa_min["plan_summary"]["irisShape"], "くぼみ型")
        self.assertTrue(fa_min["plan_summary"]["retopoBake"])

        # Transition to waiting_user then simulate resume with answer
        chara_bridge.t_confirm({"id": rid, "message": "確認してください"})
        r_obj = chara_bridge.load_req(rid)
        r_obj["status"] = "working"
        r_obj["resumed_at"] = time.time()
        r_obj["resume_pending"] = True
        r_obj["user_answer"] = "OKです"
        chara_bridge.save_req(r_obj)

        # t_list surfaces resume_pending & has_user_answer
        listed = chara_bridge.t_list({})
        self.assertTrue(listed[0]["resume_pending"])
        self.assertTrue(listed[0]["has_user_answer"])

        # run_wait must print [RESUMED] WITHOUT consuming resume_pending
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = chara_bridge.run_wait(timeout=0)
        self.assertEqual(rc, 0)
        self.assertIn("[RESUMED]", buf.getvalue())
        self.assertTrue(chara_bridge.load_req(rid)["resume_pending"])

        # t_get consumes resume_pending cleanly
        got = chara_bridge.t_get({"id": rid})
        self.assertEqual(got["user_answer"], "OKです")
        self.assertFalse(chara_bridge.load_req(rid)["resume_pending"])

        # Verify /api/resume empty answer clears stale user_answer & /api/retry clears stale flags
        orig_port = chara_bridge.Handler.port
        orig_tok = chara_bridge.Handler.token
        srv = chara_bridge.start_http(0, quiet=True)
        port = srv.server_address[1]
        chara_bridge.Handler.port = port
        token = chara_bridge.Handler.token
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def post_json(path, body):
            r = urllib.request.Request(
                f"http://127.0.0.1:{port}{path}",
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json", "X-Bridge-Token": token},
                method="POST",
            )
            with opener.open(r, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))

        try:
            chara_bridge.t_confirm({"id": rid, "message": "再確認"})
            code, _ = post_json("/api/resume", {"id": rid})
            self.assertEqual(code, 200)
            after_empty_resume = chara_bridge.load_req(rid)
            self.assertNotIn("user_answer", after_empty_resume)

            # Set stale flags + fail, then /api/retry must clear all of them
            after_empty_resume["limit_noted_infheart"] = True
            after_empty_resume["limit_noted_mcp"] = True
            after_empty_resume["user_answer"] = "stale"
            chara_bridge.save_req(after_empty_resume)
            chara_bridge.t_fail({"id": rid, "reason": "一時エラー"})
            code2, _ = post_json("/api/retry", {"id": rid})
            self.assertEqual(code2, 200)
            retried = chara_bridge.load_req(rid)
            self.assertEqual(retried["status"], "pending")
            for k in ("limit_noted", "limit_noted_infheart", "limit_noted_mcp", "resume_pending", "resumed_at", "resume_handled_at", "user_answer"):
                self.assertNotIn(k, retried)
        finally:
            srv.shutdown()
            srv.server_close()
            chara_bridge.Handler.port = orig_port
            chara_bridge.Handler.token = orig_tok


class TestStandaloneBundle(_IsolatedDataMixin, unittest.TestCase):
    """The repository alone (no adjacent Skills, no motion library elsewhere) must work."""

    def setUp(self):
        self._isolate_data()
        self._orig_root = chara_bridge.ROOT
        self.addCleanup(lambda: setattr(chara_bridge, "ROOT", self._orig_root))

    def test_repository_ships_skills_model_and_motions(self):
        sk = ROOT / "skills" / "lida-avatar-workflow"
        self.assertTrue((sk / "SKILL.md").is_file())
        self.assertTrue(list((sk / "scripts").glob("lida_*.py")))
        self.assertTrue((sk / "assets" / "model-reference" / "fighter" / "Fighter-Reference-r1.vrm").is_file())
        idx = json.loads((ROOT / "motions" / "index.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(idx["motions"]), 28)
        for m in idx["motions"]:
            self.assertTrue((ROOT / "motions" / (m["id"] + ".json")).is_file(), m["id"])
        self.assertTrue((ROOT / "motions" / "PROP_sword.json").is_file())
        import hashlib
        elyse = sk / "assets" / "model-reference" / "elyse"
        manifest = json.loads((elyse / "reference-manifest.json").read_text(encoding="utf-8"))
        blend = elyse / ("Elyse-Reference-%s.blend" % manifest["version"])
        self.assertEqual(list(elyse.glob("*.blend")), [blend])
        self.assertEqual(blend.stat().st_size, manifest["distribution_blend_bytes"])
        self.assertEqual(hashlib.sha256(blend.read_bytes()).hexdigest(), manifest["distribution_blend_sha256"])
        self.assertEqual(manifest["view_correctives"], 12)
        for terms in ("MODEL-TERMS.md", "MODEL-TERMS.en.md"):
            content = (elyse / terms).read_text(encoding="utf-8")
            self.assertIn(blend.name, content)
            self.assertIn("3DCharaMakeStudio", content)
        kz = ROOT / "addons" / "kanzashi"
        self.assertTrue(list(kz.glob("Kanzashi-addon-*.zip")))
        self.assertTrue((kz / "scripts" / "kanzashi_run.py").is_file())
        self.assertTrue((kz / "scripts" / "kanzashi_guard.py").is_file())
        self.assertTrue((kz / "scripts" / "LICENSE").is_file())

    def test_bundled_references_and_kanzashi_are_detected(self):
        refs = chara_bridge.detect_skills()["reference_models"]
        self.assertIn("Fighter-Reference-r1.vrm", refs)
        self.assertIn("Elyse-Reference-r4.blend", refs)
        kz = chara_bridge.detect_kanzashi()
        self.assertTrue(kz["found"] and kz["bundled"])
        self.assertEqual(kz["version"], "0.5.0")
        self.assertTrue(Path(kz["addon_zip"]).is_file())

    def test_bundled_motions_are_found_without_settings(self):
        self.assertEqual(chara_bridge._workspace.find_motion_dir().resolve(), (ROOT / "motions").resolve())
        self.assertGreaterEqual(len(chara_bridge.list_motions()["motions"]), 28)

    def test_standalone_app_uses_bundled_skills_and_seeds_sample(self):
        tmp = Path(self._tmpdir.name)
        app = tmp / "Downloads" / "3DCharaMakeStudio"  # no adjacent Skills, no work folders next to it
        sk = app / "skills" / "lida-avatar-workflow"
        (sk / "scripts").mkdir(parents=True)
        (sk / "SKILL.md").write_text("# skill", encoding="utf-8")
        (sk / "scripts" / "lida_model_tools.py").write_text("", encoding="utf-8")
        ref = sk / "assets" / "model-reference" / "fighter"
        ref.mkdir(parents=True)
        (ref / "Fighter-Reference-r1.vrm").write_bytes(b"glTF-dummy")
        (tmp / "Downloads" / "other.vrm").write_bytes(b"not mine")
        chara_bridge.ROOT = app

        det = chara_bridge.detect_skills()
        self.assertTrue(det["found"])
        self.assertTrue(det["bundled"])
        self.assertTrue(det["has_reference_vrm"])
        self.assertEqual(chara_bridge.workspace_root().resolve(), (chara_bridge.DATA / "workspace").resolve())

        self.assertEqual(chara_bridge._workspace.seed_sample_models(), ["Fighter-Reference-r1.vrm"])
        self.assertEqual(chara_bridge._workspace.seed_sample_models(), [])  # only once
        names = [m["name"] for m in chara_bridge.list_workspace_models()["models"]]
        self.assertEqual(names, ["Fighter-Reference-r1.vrm"])  # the Downloads folder is not scanned

    def test_neighbouring_work_folder_is_kept_and_not_seeded(self):
        tmp = Path(self._tmpdir.name)
        app = tmp / "chara" / "3DCharaMakeStudio"
        app.mkdir(parents=True)
        (tmp / "chara" / "02_model_final").mkdir()
        chara_bridge.ROOT = app
        self.assertEqual(chara_bridge.workspace_root().resolve(), (tmp / "chara").resolve())
        self.assertEqual(chara_bridge._workspace.seed_sample_models(), [])


if __name__ == "__main__":
    unittest.main()


class TestEnglishUI(unittest.TestCase):
    """The app can show itself in English; requests then ask the agent to answer in English."""

    @classmethod
    def setUpClass(cls):
        import re

        cls.re = re
        cls.html = (ROOT / "3DCharaMakeStudio.html").read_text(encoding="utf-8")

    def _block(self, start, end):
        a = self.html.index(start)
        return self.html[a:self.html.index(end, a)]

    def _check_counts(self, block):
        """Number of checklist strings per step id, in the order the ids appear."""
        out = {}
        for m in self.re.finditer(r'(?:^|\n)\s*(?:id: )?(\d+|"\d-\d")[,:].*?checks: \[(.*?)\]', block, self.re.S):
            out[m.group(1).strip('"')] = len(self.re.findall(r'^\s*"', m.group(2), self.re.M))
        return out

    def test_every_step_has_english_text_with_the_same_checklist_length(self):
        ja = self._check_counts(self._block("const STEPS = [", "const STEP4_SUBS"))
        en = self._check_counts(self._block("const STEP_EN = {", "const I18N_TXT"))
        self.assertEqual(sorted(ja, key=int), [str(i) for i in range(1, 11)])
        self.assertEqual(ja, en)
        en_block = self._block("const STEP_EN = {", "const I18N_TXT")
        for sub in ("4-1", "4-2", "4-3", "4-4", "8-1A","8-1B","8-1C", "8-2"):
            self.assertIn('"%s": {' % sub, en_block)

    def test_language_switch_and_request_language(self):
        self.assertIn('id="langBtn"', self.html)
        self.assertIn("lang: LANG,", self.html)
        self.assertNotIn('lang: "ja",', self.html)

    def test_english_requests_get_a_language_rule(self):
        import bridge_policies

        en = bridge_policies.build_agent_policies({"lang": "en", "step": 2, "type": "blender_only"})
        ja = bridge_policies.build_agent_policies({"lang": "ja", "step": 2, "type": "blender_only"})
        self.assertIn("English", en.get("language_rule", ""))
        self.assertNotIn("language_rule", ja)


class TestVersion(unittest.TestCase):
    """VERSION, the app constant and the changelog stay in step."""

    def test_version_change_levels(self):
        import runpy
        bump = runpy.run_path(str(ROOT / "tools/bump_version.py"))["next_version"]
        self.assertEqual(bump("1.5.6", "bugfix"), "1.5.6.1")
        for change, expected in [("bugfix", "1.5.6.2"), ("revision", "1.5.7.0"),
                                 ("feature", "1.6.0.0"), ("major", "2.0.0.0")]:
            self.assertEqual(bump("1.5.6.1", change), expected)
        with self.assertRaises(ValueError):
            bump("1.5.6.1", "1.5.7")

    def test_version_matches_everywhere(self):
        import re

        ver = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertRegex(ver, r"^\d+\.\d+\.\d+\.\d+$")
        self.assertEqual(chara_bridge.VERSION, ver)
        for name, suffix in (("README.md", "（3Dキャラメイクスタジオ）"), ("README.en.md", "")):
            heading = (ROOT / name).read_text(encoding="utf-8").splitlines()[0]
            self.assertEqual(heading, "# Lida3DCharaMakeStudio v" + ver + suffix)
        html = (ROOT / "3DCharaMakeStudio.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'const APP_VERSION = "([^"]*)";', html), [ver])
        log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        first = re.search(r"^## \[([^\]]+)\]", log, re.M)
        self.assertEqual(first.group(1), ver)


class TestQualityProfile(unittest.TestCase):
    """The quality goal changes budgets, per-step rules and the agent's quality_rule."""

    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "3DCharaMakeStudio.html").read_text(encoding="utf-8")

    def test_every_quality_option_has_a_profile(self):
        import re

        sel = self.html[self.html.index('id="qualitySel"'):]
        sel = sel[:sel.index("</select>")]
        values = re.findall(r'<option value="([^"]+)"', sel)
        self.assertEqual(len(values), 3)
        block = self.html[self.html.index("const QUALITY_PROFILES = {"):self.html.index("function getQualityProfile")]
        for v in values:
            self.assertIn('"%s": {' % v, block)
        for pid in ("light", "standard", "high"):
            self.assertIn('id: "%s"' % pid, block)

    def test_request_carries_the_profile(self):
        self.assertIn("quality_profile: qualityProfilePayload(", self.html)
        self.assertIn("...qualityRequestLines(", self.html)
        self.assertIn('id="qualityBox"', self.html)

    def test_bridge_keeps_only_known_profile_keys(self):
        clean = chara_bridge._clean_quality_profile({
            "id": "light", "name": "軽量優先", "step_rule": "x",
            "budget": {"tris": 15000, "trisMax": 20000, "evil": 1, "bones": True},
        })
        self.assertEqual(clean["budget"], {"tris": 15000, "trisMax": 20000})
        self.assertIsNone(chara_bridge._clean_quality_profile({"id": "ultra"}))
        self.assertIsNone(chara_bridge._clean_quality_profile("light"))

    def test_quality_rule_changes_with_the_profile(self):
        import bridge_policies

        light = bridge_policies.build_agent_policies({"step": 10, "type": "blender_only", "quality_profile": {
            "id": "light", "name": "軽量優先",
            "budget": {"tris": 15000, "trisMax": 20000, "materials": 2, "bones": 150, "texture": 1024}}})
        high = bridge_policies.build_agent_policies({"step": 10, "type": "blender_only", "quality_profile": {
            "id": "high", "name": "高品質", "budget": {"tris": 70000, "texture": 4096}}})
        none = bridge_policies.build_agent_policies({"step": 10, "type": "blender_only"})
        self.assertIn("15,000", light["quality_rule"])
        self.assertIn("--max-texture 1024", light["quality_rule"])
        self.assertIn("Very Poor", high["quality_rule"])
        self.assertIn("--max-texture 4096", high["quality_rule"])
        self.assertNotIn("quality_rule", none)
