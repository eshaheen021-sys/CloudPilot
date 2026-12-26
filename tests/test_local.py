"""Smoke test the launcher on free local ports 8000-8002."""
import json
from pathlib import Path
import subprocess
import sys
import time
import unittest
from urllib.request import ProxyHandler, build_opener

client = build_opener(ProxyHandler({}))


def get(path):
    with client.open("http://127.0.0.1:8000" + path, timeout=5) as response:
        return response.read()


class LocalTest(unittest.TestCase):
    def test_stop_and_recovery(self):
        with subprocess.Popen([sys.executable, "run_local.py"], stdin=subprocess.PIPE,
                              cwd=Path(__file__).resolve().parents[1], text=True) as launcher:
            try:
                for step, expected in enumerate(([True, True], [False, True], [True, True])):
                    deadline = time.monotonic() + 15
                    actual = None
                    while time.monotonic() < deadline:
                        self.assertIsNone(launcher.poll())
                        try:
                            members = json.loads(get("/api/status"))["members"]
                            self.assertEqual([m["instance"] for m in members], ["web-01", "web-02"])
                            actual = [m["ready"] for m in members]
                            if actual == expected:
                                break
                        except OSError:
                            pass
                        time.sleep(0.25)
                    self.assertEqual(actual, expected)
                    with client.open("http://127.0.0.1:8000/api/live", timeout=6) as feed:
                        self.assertEqual(feed.headers.get_content_type(), "text/event-stream")
                        for line in feed:
                            if not line.startswith(b"data: "):
                                continue
                            history = json.loads(line[6:])
                            states = [m["ready"] for m in history[-1]["members"]]
                            if states == expected or time.monotonic() >= deadline:
                                break
                        self.assertEqual(states, expected)
                        self.assertLessEqual(len(history), 60)
                    print("Stream and snapshot readiness:", actual, flush=True)
                    if step < 2:
                        launcher.stdin.write("1\n")
                        launcher.stdin.flush()
                self.assertIn(b"Instance health", get("/"))
                self.assertIn(b"/api/status", get("/openapi.json"))
            finally:
                if launcher.poll() is None:
                    launcher.stdin.write("q\n")
                    launcher.stdin.flush()
                    launcher.wait(timeout=20)
