import time
import unittest

from backend.traffic import Traffic, parse


def snapshot(status="UP", age=1, downs=0, hits=5, pool="UP"):
    return f"""# pxname,svname,status,hrsp_2xx,hrsp_3xx,hrsp_4xx,hrsp_5xx,lastchg,chkdown,
cloudpilot_frontend,FRONTEND,OPEN,{hits + 5},1,1,2,,,
cloudpilot_servers,web-01,{status},{hits},1,1,0,{age},{downs},
cloudpilot_servers,web-02,{pool},5,0,0,1,2,0,
cloudpilot_servers,BACKEND,{pool},{hits + 5},1,1,1,2,0,
other,web-03,UP,99,0,0,0,0,0,
"""


class TrafficTests(unittest.TestCase):
    def setUp(self):
        self.monitor = Traffic()
        self.monitor.enabled = True
        self.tick = time.monotonic()

    def sample(self, offset, **kwargs):
        self.monitor.observe(snapshot(**kwargs), 1700000000 + offset, self.tick + offset)
        return self.monitor.report()

    def test_frontend_includes_proxy_errors(self):
        current = self.sample(0)["current"]
        self.assertEqual(current["front"], {"ok": 11, "failed": 3, "total": 14})
        self.assertEqual(sum(v["total"] for v in current["members"].values()), 13)
        self.assertEqual(
            self.sample(2, hits=8)["samples"][-1]["delta"], {"web-01": 3, "web-02": 0, "ok": 3, "failed": 0}
        )

    def test_single_recovery_uses_proxy_age(self):
        self.sample(0)
        self.sample(2, status="DOWN", age=1, downs=1)
        self.sample(4, status="DOWN", age=3, downs=1)
        self.sample(6, status="UP 1/3", age=1, downs=1)
        events = self.sample(8, age=3, downs=1)["incidents"]
        self.assertEqual(len(events), 1)
        self.assertEqual((events[0]["state"], events[0]["seconds"]), ("recovered", 4))

    def test_pool_outage_separate(self):
        events = self.sample(0, status="DOWN", pool="DOWN")["incidents"]
        self.assertEqual({e["name"] for e in events}, {"web-01", "web-02", "BACKEND"})

    def test_disconnect_never_reports_recovery(self):
        self.sample(0, status="DOWN")
        self.monitor.disconnect()
        self.assertIsNone(self.monitor.report()["current"])
        data = self.sample(2)
        self.assertEqual(data["incidents"][0]["state"], "interrupted")
        self.assertIsNone(data["samples"][-1]["delta"])

    def test_gap_and_counter_reset(self):
        self.sample(0, status="DOWN")
        self.assertEqual(self.sample(20)["incidents"][0]["state"], "interrupted")
        data = self.sample(22, hits=0)
        self.assertEqual(data["resets"], 1)
        self.assertIsNone(data["samples"][-1]["delta"])

    def test_partial_feed_rejected(self):
        with self.assertRaises(ValueError):
            parse(snapshot().split("cloudpilot_servers,BACKEND")[0])
