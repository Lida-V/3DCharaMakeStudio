"""Run with python3 tests/test_webmcp.py. No model or provider calls."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bridge"))
import chara_bridge as cb
import bridge_webmcp as web


class BrowserJobs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = Path(tmp.name).resolve()
        env = patch.multiple(cb, SESSION_WORKSPACE=self.ws, DATA=self.ws / "data",
                             WAIT_HB=self.ws / "wait.json", HEALTH=self.ws / "health.json",
                             CREDITS=self.ws / "credits.json")
        env.start()
        self.addCleanup(env.stop)
        self.scope = cb._http._workspace_id()
        self.rid = "20260101-000001-abcd"
        self.other = "20260101-000002-eeee"
        for rid in [self.rid, self.other]:
            cb.save_req(dict(id=rid, status="pending", prompt="test", results=[],
                             files={"secret": "/hidden"}, text="private"))
        self.work = self.ws / "99_work"
        self.work.mkdir()

    def call(self, action, **kw):
        args = dict(action=action, workspace_id=self.scope, id=self.rid, session="a"*64)
        args.update(kw)
        return web.dispatch(cb, self.scope, args)

    def test_read_and_wait_do_not_pick_up(self):
        with patch.object(cb, "detect_tripo_mcp_config", return_value={"detected": True}):
            self.assertTrue(self.call("status")["tripo_config_detected"])
        before = cb.load_req(self.rid)
        self.assertTrue(self.call("wait")["ready"])
        self.assertNotIn("files", self.call("read"))
        self.assertNotIn("text", self.call("read"))
        self.assertEqual(before, cb.load_req(self.rid))
        for args in [dict(workspace_id="wrong"), dict(id="../anything")]:
            with self.assertRaises(web.Refused):
                self.call("claim", **args)

    def test_single_owner_and_pause(self):
        with patch.object(cb, "_wait_active", return_value=True):
            with self.assertRaises(web.Refused):
                self.call("claim")
        self.call("claim")
        with self.assertRaises(web.Refused):
            self.call("claim")
        with self.assertRaises(web.Refused):
            self.call("progress", session="b"*64, message="x")
        self.call("progress", message="ok")
        self.assertEqual(self.call("confirm", message="review")["status"], "waiting_user")
        with self.assertRaises(web.Refused):
            self.call("claim")
        req = cb.load_req(self.rid)
        req.update(status="working", resume_pending=True)
        cb.save_req(req)
        self.assertTrue(self.call("read")["ready"])
        self.call("claim")
        self.assertEqual(self.call("release")["status"], "pending")
        self.assertEqual(cb.load_req(self.other)["status"], "pending")

    def test_scoped_media(self):
        self.call("claim")
        (self.ws / "outside.glb").write_bytes(b"fixture")
        (self.work / "test.glb").write_bytes(b"fixture")
        for filename in ("../outside.glb", "/tmp/a.png", "test.py", ".key", "sub/a.glb"):
            with self.assertRaises(web.Refused):
                self.call("result", filename=filename)
        self.assertTrue(self.call("result", filename="test.glb")["shown_in_app"])
        with self.assertRaises(web.Refused):
            self.call("result", filename="test.glb")
        self.assertEqual(self.call("read")["result_count"], 1)


if __name__ == "__main__":
    unittest.main()
