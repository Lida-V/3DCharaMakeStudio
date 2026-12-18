"""HTTP boundary tests using only the existing local test harness."""
import unittest
from unittest.mock import patch
import test_bridge


class TestWebMCPHTTP(test_bridge._IsolatedDataMixin, unittest.TestCase):
    _stop_server = test_bridge.TestHTTPBridge._stop_server
    setUp = test_bridge.TestHTTPBridge.setUp
    _req = test_bridge.TestHTTPBridge._req

    def test_http(self):
        cb = test_bridge.chara_bridge
        html = cb.DATA / "fixture.html"
        html.parent.mkdir(parents=True, exist_ok=True)
        html.write_text("<html><head></head><body></body></html>", encoding="utf-8")
        with patch.object(cb, "APP", html):
            code, page = self._req("GET", "/")
            self.assertEqual(code, 200)
            self.assertIn(b"/studio-webmcp.js", page)
        self.assertIn(b"registerTool", self._req("GET", "/studio-webmcp.js")[1])
        rid = "20260101-000001-aaaa"
        cb.save_req(dict(id=rid, status="pending", results=[]))
        headers = {"X-Bridge-Token": self.token}
        data = dict(workspace_id=cb._http._workspace_id(), action="claim", session="a"*64, id=rid)
        url = "/api/webmcp"
        self.assertEqual(self._req("POST", url, data)[0], 403)
        self.assertEqual(self._req("POST", url, data, dict(headers, Origin="https://example.org"))[0], 403)
        self.assertEqual(self._req("POST", url, dict(data,workspace_id="other"), headers)[0], 409)
        self.assertEqual(self._req("POST", url, data, headers)[1]["status"], "working")
        self.assertEqual(self._req("POST", "/api/cancel", {"id":rid}, headers)[0], 200)
        self.assertEqual(self._req("POST", url, dict(data,action="progress",message="x"), headers)[0], 409)
        self.assertEqual(cb.load_req(rid)["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
