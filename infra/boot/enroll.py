"""Discover the existing VirtualBox lab. Never create or change Nova instances."""
import ipaddress
import json
from pathlib import Path
import re
import subprocess
import uuid


def command(*args):
    return subprocess.check_output(args, text=True, timeout=60).strip()


def discover(config):
    guests = []
    for label in ("web-01", "web-02"):
        ip = str(ipaddress.IPv4Address(re.search(r"server " + label + r" ([0-9.]+):8001 ", config)[1]))
        name = "cloudpilot-" + label
        vm = json.loads(command("openstack", "server", "show", name, "-f", "json"))
        if vm["name"] != name or not re.search(r"(?<![\d.])" + re.escape(ip) + r"(?![\d.])", str(vm["addresses"])):
            raise ValueError("Floating IP mismatch for " + name)
        guests.append(dict(id=str(uuid.UUID(vm["id"])), label=label, ip=ip))
    return guests


if __name__ == "__main__":
    print(json.dumps(discover(Path("/etc/haproxy/cloudpilot.cfg").read_text())))
