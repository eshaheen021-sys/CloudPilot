import subprocess
import unittest
from unittest.mock import patch, call

from infra.boot import start, enroll


class BootTest(unittest.TestCase):
    guests = [dict(label="web-01", id="1"), dict(label="web-02", id="2")]

    def test_sequential_only_once(self):
        with patch.object(start, "status", side_effect=["SHUTOFF","SHUTOFF","ACTIVE","ACTIVE","SHUTOFF","ACTIVE"]), \
             patch.object(start, "ready", side_effect=[False,True,True]) as ready, \
             patch.object(start, "memory", return_value=1200), patch.object(start, "nova") as nova, \
             patch.object(start.time, "sleep"):
            start.restore(self.guests)
            self.assertEqual(nova.call_args_list, [call("start","1"),call("start","2")])
            self.assertEqual(ready.call_args_list, [call(self.guests[0]),call(self.guests[0]),call(self.guests[1])])

    def test_existing_running_no_start(self):
        with patch.object(start, "status",return_value="ACTIVE"), patch.object(start,"ready",return_value=True), \
             patch.object(start, "nova") as nova:
            start.restore(self.guests)
            nova.assert_not_called()

    def test_wait_for_nova_and_memory(self):
        with patch.object(start, "status", side_effect=[subprocess.TimeoutExpired("nova",5),"SHUTOFF","SHUTOFF","ACTIVE"]), \
             patch.object(start, "ready",return_value=True),patch.object(start.time,"sleep"), \
             patch.object(start, "memory",side_effect=[300,900]),patch.object(start,"nova") as nova:
            start.restore(self.guests[:1])
            nova.assert_called_once_with("start","1")

    def test_private_gateway(self):
        config = "    bind 192.168.56.10:9000\n    server web-01 172.24.4.127:8001 check\n    server web-02 172.24.4.18:8001 check"
        rows = ['{"name":"cloudpilot-web-01","id":"aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa","addresses":{"private":["172.24.4.127"]}}',
                '{"name":"cloudpilot-web-02","id":"bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb","addresses":"private=172.24.4.18"}']
        with patch.object(enroll,"command",side_effect=rows):
            host, guests, cfg = enroll.discover(config,"192.168.56.1")
            self.assertEqual(host,"192.168.56.10")
            self.assertEqual(len(guests),2)
            self.assertEqual(cfg.count("reject unless { src 192.168.56.1/32"),3)
            self.assertNotIn("9101",cfg)
        with patch.object(enroll,"command",return_value=rows[0]):
            with self.assertRaises(ValueError):
                enroll.discover(config.replace(".127:",".100:"),"192.168.56.1")
