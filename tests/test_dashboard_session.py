"""Local session + VM guard integration without OpenStack or user secrets."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID

from fastapi.testclient import TestClient
from backend.main import app
from backend import dashboard_session as auth, guarded_controls as guard

TOKEN = "a" * 48
HEADERS = {"Origin": auth.ORIGIN, "X-CloudPilot": "dashboard", "X-Control-Mode": "live"}
KEY = str(UUID(int=2))
URL = "/api/openstack/servers/" + KEY + "/start"


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(auth, "_sessions", {}))
        self.enterContext(patch.object(auth, "_failures", auth.deque()))
        self.env = {"CLOUDPILOT_ADMIN_TOKEN": TOKEN, "CLOUDPILOT_CONTROL_MODE": "live",
                    "CLOUDPILOT_WEB_01": str(UUID(int=1)), "CLOUDPILOT_WEB_02": KEY}
        self.enterContext(patch.object(auth, "config", return_value=self.env))
        self.enterContext(patch.object(guard, "dotenv_values", return_value=self.env))
        self.connect = self.enterContext(patch.object(guard.controls, "get_controller"))
        self.connect.return_value.session.get_project_id.return_value = "demo"
        self.connect.return_value.compute.get_server.return_value = SimpleNamespace(
            id=KEY, project_id="demo", name="cloudpilot-web-02", status="SHUTOFF")
        self.start = self.enterContext(patch.object(guard.controls, "start_server"))
        self.c = TestClient(app, base_url=auth.ORIGIN, client=("127.0.0.1", 3123))

    def login(self, token=TOKEN):
        return self.c.post("/api/session/login", json={"token": token}, headers=HEADERS)

    def test_dashboard_redirect_and_read_gate(self):
        self.assertEqual(self.c.get("/").url.path, "/login.html")
        for path in ("/api/live", "/api/status", "/api/traffic", "/api/openstack/servers", "/api/docs", "/api/openapi.json"):
            self.assertEqual(self.c.get(path).status_code, 401)
        self.assertEqual(self.c.post(URL, headers={**HEADERS, "X-Admin-Token": TOKEN}).status_code, 401)
        self.connect.assert_not_called()

    def test_limit(self):
        for _ in range(5):
            self.assertEqual(self.login("bad").status_code, 401)
        self.assertEqual(self.login("bad").status_code, 429)

    def test_host_origin(self):
        self.assertEqual(self.c.get("/", headers={"host": "192.168.1.107:8080"}).status_code, 403)
        self.login()
        self.assertEqual(self.c.post(URL, headers={"Origin":auth.ORIGIN}).status_code, 403)
        self.assertEqual(self.c.post(URL, headers={**HEADERS, "Origin":"http://other"}).status_code, 403)
        self.connect.assert_not_called()

    def test_login_one_click_and_logout(self):
        response = self.login()
        cookie = response.headers["set-cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("samesite=strict", cookie.lower())
        self.assertNotIn(TOKEN, cookie)
        self.assertIn("cpLogout", self.c.get("/").text)
        self.assertTrue(self.c.get("/api/session").json()["live"])
        self.assertEqual(self.c.post(URL, headers=HEADERS).status_code, 202)
        self.start.assert_called_once()
        old = self.c.cookies.get(auth.COOKIE)
        self.assertEqual(self.c.post("/api/session/logout", headers=HEADERS).status_code, 200)
        self.assertEqual(self.c.post(URL, headers={**HEADERS, "Cookie": auth.COOKIE+"="+old}).status_code, 401)
        self.start.assert_called_once()

    def test_expiry(self):
        self.login()
        with patch.object(auth, "monotonic", return_value=auth.monotonic()+auth.TTL+1):
            self.assertEqual(self.c.post(URL, headers=HEADERS).status_code, 401)
        self.connect.assert_not_called()

    def test_preview(self):
        self.login()
        self.env["CLOUDPILOT_CONTROL_MODE"] = "preview"
        self.assertEqual(self.c.post(URL, headers=HEADERS).json()["mode"], "preview")
        self.start.assert_not_called()
