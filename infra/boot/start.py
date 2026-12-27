"""Restore only the two enrolled demo instances. No provisioning or host mutations."""
import json
from pathlib import Path
import subprocess
import time
import urllib.request

http = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def nova(*args):
    return subprocess.run(
        ["openstack", "server", *args], check=True, capture_output=True,
        timeout=45, text=True
    ).stdout.strip()


def status(guest):
    row = json.loads(nova("show", guest["id"], "-f", "json", "-c", "name", "-c", "status"))
    if row["name"] != "cloudpilot-" + guest["label"]:
        raise RuntimeError("Instance name changed. Check enrollment.")
    return row["status"]


def ready(guest):
    with http.open("http://" + guest["ip"] + ":8001/health", timeout=5) as response:
        body = json.loads(response.read(4096))
        return response.status == 200 and body.get("instance") == guest["label"] and body.get("status") == "ok"


def memory():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    return 0


def attempt(guest, started):
    state = status(guest)
    if state == "SHUTOFF" and guest["id"] not in started:
        free = memory()
        if free < 640:
            return f"waiting for memory ({free} MiB available)"
        nova("start", guest["id"])
        started.add(guest["id"])
        return "start requested"
    if state == "ACTIVE":
        return "healthy" if ready(guest) else "waiting for HTTP"
    return state


def restore(guests):
    started = set()
    failed = []
    for guest in guests:
        deadline = time.monotonic() + 1200
        last = None
        while time.monotonic() < deadline:
            try:
                result = attempt(guest, started)
            except (subprocess.SubprocessError, OSError, ValueError, AttributeError, KeyError) as exc:
                result = "waiting for Nova or HTTP: " + type(exc).__name__
            if result != last:
                print(guest["label"], result, flush=True)
                last = result
            if result in ("healthy", "ERROR"):
                break
            time.sleep(12)
        if last != "healthy":
            failed.append(guest["label"])
    if failed:
        raise SystemExit("Not ready: " + ", ".join(failed))


if __name__ == "__main__":
    restore(json.loads(Path("/etc/cloudpilot-lab/guests.json").read_text()))
