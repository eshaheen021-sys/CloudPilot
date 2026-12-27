"""Observe the private HAProxy CSV feed independently from Nova and user traffic."""

import asyncio
import csv
import io
import os
import re
import time
from collections import deque
from datetime import datetime, timezone

import httpx

INTERVAL = 2
GAP = 8
FEED = "http://127.0.0.1:9101/stats;csv"


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="milliseconds")


def responses(row):
    def count(field):
        value = int(row[field])
        if value < 0:
            raise ValueError(field)
        return value

    ok = count("hrsp_2xx") + count("hrsp_3xx")
    failed = count("hrsp_4xx") + count("hrsp_5xx")
    return {"ok": ok, "failed": failed, "total": ok + failed}


def parse(text):
    rows = csv.DictReader(io.StringIO(text.lstrip("# ")), strict=True)
    front = None
    states = {}
    for row in rows:
        proxy, name = row["pxname"], row["svname"]
        if proxy == "cloudpilot_frontend" and name == "FRONTEND":
            front = responses(row)
        if proxy != "cloudpilot_servers" or not re.fullmatch(r"BACKEND|web-\d{2}", name):
            continue
        status = row["status"].split()[0]
        states[name] = {
            "status": status if status in ("UP", "DOWN", "DRAIN") else "UNKNOWN",
            "scur": int(row.get("scur") or 0),
            "age": max(0, int(row["lastchg"])),
            "downs": int(row["chkdown"] or 0),
            **responses(row),
        }
    if not front or "BACKEND" not in states or len(states) < 2:
        raise ValueError("Incomplete HAProxy feed")
    return front, states


class Traffic:
    def __init__(self):
        self.enabled = os.getenv("CLOUDPILOT_LAB") == "1"
        self.start = iso(time.time())
        self.samples = deque(maxlen=150)
        self.incidents = deque(maxlen=100)
        self.active = {}
        self.previous = None
        self.updated = None
        self.current = None
        self.resets = 0

    def disconnect(self):
        # Do not measure an unobserved interval as downtime or a recovery.
        for event in self.active.values():
            event["state"] = "interrupted"
        self.active.clear()
        self.current = None
        self.previous = None

    def observe(self, text, now, tick):
        front, states = parse(text)
        if self.previous:
            old_front, old = self.previous
            reset = (
                old.keys() != states.keys()
                or any(front[k] < old_front[k] for k in ("ok", "failed"))
                or any(states[n][k] < old[n][k] for n in old for k in ("ok", "failed", "downs"))
            )
            if reset or tick - self.updated > GAP:
                self.disconnect()
                if reset:
                    self.samples.clear()
                    self.resets += 1
        delta = None
        if self.previous:
            old_front, old = self.previous
            delta = {n: states[n]["total"] - old[n]["total"] for n in states if n != "BACKEND"}
            delta.update({k: front[k] - old_front[k] for k in ("ok", "failed")})
        self.samples.append({"at": iso(now), "delta": delta})
        for name, row in states.items():
            status, age = row["status"], row["age"]
            event = self.active.get(name)
            if event and (status == "UNKNOWN" or row["downs"] != event["downs"]):
                event["state"] = "interrupted"
                self.active.pop(name)
                event = None
            if status == "DOWN" and not event:
                event = {
                    "name": name,
                    "start": iso(now - age),
                    "end": None,
                    "seconds": age,
                    "state": "down",
                    "downs": row["downs"],
                }
                self.active[name] = event
                self.incidents.appendleft(event)
            elif event:
                elapsed = now - datetime.fromisoformat(event["start"]).timestamp()
                if status == "UP":
                    event.update(
                        end=iso(now - min(age, max(0, elapsed))),
                        seconds=max(0, round(elapsed - age, 1)),
                        state="recovered",
                    )
                    self.active.pop(name)
                else:
                    event["seconds"] = age
        self.previous = front, states
        self.current = {
            "at": iso(now),
            "front": front,
            "pool": states["BACKEND"],
            "members": {name: value for name, value in states.items() if name != "BACKEND"},
        }
        self.updated = tick

    def report(self):
        fresh = self.current and time.monotonic() - self.updated <= GAP
        return {
            "state": "live" if fresh else ("offline" if self.enabled else "disabled"),
            "started": self.start,
            "current": self.current if fresh else None,
            "samples": list(self.samples),
            "incidents": list(self.incidents),
            "resets": self.resets,
            "site": os.getenv("DEMO_URL") or None,
            "links": {f"web-{i:02}": f"http://127.0.0.1:{9000 + i}/" for i in (1, 2)} if self.enabled else {},
        }

    async def poll(self):
        # Fixed loopback target. No browser-supplied URL, redirects or system proxy.
        async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
            while True:
                try:
                    async with asyncio.timeout(4):
                        response = await client.get(FEED)
                        response.raise_for_status()
                        self.observe(response.text, time.time(), time.monotonic())
                except (
                    httpx.HTTPError,
                    TimeoutError,
                    ValueError,
                    KeyError,
                    TypeError,
                    IndexError,
                    AttributeError,
                    csv.Error,
                ):
                    self.disconnect()
                await asyncio.sleep(INTERVAL)
