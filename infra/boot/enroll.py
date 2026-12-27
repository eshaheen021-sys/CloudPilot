"""Discover the existing VirtualBox lab. Never create or change Nova instances."""
import ipaddress
import json
from pathlib import Path
import re
import subprocess
import sys
import uuid


def command(*args):
    return subprocess.check_output(args, text=True, timeout=60).strip()


def discover(config, client):
    client = str(ipaddress.IPv4Address(client))
    host = str(ipaddress.IPv4Address(re.search(r"(?m)^\s*bind ([0-9.]+):9000\s*$", config)[1]))
    if not ipaddress.ip_address(host).is_private or host == client:
        raise ValueError("Expected a private VirtualBox host-only IP and a separate client")
    guests = []
    for label in ("web-01", "web-02"):
        ip = str(ipaddress.IPv4Address(re.search(r"server " + label + r" ([0-9.]+):8001 ", config)[1]))
        name = "cloudpilot-" + label
        vm = json.loads(command("openstack", "server", "show", name, "-f", "json"))
        if vm["name"] != name or not re.search(r"(?<![\d.])" + re.escape(ip) + r"(?![\d.])", str(vm["addresses"])):
            raise ValueError("Floating IP mismatch for " + name)
        guests.append(dict(id=str(uuid.UUID(vm["id"])), label=label, ip=ip))
    gateway = """global
    maxconn 80
defaults
    mode tcp
    timeout connect 5s
    timeout client 90s
    timeout server 90s
"""
    for port, dest in [(8080, "127.0.0.1:18080"), (9001, guests[0]["ip"]+":8001"), (9002, guests[1]["ip"]+":8001")]:
        gateway += f"""
listen lab_{port}
    bind {host}:{port}
    tcp-request connection reject unless {{ src {client}/32 {host}/32 }}
    server target {dest}
"""
    return host, guests, gateway


def main():
    out = Path(sys.argv[1])
    host, guests, gateway = discover(Path("/etc/haproxy/cloudpilot.cfg").read_text(), sys.argv[2])
    if not re.search(r"\b" + re.escape(host) + "/", command("ip", "-4", "-br", "address")):
        raise SystemExit("Lab address unavailable")
    (out / "guests.json").write_text(json.dumps(guests))
    (out / "gateway.cfg").write_text(gateway)
    (out / "urls").write_text(f"OS_AUTH_URL=http://{host}/identity/v3\nDEMO_URL=http://{host}:9000/\n")
    print(f"Dashboard: http://{host}:8080/")


if __name__ == "__main__":
    main()
