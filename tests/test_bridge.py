"""Unit tests for 3D Chara Make Studio bridge (Python standard library only)."""

import base64
import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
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


class _IsolatedDataMixin:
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
        }
        chara_bridge.DATA = tmp / "data"
        chara_bridge.REQS = chara_bridge.DATA / "requests"
        chara_bridge.REFS = chara_bridge.DATA / "library" / "refs"
        chara_bridge.SEEN = chara_bridge.DATA / "agent_seen.json"
        chara_bridge.CREDITS = chara_bridge.DATA / "credits.json"
        chara_bridge.SETTINGS = chara_bridge.DATA / "settings.json"
        chara_bridge.DATA.mkdir(parents=True, exist_ok=True)
        self.addCleanup(self._restore_data)

    def _restore_data(self):
        for k, v in self._orig_paths.items():
            setattr(chara_bridge, k, v)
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

        # /api/cancel
        code, cres = self._req("POST", "/api/cancel", body={"id": rid}, headers=auth)
        self.assertEqual(code, 200)
        self.assertTrue(cres["ok"])
        cancelled = chara_bridge.load_req(rid)
        self.assertEqual(cancelled["status"], "cancelled")

        # Unknown id cancel -> 404
        code, _ = self._req("POST", "/api/cancel", body={"id": "20260101-000000-0000"}, headers=auth)
        self.assertEqual(code, 404)

        # InfHeartOS endpoints must be removed (404)
        for removed in ("/api/infheart", "/api/infheart_start"):
            code, _ = self._req("POST", removed, body={}, headers=auth)
            self.assertEqual(code, 404, "%s should be removed" % removed)
        self.assertFalse((BRIDGE_DIR / "infheart_start.py").exists())


class TestMCPTools(_IsolatedDataMixin, unittest.TestCase):
    def setUp(self):
        self._isolate_data()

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
                "plan": {"goal": "VRM"},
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
        self.assertEqual(detail["plan"], {"goal": "VRM"})
        self.assertTrue(detail["skills"]["found"])
        self.assertIn("TripoMCP", detail["tripo_rule"])
        self.assertIn("画像生成", detail["tripo_rule"])
        self.assertIn("Smartmesh P2.0", detail["tripo_rule"])
        self.assertIn("T-pose", detail["tripo_rule"])
        self.assertIn("TripoMCP", chara_bridge.INSTRUCTIONS)
        self.assertIn("Smartmesh P2.0", chara_bridge.INSTRUCTIONS)
        self.assertIn("credit_rule", detail)

        # t_progress
        pr = chara_bridge.t_progress({"id": rid, "message": "診断を実行中"})
        self.assertTrue(pr["ok"])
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

        # t_credits
        cr = chara_bridge.t_credits(
            {"id": rid, "balance": 500, "used": 40, "kind": "model", "count": 1, "model": "P2.0"}
        )
        self.assertTrue(cr["ok"])
        self.assertEqual(cr["credits"]["balance"], 500.0)
        self.assertEqual(cr["budget"]["used"], 40.0)
        self.assertEqual(cr["budget"]["left"], 60.0)

        # t_complete
        comp = chara_bridge.t_complete({"id": rid, "summary": "5項目診断完了"})
        self.assertTrue(comp["ok"])
        self.assertEqual(chara_bridge.load_req(rid)["status"], "done")

        # t_fail on second request
        req2 = chara_bridge.create_request({"step": 4, "title": "失敗ケース"})
        fl = chara_bridge.t_fail({"id": req2["id"], "reason": "テスト失敗"})
        self.assertTrue(fl["ok"])
        self.assertEqual(chara_bridge.load_req(req2["id"])["status"], "error")


if __name__ == "__main__":
    unittest.main()
