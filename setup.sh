#!/usr/bin/env bash
# CloudPilot lab installer. Run as the regular Ubuntu user, never sudo bash.
set -eo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ $EUID -eq 0 && ${1:-} != --help && ${1:-} != -h ]]; then
    echo "Run as a regular user, not root." >&2
    exit 1
fi
if [[ ${1:-} == --autostart || ${1:-} == --disable-autostart ]]; then
    [[ $# -eq 1 ]] || { echo "Use the boot option by itself."; exit 1; }
    exec bash infra/boot/install.sh "$1"
fi
if [[ ${1:-} == --dashboard ]]; then
    [[ $# -eq 1 ]] || { echo "Use --dashboard by itself." >&2; exit 1; }
    umask 077
    if [[ ! -x .venv/bin/python ]]; then python3 -m venv .venv; fi
    .venv/bin/python -m pip install -r requirements.txt
    # Keep the operator's OpenStack environment out of the read-only app.
    exec env -i HOME="$HOME" PATH=/usr/bin:/bin LANG=C.UTF-8 .venv/bin/python -c '
from getpass import getpass
from pathlib import Path
from dotenv import set_key
from backend.run_nova import main
if not Path(".env").exists():
    url = input("Keystone v3 URL: ").strip()
    key = input("Reader application credential ID: ").strip()
    secret = getpass("Reader secret: ").strip()
    if not all((url,key,secret)):
        raise SystemExit("All three values are required.")
    Path(".env").touch(mode=0o600, exist_ok=False)
    for field, value in zip(("OS_AUTH_URL","OS_APPLICATION_CREDENTIAL_ID","OS_APPLICATION_CREDENTIAL_SECRET"),(url,key,secret)):
        set_key(".env", field, value)
main()'
fi

if [[ " $* " != *" --tune-haproxy "* && " $* " != *" --restore-haproxy "* && ${1:-} != --metrics && ${1:-} != --help && ${1:-} != -h && -z ${OS_CLOUD:-} && -z ${OS_AUTH_URL:-} && -r /opt/stack/devstack/openrc ]]; then
    root_dir=$PWD
    cd /opt/stack/devstack
    set +e
    # shellcheck disable=SC1091
    source ./openrc demo demo
    set -e
    cd "$root_dir"
fi

exec python3 - "$@" <<'PY'
"""Single-host lab. All OpenStack operations run as the project user."""

import argparse
import base64
import fcntl
import gzip
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

parser = argparse.ArgumentParser(
    prog="bash setup.sh",
    description="Provision CloudPilot on an existing Ubuntu OpenStack lab.",
    epilog="Use --dashboard for a local dashboard. Use --autostart or --disable-autostart for Nova guests only.",
)
parser.add_argument("--tune-haproxy", action="store_true", help="tune managed health checks and HTTP retries; add --check to preview")
parser.add_argument("--restore-haproxy", action="store_true", help="restore the previous managed HAProxy configuration")
parser.add_argument("--metrics", action="store_true", help="enable read-only loopback statistics on the existing managed proxy only")
parser.add_argument("--check", action="store_true", help="inspect only, no provisioning")
parser.add_argument("--count", type=int, choices=[1, 2], default=2, help="minimum number of servers")
parser.add_argument("--bind", help="private IPv4 on this host for HAProxy, default Keystone IPv4")
parser.add_argument("--private", default="private", help="tenant network name or UUID")
parser.add_argument("--public", default="public", help="external network name or UUID")
parser.add_argument("--flavor", default="ds512M")
parser.add_argument(
    "--image", default="cloudpilot-ubuntu-24.04", help="Ubuntu cloud image with cloud-init and Python 3"
)
parser.add_argument("--prefix", default="cloudpilot", help="resource prefix for an independent project user")
parser.add_argument("--port", type=int, default=9000)
parser.add_argument("--wait", type=int, default=1200, help="seconds to wait for each guest HTTP endpoint")
parser.add_argument(
    "--lab-network", action="store_true", help="restore isolated DevStack br-ex and NAT on this host"
)
args = parser.parse_args()
prefix = args.prefix
home = Path.home()
key = home / ".ssh" / (prefix + "-key")
group = prefix + "-web"
marker = "# Managed by CloudPilot setup.sh"
unit_dir = Path("/etc/systemd/system")
lb_unit = unit_dir / "cloudpilot-lb.service"
cfg = Path("/etc/haproxy/cloudpilot.cfg")
net_unit = unit_dir / "cloudpilot-network.service"


def require(condition, message):
    if not condition:
        raise SystemExit("STOP: " + message)


def run(*cmd, data=None):
    return subprocess.run(cmd, text=True, input=data, stdout=subprocess.PIPE, check=True).stdout.strip()


def osc(*cmd):
    return json.loads(run("openstack", *cmd, "-f", "json"))


def one(rows, label):
    require(len(rows) <= 1, f"Ambiguous {label}. Resolve duplicate names before retrying.")
    return rows[0] if rows else None


def named(rows, name):
    return one([r for r in rows if r["Name"] == name], name)


def read(path):
    return path.read_text() if path.exists() else ""


def available():
    return int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())[1]) // 1024


def address(value):
    return str(ipaddress.IPv4Address(value))


def write_root(path, content):
    # Files are staged in a private directory and installed only at fixed destinations.
    with tempfile.TemporaryDirectory() as folder:
        stage = Path(folder) / "file"
        stage.write_text(content)
        run("sudo", "install", "-m", "0644", str(stage), str(path))


def service(path, text):
    if read(path) != text:
        write_root(path, text)
        run("sudo", "systemctl", "daemon-reload")
    run("sudo", "systemctl", "enable", path.name)
    run("sudo", "systemctl", "restart", path.name)
    run("sudo", "systemctl", "is-active", path.name)


def lab_network(cidr, gateway, external):
    # This mode is only for an isolated DevStack OVS bridge, never a physical uplink.
    require(Path("/opt/stack/devstack/openrc").exists(), "DevStack host required for --lab-network.")
    mapping = run("sudo", "ovs-vsctl", "get", "Open_vSwitch", ".", "external_ids:ovn-bridge-mappings")
    require(f"{external}:br-ex" in mapping.strip('"').split(","), "Unexpected OVN bridge mapping.")
    ports = run("sudo", "ovs-vsctl", "list-ports", "br-ex").splitlines()
    require(
        ports and all(p.startswith("patch-") for p in ports), "Expected isolated br-ex with patch ports only."
    )
    routes = json.loads(run("ip", "-j", "-4", "route", "show", "default"))
    require(len(routes) == 1, "Expected one default route.")
    nic = routes[0]["dev"]
    require(re.fullmatch(r"[a-zA-Z0-9_.-]+", nic) and nic != "br-ex", "Unsafe uplink.")
    require(cidr.is_private and ipaddress.IPv4Address(gateway) in cidr, "Expected private lab subnet.")
    old = read(net_unit)
    if old and not old.startswith(marker):
        require(
            "Description=Restore CloudPilot DevStack networking" in old
            and f"{gateway}/{cidr.prefixlen}" in old
            and f"-o {nic} " in old,
            "Existing network unit differs. Review it manually.",
        )
        run("sudo", "systemctl", "enable", net_unit.name)
        run("sudo", "systemctl", "restart", net_unit.name)
        return
    rule = f"POSTROUTING -s {cidr} -o {nic} -j MASQUERADE"
    unit = f"""{marker}
[Unit]
Description=Restore CloudPilot DevStack networking
Wants=network-online.target
After=network-online.target openvswitch-switch.service
StartLimitIntervalSec=0
[Service]
Type=oneshot
RemainAfterExit=yes
Restart=on-failure
RestartSec=10s
ExecStart=/usr/sbin/ip link set br-ex up
ExecStart=/usr/sbin/ip address replace {gateway}/{cidr.prefixlen} dev br-ex
ExecStart=/bin/sh -ec 'grep -qx 1 /proc/sys/net/ipv4/ip_forward || /usr/sbin/sysctl -w net.ipv4.ip_forward=1'
ExecStart=/bin/sh -ec '/usr/sbin/iptables -w 5 -t nat -C {rule} || /usr/sbin/iptables -w 5 -t nat -A {rule}'
[Install]
WantedBy=multi-user.target
"""
    require(not old or old == unit, "Network unit changed. Review it before reconfiguration.")
    service(net_unit, unit)


def guest_script(label):
    # Embed only reviewed static assets. No Git, pip, cloud secrets or guest DNS needed.
    files = {
        "index.html": Path("demo/templates/index.html")
        .read_text()
        .replace("{{DASHBOARD_URL}}", "http://127.0.0.1:8080"),
        "health": json.dumps({"status": "ok", "instance": label}),
    }
    for name in ("static/css/style.css", "static/js/app.js", "static/images/logo.svg"):
        files[name] = Path("demo", name).read_text()
    script = """#!/bin/bash
set -eu
cd /home/ubuntu
mkdir -p website/static/{css,js,images}
grep -qw "$(hostname)" /etc/hosts || echo "127.0.1.1 $(hostname)" >> /etc/hosts
"""
    for name, content in files.items():
        encoded = base64.b64encode(gzip.compress(content.encode(), mtime=0)).decode()
        script += f"echo {encoded} | base64 -d | gzip -d > website/{name}\n"
    script += """chown -R ubuntu:ubuntu website
cat >/etc/systemd/system/cloudpilot-web.service <<'UNIT'
[Unit]
Description=CloudPilot demo
After=network.target
[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/website
ExecStart=/usr/bin/python3 -m http.server 8001 --bind 0.0.0.0
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now cloudpilot-web
"""
    require(len(script.encode()) <= 65535, "Nova user-data limit exceeded.")
    return script


def upload_image():
    base = "https://cloud-images.ubuntu.com/minimal/releases/noble/release/"
    name = "ubuntu-24.04-minimal-cloudimg-amd64.img"
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / name
        download = ["curl", "--retry", "3", "-fsSL", "--proto", "=https"]
        sums = run(*download, base + "SHA256SUMS")
        expected = next(line.split()[0] for line in sums.splitlines() if line.split()[-1].lstrip("*") == name)
        run(*download, base + name, "-o", str(target))
        require(run("sha256sum", str(target)).split()[0] == expected, "Ubuntu image checksum mismatch.")
        return osc(
            "image",
            "create",
            args.image,
            "--private",
            "--disk-format",
            "qcow2",
            "--container-format",
            "bare",
            "--file",
            str(target),
        )["id"]


def prepare_key(existing):
    if not existing:
        key.parent.mkdir(mode=0o700, exist_ok=True)
    pub = Path(str(key) + ".pub")
    if not key.exists():
        require(
            not existing and not pub.exists(),
            f"Missing private key {key}. Restore it or choose another prefix.",
        )
        run("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key))
    require(pub.exists(), f"Restore {pub} first.")
    if existing:
        remote = run("openstack", "keypair", "show", "--public-key", key.name)
        require(remote.split()[:2] == pub.read_text().split()[:2], "Cloud and local SSH public keys differ.")
    else:
        run("openstack", "keypair", "create", "--public-key", str(pub), key.name)


def prepare_group(existing, source):
    gid = existing["ID"] if existing else osc("security", "group", "create", group)["id"]
    rules = osc("security", "group", "rule", "list", "--ingress", gid)
    for proto, port in (("tcp", "22"), ("tcp", "8001"), ("icmp", "")):
        if any(
            r["IP Protocol"] == proto
            and r["IP Range"] in (source, source + "/32")
            and (not port or str(r["Port Range"]) in (port, port + ":" + port))
            for r in rules
        ):
            continue
        opts = ["--dst-port", port] if port else []
        run(
            "openstack",
            "security",
            "group",
            "rule",
            "create",
            "--ingress",
            "--protocol",
            proto,
            "--remote-ip",
            source + "/32",
            *opts,
            gid,
        )
    return gid


def floating(sid, network, external, project, new):
    port = one(osc("port", "list", "--server", sid, "--network", network), "server port")
    require(port, "No port on the requested private network.")
    rows = osc("floating", "ip", "list", "--long", "--project", project)
    tag = "cloudpilot-" + sid
    linked = one([r for r in rows if r["Port"] == port["ID"]], "floating IP")
    if linked:
        require(linked["Floating Network"] == external, "Unexpected floating network.")
        return address(linked["Floating IP Address"])
    require(new, "Existing unmanaged server has no floating IP. Review it first.")
    spare = one(
        [r for r in rows if not r["Port"] and r["Description"] == tag and r["Floating Network"] == external],
        "reserved address",
    )
    ip = address(
        spare["Floating IP Address"]
        if spare
        else osc("floating", "ip", "create", "--description", tag, external)["floating_ip_address"]
    )
    run("openstack", "server", "add", "floating", "ip", sid, ip)
    return ip


def health(ip, port):
    try:
        body = run("curl", "--noproxy", "*", "-fs", "--max-time", "5", f"http://{ip}:{port}/health")
        item = json.loads(body)
        if isinstance(item, dict) and item.get("status") == "ok":
            return item.get("instance")
    except (subprocess.CalledProcessError, ValueError):
        pass
    return None


def await_health(ip, label, name):
    deadline = time.monotonic() + args.wait
    print(f"Waiting for {name} at {ip}:8001 (up to {args.wait}s).", flush=True)
    while True:
        result = health(ip, 8001)
        if result == label:
            print(f"OK {label} at {ip}", flush=True)
            return
        require(not result, f"Unexpected backend at {ip}. Expected {label}.")
        require(
            time.monotonic() < deadline, f"HTTP timeout. Inspect openstack console log show --lines 40 {name}"
        )
        time.sleep(8)


def check_memory(count, ram):
    if count:
        require(
            available() >= count * ram + 384,
            f"Only {available()} MiB available. Need {count * ram + 384} MiB including lab headroom. Try --count 1 or free RAM.",
        )


STATS = """
listen cloudpilot_metrics
    bind 127.0.0.1:9101
    mode http
    stats enable
    stats uri /stats
    stats scope cloudpilot_frontend
    stats scope cloudpilot_servers
"""


def enable_metrics():
    require(len(sys.argv)==2, "Use --metrics by itself.")
    original = read(cfg)
    require(original.startswith(marker+" ") and "cloudpilot_servers" in original and
            "Description=CloudPilot Load Balancer" in read(lb_unit),
            "Expected a managed CloudPilot HAProxy installation.")
    changed = STATS not in original
    if changed:
        require("cloudpilot_metrics" not in original and not run("ss","-H","-lnt","sport","=","9101"),
                "Port 9101 or metrics listener already in use.")
        with tempfile.NamedTemporaryFile("w") as tmp:
            tmp.write(original.rstrip()+"\n"+STATS)
            tmp.flush()
            run("/usr/sbin/haproxy","-c","-f",tmp.name)
        write_root(Path(str(cfg)+".before-metrics"),original)
    try:
        if changed:
            write_root(cfg,original.rstrip()+"\n"+STATS)
            run("sudo","systemctl","restart",lb_unit.name)
        data = run("curl","--noproxy","*","-fsS","--retry","4","--retry-connrefused",
                   "--max-time","4","http://127.0.0.1:9101/stats;csv")
        if "cloudpilot_frontend,FRONTEND," not in data or "cloudpilot_servers,BACKEND," not in data:
            raise ValueError("Missing proxy rows")
    except (OSError, ValueError, subprocess.CalledProcessError):
        if changed:
            write_root(cfg,original)
            run("sudo","systemctl","restart",lb_unit.name)
        raise
    print("Metrics ready on loopback. Forward these ports from your dashboard computer:")
    flags = ["-L 127.0.0.1:9101:127.0.0.1:9101"]
    for n, ip in re.findall(r"server web-0([12]) ([0-9.]+):8001 ",original):
        flags.append(f"-L 127.0.0.1:900{n}:{address(ip)}:8001")
    print("ssh -NT -o ExitOnForwardFailure=yes",*flags,"USER@LAB_HOST")


# Omar's measured profile, docs/openstack/failover-testing.md.
CHECKS = "inter 2s fall 2 rise 2"


RETRY_POLICY = """    retries 1
    option redispatch 1
    retry-on conn-failure empty-response response-timeout 502 503 504
    timeout connect 500ms
    http-request disable-l7-retry unless METH_GET or METH_HEAD
"""


def with_retries(config):
    header = "\nbackend cloudpilot_servers\n"
    require(config.count(header) == 1, "Expected one managed backend.")
    before, _, tail = config.partition(header)
    block = re.split(r"\n(?=\S)", tail, maxsplit=1)[0]
    # Accept the same policy entered by hand, including whitespace and comments.
    lines = [" ".join(line.split("#", 1)[0].split()) for line in block.splitlines()]
    directives = ("retries", "option redispatch", "no option redispatch",
                  "retry-on", "timeout connect", "http-request disable-l7-retry",
                  "http-request set-retries")
    existing = [line for line in lines if any(line == d or line.startswith(d + " ") for d in directives)]
    if existing:
        require(sorted(existing) == sorted(line.strip() for line in RETRY_POLICY.splitlines()),
                "Custom or incomplete retry policy. No changes made.")
        return config
    return before + header + RETRY_POLICY + tail


def verify_pool(bind, port, members):
    seen = set()
    for _ in range(15):
        result = health(bind, port)
        if result:
            seen.add(result)
        if seen == set(members):
            print(f"Verified {sorted(seen)} via http://{bind}:{port}/health")
            return
        time.sleep(1)
    raise SystemExit("HAProxy did not return all expected server names. Check journalctl -u cloudpilot-lb.")


def update_checks():
    # Strictly limit this command to the two-member layout emitted by setup_lb.
    option = "--restore-haproxy" if args.restore_haproxy else "--tune-haproxy"
    require(sorted(sys.argv[1:]) == sorted([option] + (["--check"] if args.check else [])),
            f"Use {option} alone or with --check.")
    original = read(cfg)
    require(original.startswith(marker + " ") and "Description=CloudPilot Load Balancer" in read(lb_unit),
            "Expected a managed CloudPilot load balancer.")
    listener = re.search(r"^frontend cloudpilot_frontend\n    bind ([0-9.]+):(\d+)\n    default_backend cloudpilot_servers$", original, re.M)
    require(listener, "Unexpected CloudPilot frontend. Review the configuration.")
    bind, port = address(listener[1]), int(listener[2])
    backend = original.partition("\nbackend cloudpilot_servers\n")[2]
    backend = re.split(r"\n(?=\S)", backend, maxsplit=1)[0]
    pattern = re.compile(r"^(    server (web-0[12]) ([0-9.]+):8001 check )(inter (?:[35]s fall 3|2s fall 2) rise 2)$", re.M)
    matches = list(pattern.finditer(backend))
    members = {m[2]: address(m[3]) for m in matches}
    require(len(matches) == 2 and set(members) == {"web-01", "web-02"}
            and len(set(members.values())) == 2 and len(re.findall(r"^\s*server\s", original, re.M)) == 2
            and "option httpchk GET /health" in backend and "http-check expect status 200" in backend,
            "Expected two managed HTTP servers. No changes made.")
    backup = Path(str(cfg) + ".before-tuning")
    if args.restore_haproxy:
        target = read(backup)
        previous = pattern.sub(lambda m: m[1] + CHECKS, target)
        # Backups from the previous release only changed check intervals.
        require(target and (previous == original or with_retries(previous) == original),
                "Backup missing or configuration changed since tuning. Refusing to overwrite.")
    else:
        target = with_retries(pattern.sub(lambda m: m[1] + CHECKS, original))
        print("HTTP retries: one retry, redispatch on first retry, connect timeout 500ms, L7 for GET/HEAD only.")
    planned = {m[2]: m[4] for m in pattern.finditer(target)}
    for m in matches:
        print(f"{m[2]} {m[3]}:8001 | {m[4]} -> {planned[m[2]]}")
    with tempfile.NamedTemporaryFile("w") as tmp:
        tmp.write(target)
        tmp.flush()
        run("/usr/sbin/haproxy", "-c", "-f", tmp.name)
    if not args.restore_haproxy:
        for name, ip in members.items():
            require(health(ip, 8001) == name, f"{name} is not ready. No changes made.")
        verify_pool(bind, port, members)
    if target == original:
        print("Already configured. No restart needed.")
        return
    if args.check:
        print("Preview only. No files changed or services restarted.")
        return
    require(read(cfg) == original, "Configuration changed during checks. Retry.")
    if not args.restore_haproxy:
        write_root(backup, original)
        require(read(backup) == original, "Could not verify backup. No changes applied.")
        print(f"Backup: {backup}")
    try:
        write_root(cfg, target)
        run("sudo", "systemctl", "restart", lb_unit.name)
        run("sudo", "systemctl", "is-active", lb_unit.name)
        verify_pool(bind, port, members)
    except (OSError, subprocess.CalledProcessError, SystemExit, KeyboardInterrupt):
        print("Health check or update failed. Restoring previous HAProxy configuration.")
        write_root(cfg, original)
        run("sudo", "systemctl", "restart", lb_unit.name)
        run("sudo", "systemctl", "is-active", lb_unit.name)
        raise


def setup_lb(bind, members, old):
    config = f"""{marker} {prefix}
global
    maxconn 256
defaults
    mode http
    timeout connect 5s
    timeout client 30s
    timeout server 30s
    timeout check 3s
frontend cloudpilot_frontend
    bind {bind}:{args.port}
    default_backend cloudpilot_servers
backend cloudpilot_servers
{RETRY_POLICY}    balance roundrobin
    option httpchk GET /health
    http-check expect status 200
"""
    for label, ip in members.items():
        config += f"    server {label} {ip}:8001 check {CHECKS}\n"
    config += STATS
    unit = f"""{marker}
[Unit]
Description=CloudPilot Load Balancer
Wants=network-online.target
After=network-online.target cloudpilot-network.service
[Service]
User=haproxy
Group=haproxy
ExecStartPre=/usr/sbin/haproxy -c -f /etc/haproxy/cloudpilot.cfg
ExecStart=/usr/sbin/haproxy -db -f /etc/haproxy/cloudpilot.cfg
Restart=on-failure
RestartSec=5
[Install]
WantedBy=multi-user.target
"""
    previous = read(lb_unit)
    if not Path("/usr/sbin/haproxy").exists():
        subprocess.run(["sudo", "apt-get", "update"], check=True)
        subprocess.run(["sudo", "apt-get", "install", "-y", "--no-install-recommends", "haproxy"], check=True)
    with tempfile.NamedTemporaryFile("w") as temp:
        temp.write(config)
        temp.flush()
        run("/usr/sbin/haproxy", "-c", "-f", temp.name)
    changed = old != config or previous != unit
    try:
        if changed:
            for path, content in ((cfg, old), (lb_unit, previous)):
                if content:
                    write_root(Path(str(path) + ".previous"), content)
            write_root(cfg, config)
            service(lb_unit, unit)
        else:
            run("sudo", "systemctl", "enable", "--now", lb_unit.name)
        verify_pool(bind, args.port, members)
    except (subprocess.CalledProcessError, SystemExit):
        if changed and old and previous:
            print("Restoring previous HAProxy configuration.")
            write_root(cfg, old)
            service(lb_unit, previous)
        raise


def main():
    require(os.geteuid() != 0, "Use the regular lab account with sudo access.")
    if args.tune_haproxy or args.restore_haproxy:
        return update_checks()
    if args.metrics:
        return enable_metrics()
    require(re.fullmatch(r"[a-z][a-z0-9-]{0,28}", prefix), "Invalid prefix.")
    require(1024 <= args.port <= 65535 and args.wait > 0, "Check port and timeout.")
    for prog in ["ip", "curl", "ssh-keygen", "openstack", "systemctl", "sudo", "sha256sum"]:
        require(shutil.which(prog), f"Missing {prog}. Check the Ubuntu host and OpenStack CLI environment.")
    host = args.bind or urlsplit(os.getenv("OS_AUTH_URL", "")).hostname
    require(host, "Source your project OpenRC first. For OS_CLOUD use --bind with a private local IP.")
    try:
        bind = address(host)
    except ValueError:
        raise SystemExit("Specify --bind with a private local IPv4 address.")
    local = {
        a["local"]: dev["ifname"]
        for dev in json.loads(run("ip", "-j", "-4", "addr"))
        for a in dev.get("addr_info", [])
    }
    require(
        bind in local and ipaddress.IPv4Address(bind).is_private,
        "Use --bind with a private IPv4 on this Ubuntu host.",
    )
    if os.getenv("OS_PROJECT_NAME") == "admin":
        sys.exit("Select the lab project first. For DevStack: source /opt/stack/devstack/openrc demo demo")
    project = run("openstack", "token", "issue", "-f", "value", "-c", "project_id")
    require(re.fullmatch(r"[a-fA-F0-9-]{32,36}", project), "A project-scoped OpenStack login is required.")
    private = osc("network", "show", args.private)["id"]
    public = osc("network", "show", args.public)
    require(
        public["router:external"] in (True, "External", "True"), "Choose an external network with --public."
    )
    subnets = [r for r in osc("subnet", "list", "--network", public["id"]) if ":" not in r["Subnet"]]
    require(len(subnets) == 1, "Expected one external IPv4 subnet.")
    subnet = osc("subnet", "show", subnets[0]["ID"])
    cidr = ipaddress.IPv4Network(subnet["cidr"])
    gateway = address(subnet["gateway_ip"])
    flavor = osc("flavor", "show", args.flavor)
    ram = int(flavor["ram"])
    require(ram >= 512 and int(flavor["disk"]) >= 5, "Choose a flavor with >=512 MiB RAM and >=5 GB disk.")
    image = named(osc("image", "list"), args.image)
    require(image or args.image == "cloudpilot-ubuntu-24.04", "Requested custom image was not found.")
    if image:
        require(image["Status"].lower() == "active", "Image is not active.")
    keys = named(osc("keypair", "list"), key.name)
    sg = named(osc("security", "group", "list", "--project", project), group)
    servers = osc("server", "list")
    existing = [named(servers, f"{group}-{i:02}") for i in (1, 2)]
    count = max(args.count, 2 if existing[1] else 1)
    todo = existing[:count].count(None)
    print(
        f"Project {project} | {group} | {count} requested, {todo} new | {available()} MiB available",
        flush=True,
    )
    for server in existing:
        if server:
            info = osc("server", "show", server["ID"])
            require(
                info["status"] == "ACTIVE"
                and info["key_name"] == key.name
                and info["project_id"] == project
                and keys
                and sg
                and any(r["name"] == group for r in info["security_groups"]),
                f"Review existing {server['Name']} state, key and security group. No automatic rebuild.",
            )
    if todo and image:
        meta = osc("image", "show", image["ID"])
        require(
            int(meta.get("min_ram") or 0) <= ram
            and int(meta.get("min_disk") or 0) <= int(flavor["disk"])
            and int(meta.get("virtual_size") or 0) <= int(flavor["disk"]) * 1024**3,
            "Image exceeds flavor limits.",
        )
    old = read(cfg)
    old_unit = read(lb_unit)
    require(bool(old) == bool(old_unit), "Incomplete local HAProxy setup. Review both files.")
    if old:
        legacy = (
            prefix == "cloudpilot"
            and "frontend cloudpilot_frontend" in old
            and "backend cloudpilot_servers" in old
            and "server web-01 172.24.4.127:8001 " in old
            and len(re.findall(r"^\s*server\s+", old, re.M)) == 1
            and bool(existing[0])
        )
        require(
            (old.startswith(marker + " " + prefix + "\n") or legacy)
            and "Description=CloudPilot Load Balancer" in old_unit
            and f"bind {bind}:{args.port}\n" in old
            and not ("server web-02 " in old and count == 1),
            "Existing HAProxy files differ. Review them before changing listener or prefix.",
        )
    elif run("ss", "-H", "-lnt", "sport", "=", str(args.port)):
        raise SystemExit("Port busy. Choose --port.")
    if args.lab_network:
        require(
            all(
                a["local"] == gateway
                for dev in json.loads(run("ip", "-j", "-4", "addr"))
                if dev["ifname"] == "br-ex"
                for a in dev.get("addr_info", [])
            ),
            "Unexpected IP on br-ex.",
        )
        require(local[bind] != "br-ex" and local.get(gateway, "br-ex") == "br-ex", "Check bridge addressing.")
        source = gateway
    else:
        route = json.loads(run("ip", "-j", "-4", "route", "get", gateway))[0]
        source = address(route["prefsrc"])
        require(route["dev"] != "lo" or gateway in local, "Unexpected gateway route.")
        if local.get(gateway) == "br-ex":
            source = gateway
        elif Path("/opt/stack/devstack/openrc").exists() and cidr == ipaddress.IPv4Network("172.24.4.0/24"):
            require(route["dev"] == "br-ex", "Check isolated DevStack networking and --lab-network.")
    scripts = {f"web-{n:02}": guest_script(f"web-{n:02}") for n in range(1, count + 1)}
    print(f"HAProxy {bind}:{args.port} | allowed source {source}/32 | SSH key {key}", flush=True)
    if existing[0] and not args.check and todo:
        print("Existing web-01 will be checked before provisioning web-02.", flush=True)
    check_memory(todo, ram)
    if keys:
        prepare_key(True)
    else:
        require(not key.exists() or Path(str(key) + ".pub").is_file(), "Missing local public key.")
    if args.check:
        print(
            "Read-only checks passed. Creation permissions, quota, routing and responses are tested during deployment."
        )
        return
    run("sudo", "-v")
    if args.lab_network:
        lab_network(cidr, gateway, public.get("provider:physical_network") or public["name"])
    if not keys:
        prepare_key(False)
    gid = prepare_group(sg, source)
    image_id = image["ID"] if image else (upload_image() if todo else None)
    members = {}
    for index, (label, script) in enumerate(scripts.items()):
        name = prefix + "-" + label
        row = existing[index]
        if not row:
            check_memory(1, ram)
            print("Creating " + name, flush=True)
            with tempfile.NamedTemporaryFile("w") as data:
                data.write(script)
                data.flush()
                sid = osc(
                    "server",
                    "create",
                    "--image",
                    image_id,
                    "--flavor",
                    flavor["id"],
                    "--network",
                    private,
                    "--security-group",
                    gid,
                    "--key-name",
                    key.name,
                    "--use-config-drive",
                    "--property",
                    "cloudpilot_setup=v1",
                    "--user-data",
                    data.name,
                    "--wait",
                    name,
                )["id"]
            managed = True
        else:
            sid = row["ID"]
            props = osc("server", "show", sid)["properties"]
            managed = isinstance(props, dict) and props.get("cloudpilot_setup") == "v1"
        ip = floating(sid, private, public["id"], project, managed)
        require(ipaddress.IPv4Address(ip) in cidr, "Address is outside the external IPv4 subnet.")
        await_health(ip, label, name)
        members[label] = ip
    setup_lb(bind, members, old)
    print(f"Demo: http://{bind}:{args.port}/ | Dashboard separately: bash setup.sh --dashboard")
    if count == 1:
        print("Single backend only. Failover needs a second healthy VM.")


if __name__ == "__main__":
    try:
        lock = open(home / ".cloudpilot-setup.lock", "a") if not args.check else None
        if lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        main()
    except BlockingIOError:
        sys.exit("Another installation is running.")
    except subprocess.CalledProcessError as error:
        sys.exit(
            f"Failed: {error.cmd[0]} (exit {error.returncode}). Inspect the error above and rerun. No VMs deleted."
        )
    except (ValueError, KeyError, OSError, StopIteration) as error:
        sys.exit(f"Check CLI output, addresses and local paths: {error}")
PY
