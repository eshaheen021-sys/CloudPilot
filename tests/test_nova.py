import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.nova import describe

from backend import dashboard_session as auth
path = "/api/openstack/servers"
config = dict(OS_AUTH_URL="http://localhost/identity/v3",
              OS_APPLICATION_CREDENTIAL_ID="example",
              OS_APPLICATION_CREDENTIAL_SECRET="test-secret")


@patch.dict(os.environ, config)
class TestNova(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, base_url=auth.ORIGIN, client=("127.0.0.1", 50000))
        self.addCleanup(self.client.close)
        sessions = patch.dict(auth._sessions, {"unit": auth.monotonic() + 60})
        sessions.start()
        self.addCleanup(sessions.stop)
        self.client.cookies.set(auth.COOKIE, "unit")

    @patch("backend.nova.read_inventory")
    def test_inventory(self, read):
        vm = SimpleNamespace(id="1", name="test", status="SHUTOFF",
                             created_at=None, flavor={"ram": 256},
                             addresses={"private": [{"version": 4, "addr": "10.42.0.3"}]})
        read.return_value = [describe(vm)]
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["servers"][0]["status"], "SHUTOFF")
        self.assertEqual(data["servers"][0]["ipv4"], ["10.42.0.3"])

    @patch("backend.nova.read_inventory", return_value=[])
    def test_empty(self, read):
        self.assertEqual(self.client.get(path).json(), {"total": 0, "servers": []})

    @patch("backend.nova.read_inventory", side_effect=TimeoutError("test-secret"))
    def test_outage(self, read):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("test-secret", response.text)

    @patch.dict(os.environ, {"OS_APPLICATION_CREDENTIAL_SECRET": ""})
    def test_missing_secret(self):
        self.assertEqual(self.client.get(path).status_code, 503)
