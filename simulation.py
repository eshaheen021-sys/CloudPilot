import os
import sys
import time
import socket
import subprocess
import threading

from pathlib import Path

import httpx
import uvicorn
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent

from fastapi import FastAPI, Response


# ============================
# Configuration
# ============================

host = "127.0.0.1"
base = "http://" + host + ":"

ports = [9001, 9002]

names = [
    "web-01",
    "web-02",
    "BACKEND",
    "FRONTEND"
]

jobs = {}

up = [False] * 4
since = [time.monotonic()] * 4
downs = [0] * 4

ok = [0] * 4
bad = [0] * 4

turn = 0

lock = threading.Lock()

client = httpx.Client(
    timeout=2,
    trust_env=False
)

proxy = FastAPI(
    docs_url=None,
    redoc_url=None,
    openapi_url=None
)

stats = FastAPI(
    docs_url=None,
    redoc_url=None,
    openapi_url=None
)


# ============================
# Start Server
# ============================

def start(port, module, **extra):

    env = dict(os.environ, **extra)

    # Keep simulation separate from OpenStack
    for key in list(env):
        if key.startswith("OS_"):
            del env[key]

    jobs[port] = subprocess.Popen(

        [
            sys.executable,
            "-m",
            "uvicorn",
            module + ":app",
            "--host",
            host,
            "--port",
            str(port),
            "--log-level",
            "warning"
        ],

        env=env, cwd=ROOT,

        stdin=subprocess.DEVNULL
    )


# ============================
# Stop Server
# ============================

def stop(port):

    process = jobs.pop(port, None)

    if process and process.poll() is None:

        process.terminate()

        process.wait(timeout=6)


# ============================
# Toggle Server
# ============================

def toggle(i):

    port = ports[i]

    if port in jobs and jobs[port].poll() is None:

        stop(port)

        print(names[i], "stopped")

    else:

        start(
            port,
            "demo.main",
            INSTANCE_NAME=names[i],
            DASHBOARD_URL=base + "8080"
        )

        print(names[i], "starting")


# ============================
# Health Checks
# ============================

def check():

    states = []

    for i, port in enumerate(ports):

        try:

            response = client.get(
                base + str(port) + "/health"
            )

            states.append(

                response.status_code == 200

                and response.json() == {

                    "status": "ok",

                    "instance": names[i]

                }

            )

        except (httpx.HTTPError, ValueError):

            states.append(False)

    with lock:

        for i, value in enumerate(
            states + [any(states), True]
        ):

            if up[i] != value:

                up[i] = value

                since[i] = time.monotonic()

                downs[i] += int(not value)


# ============================
# Local Load Balancer
# ============================

@proxy.get("/{path:path}")
def route(path: str):

    global turn

    allowed = (

        "",

        "health",

        "static/css/style.css",

        "static/js/app.js",

        "static/images/logo.svg"

    )

    if path not in allowed:

        return Response(status_code=404)

    with lock:

        order = [

            i for i in (turn, 1 - turn)

            if up[i]

        ]

        turn = 1 - turn

    for i in order:

        try:

            response = client.get(

                base + str(ports[i]) + "/" + path

            )

        except httpx.HTTPError:

            continue

        with lock:

            for k in (i, 2, 3):

                if response.status_code < 400:

                    ok[k] += 1

                else:

                    bad[k] += 1

        return Response(

            response.content,

            response.status_code,

            headers={

                "content-type":
                    response.headers.get(
                        "content-type",
                        "text/plain"
                    ),

                "cache-control": "no-store",

                "X-CloudPilot-Instance": names[i]

            }

        )

    with lock:

        bad[3] += 1

    return Response(

        "Local lab: no healthy server",

        status_code=503

    )


# ============================
# Local Metrics
# ============================

@stats.get("/stats;csv")
def feed():

    rows = [

        "# pxname,svname,status,lastchg,"
        "chkdown,hrsp_2xx,hrsp_3xx,"
        "hrsp_4xx,hrsp_5xx"

    ]

    with lock:

        for i, name in enumerate(names):

            group = (

                "cloudpilot_frontend"

                if i == 3

                else "cloudpilot_servers"

            )

            state = "UP" if up[i] else "DOWN"

            age = int(

                time.monotonic() - since[i]

            )

            rows.append(

                f"{group},{name},{state},"
                f"{age},{downs[i]},"
                f"{ok[i]},0,0,{bad[i]}"

            )

    return Response(

        "\n".join(rows),

        media_type="text/plain"

    )


# ============================
# Automatic Traffic
# ============================

def traffic():

    while True:

        check()

        try:

            client.get(

                base + "9000/health"

            )

        except httpx.HTTPError:

            pass

        time.sleep(1)


# ============================
# Validate Project
# ============================

if not (ROOT / "demo/main.py").is_file():

    sys.exit("CloudPilot demo not found")

env_file = ROOT / Path(os.getenv("CLOUDPILOT_SIM_ENV") or ".env").expanduser()
if not env_file.is_file():
    sys.exit("Check CLOUDPILOT_SIM_ENV or project .env")
values = dotenv_values(env_file, encoding="utf-8-sig", interpolate=False)
if len(values.get("CLOUDPILOT_ADMIN_TOKEN") or "") < 32:
    sys.exit("Admin token must be at least 32 characters")


# Check available ports

for port in ports + [8080, 9000, 9101]:

    with socket.socket() as s:

        if os.name == "posix":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, port))


# ============================
# Start Simulation
# ============================

try:

    print("=" * 48)
    print("       CLOUDPILOT LOCAL SIMULATION")
    print("=" * 48)

    toggle(0)

    toggle(1)

    print("Waiting for servers...")

    for _ in range(80):

        check()

        if all(up):

            break

        time.sleep(0.25)

    else:

        sys.exit("Demo servers did not become ready")


    # Start proxy and metrics

    for app, port in [

        (proxy, 9000),

        (stats, 9101)

    ]:

        threading.Thread(

            target=uvicorn.run,

            args=(app,),

            kwargs={

                "host": host,

                "port": port,

                "log_level": "warning"

            },

            daemon=True

        ).start()


    # Start dashboard

    start(

        8080,

        "backend.main",

        CLOUDPILOT_LAB="1",
        CLOUDPILOT_SIMULATION="1",
        CLOUDPILOT_SIM_ENV=str(env_file),

        DEMO_URL=base + "9000/"

    )


    # Start automatic requests

    threading.Thread(

        target=traffic,

        daemon=True

    ).start()


    print()
    print("Dashboard : http://127.0.0.1:8080/api/dashboard?local=1#overview")
    print("Demo      : http://127.0.0.1:9000")
    print("Web-01    : http://127.0.0.1:9001")
    print("Web-02    : http://127.0.0.1:9002")
    print()

    print("1 - Toggle Web-01")
    print("2 - Toggle Web-02")
    print("q - Stop simulation")

    print("=" * 48)


    while True:

        key = input(

            "Enter command > "

        ).strip().lower()

        if key == "q":

            break

        if key in ("1", "2"):

            toggle(int(key) - 1)


finally:

    print("Stopping simulation...")

    for port in list(jobs):

        stop(port)

    print("Simulation stopped.")