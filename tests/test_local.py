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
                steps = [
                    ([True, True], "1"),
                    ([False, True], "2"),
                    ([False, False], "2"),
                    ([False, True], "1"),
                    ([True, True], None),
                ]
                for step, (expected, toggle) in enumerate(steps):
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
                    if step == 0:
                        for port, name in [(8001, "web-01"), (8002, "web-02")]:
                            with client.open(f"http://127.0.0.1:{port}/", timeout=5) as page:
                                self.assertEqual(page.headers["X-CloudPilot-Instance"], name)
                                self.assertIn(b"/static/js/app.js", page.read())
                    if toggle:
                        launcher.stdin.write(toggle + "\n")
                        launcher.stdin.flush()
                transitions = []
                for row in history:
                    state = [member["ready"] for member in row["members"]]
                    if not transitions or transitions[-1] != state:
                        transitions.append(state)
                self.assertEqual(transitions[-len(steps):], [state for state, _ in steps])
                self.assertIn(b"Instance health", get("/"))
                self.assertIn(b"/api/status", get("/openapi.json"))
            finally:
                if launcher.poll() is None:
                    launcher.stdin.write("q\n")
                    launcher.stdin.flush()
                    launcher.wait(timeout=20)
