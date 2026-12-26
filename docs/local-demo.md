# OpenStack dashboard

The UI can run on Windows while the only inventory source is the OpenStack project
attached to the application credential. No sample servers start, including when
the cloud is offline. The old run_local.py command now launches the same dashboard.

## Windows PowerShell

From the project root, with Python 3.12 installed, stop the old launcher with q.
If the previous Compose services are still running, stop those project containers
before switching branches. Do not run the Python and Compose dashboards together.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m backend.run_nova
```

Use your Keystone v3 URL, application credential ID and secret for a project
reader. The default URL is for the isolated VirtualBox lab. Use HTTPS outside
that lab. The secret prompt hides input. Keep secrets out of Git and screenshots.

## Remember credentials locally

Copy `.env.example` to `.env` in the project root once, keeping any existing
file. Fill in the two empty values between the single quotes. Save as UTF-8
and restart the launcher. Nonempty shell variables take priority. The launcher
prompts for missing values only. Compose also reads the root `.env` file.
This file stores plaintext secrets. Keep it private and never force-add it to Git.

## Linux and Docker

In a Python virtual environment run `python -m pip install -r requirements.txt`
then `python -m backend.run_nova`. For Compose export OS_AUTH_URL,
OS_APPLICATION_CREDENTIAL_ID and OS_APPLICATION_CREDENTIAL_SECRET securely
in the shell, then run `docker compose up -d --build`. Only the dashboard starts.
To set a public Octavia link, export DEMO_URL and use
`docker compose -f compose.yaml -f compose.links.yaml up -d --build`.
Never include credentials in the public link. Keep the UI bound to loopback.

## Verify

Open http://127.0.0.1:8080 and compare the VM IDs, names and states in
/api/openstack/servers with openstack server list for the same project.
The dashboard and /api/status use one Nova inventory loop per worker, normally
every five seconds. /api/live streams the last 60 samples. Refresh retains this
window until the API restarts. The chart measures the inventory request including
authentication when needed. It does not measure HTTP latency of individual VMs.

A reachable empty project reports zero instances. SHUTOFF is a reported VM state.
Missing credentials, denied access or connection loss clear the current cards,
return 503 from /api/status and leave gaps in the history. A missing stream also
clears the cards after 16 seconds. The monitor retries on its own. Reconfigure
credentials and restart if access is denied. Existing history is never treated
as current data. Use a separate VIP test to measure application availability.

Run offline tests with `python -m unittest discover -s tests -v`.
