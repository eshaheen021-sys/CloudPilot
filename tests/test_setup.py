"""Exercise the lab installer without touching a cloud, sudo or system services."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipIf(sys.platform == "win32", "Requires Linux installer environment")
class InstallerTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(ROOT)
        source = (ROOT / "setup.sh").read_text().split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
        self.env = ns = {"__name__": "installer"}
        with patch.object(sys, "argv", ["setup", "--bind", "192.168.56.10"]):
            exec(compile(source, "setup.sh", "exec"), ns)
        self.project = "a" * 32
        self.servers, self.fips, self.rules, self.writes = [], [], [], []
        self.key = self.root / ".ssh/cloudpilot-key"
        self.key.parent.mkdir()
        self.key.touch()
        Path(str(self.key) + ".pub").write_text("ssh-ed25519 example")
        ns.update(
            key=self.key,
            cfg=self.root / "cfg",
            lb_unit=self.root / "lb.service",
            net_unit=self.root / "net.service",
            available=lambda: 2500,
            run=self.command,
            health=self.health,
            write_root=self.write,
            service=self.write,
            os=unittest.mock.Mock(geteuid=lambda: 1000),
            shutil=unittest.mock.Mock(which=lambda _: True),
        )
        self.counter = 0
        self.used = []
        self.healthy = True
        proc = patch.object(ns["subprocess"], "run", side_effect=AssertionError("unexpected subprocess"))
        self.addCleanup(proc.stop)
        proc.start()
        self.proc = proc
        nap = patch.object(ns["time"], "sleep")
        nap.start()
        self.addCleanup(nap.stop)

    def test_metrics_idempotent_and_local_only(self):
        ns = self.env
        cfg = ns["cfg"]
        original = ns["marker"] + " cloudpilot\nbackend cloudpilot_servers\n"
        cfg.write_text(original)
        ns["lb_unit"].write_text("Description=CloudPilot Load Balancer")
        commands = []

        def command(*args):
            commands.append(args)
            if args[0] == "curl":
                return "cloudpilot_frontend,FRONTEND,\ncloudpilot_servers,BACKEND,"
            return ""

        ns["run"] = command
        with patch.object(sys, "argv", ["setup", "--metrics"]):
            ns["enable_metrics"]()
            ns["enable_metrics"]()
        self.assertEqual(cfg.read_text().count("bind 127.0.0.1:9101"), 1)
        self.assertEqual(Path(str(cfg)+".before-metrics").read_text(), original)
        self.assertEqual(sum("restart" in cmd for cmd in commands), 1)
        self.assertFalse(any("openstack" in cmd for cmd in commands))

    def test_metrics_restores_config_on_missing_stats(self):
        ns = self.env
        original = ns["marker"] + " cloudpilot\nbackend cloudpilot_servers\n"
        ns["cfg"].write_text(original)
        ns["lb_unit"].write_text("Description=CloudPilot Load Balancer")
        ns["run"] = lambda *args: ""
        with patch.object(sys, "argv", ["setup", "--metrics"]), self.assertRaises(ValueError):
            ns["enable_metrics"]()
        self.assertEqual(ns["cfg"].read_text(), original)

    def write(self, path, text):
        self.writes.append(path.name)
        path.write_text(text)

    def health(self, ip, port):
        if port == 8001:
            return "web-0" + ip[-1]
        if self.healthy:
            self.counter += 1
            return "web-0" + str(self.counter % len(self.servers) + 1)

    def command(self, *args):
        if args[0] == "sudo" or args[0] == "ss":
            return ""
        if args[0] == "/usr/sbin/haproxy":
            self.assertIn("http-check expect status 200", Path(args[-1]).read_text())
            return ""
        if args[0] == "ip":
            if "addr" in args:
                return '[{"ifname":"enp0s8","addr_info":[{"local":"192.168.56.10"}]}]'
            return '[{"dev":"br-ex","prefsrc":"172.24.4.1"}]'
        self.assertEqual(args[0], "openstack")
        if args[1] == "token":
            return self.project
        if args[1:3] == ("keypair", "show"):
            return "ssh-ed25519 example"
        return json.dumps(self.cloud(args[1:]))

    def cloud(self, a):
        results = {
            "network show private": {"id": "private"},
            "network show public": {"id": "public", "name": "public", "router:external": True},
            "subnet list": [{"ID": "sub", "Subnet": "172.24.4.0/24"}],
            "subnet show": {"gateway_ip": "172.24.4.1", "cidr": "172.24.4.0/24"},
            "flavor show": {"id": "d1", "ram": 512, "disk": 5},
            "image list": [{"Name": "cloudpilot-ubuntu-24.04", "ID": "img", "Status": "active"}],
            "image show": {"virtual_size": 3758096384},
            "keypair list": [{"Name": "cloudpilot-key"}],
            "security group list": [{"Name": "cloudpilot-web", "ID": "sg"}],
            "security group rule list": self.rules,
            "server list": self.servers,
            "server show": {
                "status": "ACTIVE",
                "key_name": "cloudpilot-key",
                "project_id": self.project,
                "security_groups": [{"name": "cloudpilot-web"}],
                "properties": {"cloudpilot_setup": "v1"},
            },
            "floating ip list": self.fips,
        }
        for key, value in results.items():
            if " ".join(a).startswith(key):
                return value
        if a[:2] == ("port", "list"):
            return [{"ID": "port" + a[3]}]
        self.writes.append(" ".join(a[:3]))
        if a[:4] == ("security", "group", "rule", "create"):
            port = a[a.index("--dst-port") + 1] if "--dst-port" in a else ""
            self.rules.append(
                {
                    "IP Protocol": a[a.index("--protocol") + 1],
                    "IP Range": a[a.index("--remote-ip") + 1],
                    "Port Range": port + ":" + port,
                }
            )
        elif a[:2] == ("server", "create"):
            self.assertIn("--use-config-drive", a)
            self.used.append(Path(a[a.index("--user-data") + 1]).read_text())
            sid = str(len(self.servers) + 1)
            self.servers.append({"Name": a[a.index("--wait") + 1], "ID": sid})
            return {"id": sid}
        elif a[:3] == ("floating", "ip", "create"):
            ip = "172.24.4.1" + str(len(self.fips) + 1)
            self.fips.append(
                {
                    "Port": None,
                    "Floating IP Address": ip,
                    "Floating Network": "public",
                    "Description": a[a.index("--description") + 1],
                }
            )
            return {"floating_ip_address": ip}
        elif a[:4] == ("server", "add", "floating", "ip"):
            self.fips[-1]["Port"] = "port" + a[4]
        else:
            self.fail(a)

    def deploy(self):
        # A package install is simulated, never executed on the runner.
        with patch.object(subprocess, "run", side_effect=self.install):
            self.env["main"]()

    def install(self, argv, **kwargs):
        self.assertEqual(argv[:2], ["sudo", "apt-get"])

    def prepare_tuning(self):
        self.deploy()
        ns = self.env
        tuned = ns["cfg"].read_text()
        self.assertEqual(tuned.count("check inter 2s fall 2 rise 2"), 2)
        self.assertIn("bind 127.0.0.1:9101", tuned)
        self.assertEqual(tuned.count("option redispatch 1"), 1)
        self.assertIn("retry-on conn-failure empty-response response-timeout 502 503 504", tuned)
        self.assertIn("http-request disable-l7-retry unless METH_GET or METH_HEAD", tuned)
        original = tuned.replace(ns["RETRY_POLICY"], "").replace("inter 2s fall 2", "inter 3s fall 3")
        ns["cfg"].write_text(original)
        self.writes.clear()
        self.restarts = 0

        def proxy_only(*cmd):
            if cmd[0] == "/usr/sbin/haproxy":
                return self.command(*cmd)
            self.assertIn(cmd, [
                ("sudo", "systemctl", action, ns["lb_unit"].name)
                for action in ("restart", "is-active")
            ])
            if cmd[2] == "restart":
                self.restarts += 1
            return ""

        ns["run"] = proxy_only
        return original, tuned

    def tune(self, *options):
        args = self.env["args"]
        args.restore_haproxy = "--restore-haproxy" in options
        args.tune_haproxy = "--tune-haproxy" in options
        args.check = "--check" in options
        with patch.object(sys, "argv", ["setup", *options]):
            self.env["main"]()

    def test_tune_preview_apply_rerun_restore(self):
        original, tuned = self.prepare_tuning()
        self.tune("--tune-haproxy", "--check")
        self.assertFalse(self.writes)
        self.assertEqual(self.restarts, 0)
        self.tune("--tune-haproxy")
        self.assertEqual(self.env["cfg"].read_text(), tuned)
        self.tune("--tune-haproxy")
        self.assertEqual(self.restarts, 1)
        self.assertEqual(self.writes, ["cfg.before-tuning", "cfg"])
        self.assertEqual((self.root / "cfg.before-tuning").read_text(), original)
        self.tune("--restore-haproxy")
        self.assertEqual(self.env["cfg"].read_text(), original)
        self.assertEqual(self.restarts, 2)

    def test_existing_retry_policy_with_blank_lines_is_preserved(self):
        _, tuned = self.prepare_tuning()
        manual = tuned.replace("    timeout connect 500ms", "\n  timeout connect 500ms  # lab")
        self.env["cfg"].write_text(manual)
        self.tune("--tune-haproxy")
        self.assertFalse(self.writes)
        self.assertEqual(self.restarts, 0)

    def test_conflicting_retries_are_rejected(self):
        _, tuned = self.prepare_tuning()
        self.env["cfg"].write_text(tuned.replace("retries 1", "retries 3"))
        with self.assertRaises(SystemExit):
            self.tune("--tune-haproxy")
        self.assertFalse(self.writes)

    def test_restore_legacy_health_only_backup(self):
        original, _ = self.prepare_tuning()
        (self.root / "cfg.before-tuning").write_text(original)
        self.env["cfg"].write_text(original.replace("inter 3s fall 3", "inter 2s fall 2"))
        self.tune("--restore-haproxy")
        self.assertEqual(self.env["cfg"].read_text(), original)

    def test_tuning_skips_unhealthy_pool(self):
        self.prepare_tuning()
        self.healthy = False
        with self.assertRaises(SystemExit):
            self.tune("--tune-haproxy")
        self.assertFalse(self.writes)
        self.assertEqual(self.restarts, 0)

    def test_tuning_rolls_back_if_one_member_disappears(self):
        original, _ = self.prepare_tuning()
        self.env["health"] = lambda ip, port: "web-01" if self.restarts else self.health(ip, port)
        with self.assertRaises(SystemExit):
            self.tune("--tune-haproxy")
        self.assertEqual(self.env["cfg"].read_text(), original)
        self.assertEqual(self.restarts, 2)

    def test_tuning_rejects_custom_config_and_unrelated_options(self):
        original, _ = self.prepare_tuning()
        with self.assertRaises(SystemExit):
            self.tune("--tune-haproxy", "--count", "2")
        self.env["cfg"].write_text(original.replace("web-02", "custom"))
        with self.assertRaises(SystemExit):
            self.tune("--tune-haproxy")
        self.assertFalse(self.writes)

    def test_restore_rejects_later_address_changes(self):
        _, tuned = self.prepare_tuning()
        self.tune("--tune-haproxy")
        changed = tuned.replace(":9000", ":8080")
        self.env["cfg"].write_text(changed)
        with self.assertRaises(SystemExit):
            self.tune("--restore-haproxy")
        self.assertEqual(self.env["cfg"].read_text(), changed)
        self.assertEqual(self.restarts, 1)

    def test_two_nodes_and_rerun(self):
        self.deploy()
        self.assertEqual([len(x) for x in (self.servers, self.fips, self.rules)], [2, 2, 3])
        self.assertNotEqual(*self.used)
        self.writes.clear()
        self.deploy()
        self.assertFalse(self.writes)

    def test_check_and_memory_guard(self):
        self.env["args"].check = True
        self.deploy()
        self.env["args"].check = False
        self.env["available"] = lambda: 580
        with self.assertRaisesRegex(SystemExit, "MiB"):
            self.deploy()
        self.assertFalse(self.writes)

    def test_preserve_previous_config_on_failed_proxy(self):
        self.env["args"].count = 1
        self.deploy()
        old = self.env["cfg"].read_text()
        self.env["args"].count = 2
        self.healthy = False
        with self.assertRaisesRegex(SystemExit, "HAProxy"):
            self.deploy()
        self.assertEqual(old, self.env["cfg"].read_text())

    def test_duplicate_name_is_rejected(self):
        self.servers.extend([{"Name": "cloudpilot-web-01"}] * 2)
        with self.assertRaisesRegex(SystemExit, "Ambiguous"):
            self.deploy()
        self.assertFalse(self.writes)

    def test_fresh_project_creation_and_resume(self):
        cloud = self.cloud
        self.key.unlink()
        Path(str(self.key) + ".pub").unlink()

        def fresh(a):
            if a[:2] in (("keypair", "list"), ("image", "list")) or a[:3] == ("security", "group", "list"):
                return []
            if a[:3] == ("security", "group", "create"):
                return {"id": "sg"}
            if a[:2] == ("image", "create"):
                return {"id": "img"}
            return cloud(a)

        self.cloud = fresh
        cmd = self.command

        def first(*a):
            if a[0] == "ssh-keygen":
                self.key.touch()
                Path(str(self.key) + ".pub").write_text("ssh-ed25519 example")
                return ""
            if a[0] == "curl":
                return "abc *ubuntu-24.04-minimal-cloudimg-amd64.img"
            if a[0] == "sha256sum":
                return "abc filename"
            if a[:3] == ("openstack", "keypair", "create"):
                return ""
            return cmd(*a)

        self.env["run"] = first
        self.deploy()
        self.cloud = cloud
        self.env["run"] = cmd
        self.writes.clear()
        self.deploy()
        self.assertFalse(self.writes)

    def test_unrelated_listener_is_preserved(self):
        self.env["cfg"].write_text("unrelated configuration")
        self.env["lb_unit"].write_text("unrelated unit")
        with self.assertRaisesRegex(SystemExit, "Existing HAProxy"):
            self.deploy()
        self.assertFalse(self.writes)
