# Local development

## Live dashboard

Open the dashboard once. The browser receives server-sent events from `/api/live`. Each API worker checks the two configured endpoints about every two seconds and keeps its last 60 samples in memory. The chart shows the last 15, 30 or 60 checks. Failed checks leave gaps. Recent events show transitions within the retained history. Reloading the page reconnects to the stream. Restarting the API clears its history.

Keep proxy buffering disabled for this route. If no data arrives for 7.5 seconds, the page marks current health as unknown. Direct checks alone do not prove failover through Octavia.

## Docker Compose

From the repository root with Docker running and Compose v2 installed, run:

```sh
docker compose up -d --build
docker compose ps
```

Open http://127.0.0.1:8000 and wait for both instances to report healthy. Run one command at a time and check the dashboard after each change.

```sh
docker compose stop web-01
docker compose start web-01
```

Use `docker compose logs dashboard` to inspect the API and `docker compose down` to end the demo. Stop Compose before running the Python launcher or the automated test because they use the same host ports.

## Python alternative

Use Python 3.12 and Git. Run the commands from the repository root. No cloud account, Docker, npm or Telegram credentials are needed for this local exercise.

## Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run_local.py
```

## Ubuntu

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run_local.py
```

## Try an outage

Open http://127.0.0.1:8000 or enter **b** in the terminal. The dashboard checks both instances while the page is open. Press Enter after each command.

1. Wait for two healthy instances.
2. Enter **1** to stop web-01. Wait for the dashboard to show one healthy instance.
3. Enter **1** again to restart web-01. Wait for both instances to recover.
4. Enter **2** to toggle web-02 or **q** to stop all processes.

| Address | Purpose |
|---|---|
| http://127.0.0.1:8000/docs | Interactive API documentation |
| http://127.0.0.1:8000/api/status | Latest direct checks with UTC timestamp and latency |
| http://127.0.0.1:8001/health | web-01 readiness |
| http://127.0.0.1:8002/health | web-02 readiness |

These are three local processes. The launcher does not provision VMs, balance traffic, send alerts or store history. See the [OpenStack lab notes](../infra/README.md) for the next stage.

## Automated smoke test

Stop the launcher first. With the virtual environment active, run `python -m unittest discover -s tests -v`. The test uses ports 8000 through 8002 and checks both failure and recovery.

## Demo and dashboard links

Open the dashboard on port 8000 or a demo on 8001 or 8002. The default links
reuse the browser's hostname. The dashboard selects the first healthy local
member. That shortcut only changes the link. It cannot balance traffic.

For a lab, set DEMO_URL on the dashboard to the public HTTP(S) URL of the
load balancer and DASHBOARD_URL on each web server to the dashboard's public
HTTP(S) URL. These values are visible to browsers. Never put credentials in
them. With a configured VIP the Demo link keeps using it even if probes fail.
The demo shows the instance that answered the latest /health request.
The X-CloudPilot-Instance response header identifies the server that served /.

For local Compose overrides, export both variables and run:

```sh
docker compose -f compose.yaml -f compose.links.yaml up -d --build
```

For the Nova lab, set DASHBOARD_URL before running infra/run-member.sh and
add -e DEMO_URL to the dashboard docker run command with DEMO_URL exported.
These navigation settings are independent of WEB_01_HEALTH_URL and
WEB_02_HEALTH_URL. They do not enable Octavia.

To verify the UI, stop web-01, stop web-02, then restart each in turn.
Wait for a new live frame between steps. Check Degraded, All checks failed,
Degraded and All healthy. Refresh within 60 samples and check that each
transition appears once. Interrupt the event stream and verify Status unknown
without a spurious server failure. Restore the stream and check Live returns.
