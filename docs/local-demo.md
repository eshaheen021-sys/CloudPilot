# Run CloudPilot with OpenStack

**Every teammate needs access to a running OpenStack project for live data.** You can run the UI locally. The only source of VM data is Nova. Neither the Python launcher nor Docker Compose installs OpenStack or creates VMs.

## 1. Choose your OpenStack project

| Setup | What to do | What you will see |
|---|---|---|
| Shared team lab | Connect to the approved network or VPN. Ask Omar for the project name and Keystone v3 URL. Use your own account in that project. | All teammates can compare the same instance IDs. |
| Personal lab | Start your OpenStack host, including the Ubuntu Server VM if you use DevStack in VirtualBox. Use your own project and endpoint. | Only the instances in your project. |
| No cloud access yet | Install dependencies and run the offline tests at the end of this guide. | Live inventory requires OpenStack access. |

The VirtualBox host-only example `192.168.56.10` works from the computer hosting that lab. Sharing Wi-Fi alone does not make it reachable by teammates. For a shared lab, the operator must make both Keystone and the Nova endpoint advertised in the service catalog reachable from each client. Use HTTPS outside the isolated lab. Keep DevStack private.

### Check access before installing CloudPilot

Open Horizon, select the correct project and look under **Project → Compute → Instances**. Record one VM name and ID for comparison. An empty project is valid. Ask the lab operator to create a test VM if you need to see a card.

From the computer that will run CloudPilot, test the Keystone URL. Replace the example with your actual URL.

```powershell
Invoke-RestMethod 'http://192.168.56.10/identity/v3' | Select-Object -ExpandProperty version
```

On Linux use `curl -fsS http://192.168.56.10/identity/v3`. A v3 response confirms access to Keystone. The VM list in step 5 checks authentication and Nova access.

### Create your personal application credential

1. Select the intended project in Horizon. Open **Identity → Application Credentials → Create Application Credential**.
2. Give it a unique name such as `cloudpilot-emad`. Select only the `reader` role and set an expiry that covers the demo. If the role is unavailable, ask the operator to grant you project reader access.
3. Save the **ID** and **Secret** privately when shown. Use the application credential ID, not your account password or project ID. If you lose the secret, create a replacement and revoke the old credential.

Alternatively, in a shell already authenticated to the correct OpenStack project with reader access, run `openstack application credential create --role reader cloudpilot-emad` with your own unique name. Its output contains the secret. Never paste it into a team chat, issue or screenshot.

## 2. Get the integrated dashboard

Use a separate folder for the dashboard if your existing checkout contains ongoing work. Run these commands from the parent folder in PowerShell or a Linux terminal.

```sh
git clone --branch develop https://github.com/mohamadsaid79/CloudPilot.git CloudPilot
cd CloudPilot
```

Already on the develop branch? In that folder, run `git status` and confirm the branch is `develop` and your work is saved. Then run `git pull --ff-only origin develop`. Keep your changes on your own [task branch](../CONTRIBUTING.md).

## 3. Save your settings once

Run commands from the folder containing `requirements.txt`. Each teammate creates a separate `.env` on their computer. Keep any existing file.

**Windows PowerShell**

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

**Linux**

```sh
test -f .env || cp .env.example .env
chmod 600 .env
nano .env
```

Replace the example URL and both placeholders. Save as UTF-8 with the exact filename `.env`.

```dotenv
OS_AUTH_URL=http://192.168.56.10/identity/v3
OS_APPLICATION_CREDENTIAL_ID='YOUR_APPLICATION_CREDENTIAL_ID'
OS_APPLICATION_CREDENTIAL_SECRET='YOUR_APPLICATION_CREDENTIAL_SECRET'
```

The file stores plaintext secrets. Keep it private. Run `git check-ignore .env` and expect `.env`. Never commit it or put real credentials in `.env.example`. Existing nonempty shell variables take priority. Restart the launcher after changing credentials.

## 4. Start one dashboard

Choose one method. Stop any older dashboard first. The dashboard uses port **8080**.

### Windows with Python 3.12

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m backend.run_nova
```

### Linux with Python 3.12 and venv

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m backend.run_nova
```

For subsequent starts, run just the last command. Repeat the install command after dependencies change. The launcher prompts only for missing settings. Press Ctrl+C to stop it. The legacy `run_local.py` starts this same OpenStack dashboard.

### Docker Compose on Windows or Linux

With Docker running and access to the lab from the container network, run `docker compose up -d --build`. Compose reads the root `.env`. View logs with `docker compose logs --tail 50 dashboard` and stop with `docker compose down`. Python on the host is optional for this method.

For the optional application link, set `DEMO_URL` to the reachable Octavia URL and run `docker compose -f compose.yaml -f compose.links.yaml up -d --build`. Keep credentials out of the URL.

## 5. Verify live data

1. Open [CloudPilot](http://127.0.0.1:8080) on your own computer. Keep the launcher running. The browser address points to your UI.
2. Open [Nova inventory](http://127.0.0.1:8080/api/openstack/servers) and compare the IDs and states with Horizon or `openstack server list` in the same project.
3. For a coordinated test, have the operator stop a designated test instance. After Nova reports `SHUTOFF`, verify that the card changes. Ask the operator to restart it and confirm `ACTIVE`. Reader credentials cannot stop VMs.
4. Check your [team assignment](../README.md#team-checklist). Use the [two-instance lab procedure](../infra/README.md) for HTTP failover and Telegram timing.

| Observation | Next check |
|---|---|
| Credentials missing or repeated prompts | Check the filename, all three settings, and whether you installed the current requirements. |
| Credentials rejected | Verify the ID and secret belong together, the credential is valid and the project permits listing servers. |
| OpenStack disconnected | Check the host, network, Keystone URL and Nova catalog endpoint. VM states are unknown. The dashboard retries automatically. |
| Connected with zero instances | Check the selected project in Horizon. A successful empty result is valid. |
| API works but UI stops updating | Check [status](http://127.0.0.1:8080/api/status) and the browser's connection to `/api/live`. |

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

## Local simulation

Run python simulation.py with the project dependencies installed.
Set CLOUDPILOT_SIM_ENV to a private dotenv file or use the project .env.
Set CLOUDPILOT_ADMIN_TOKEN to a random secret of at least 32 characters.
Never commit the file. Use 1 or 2 to toggle a server and q to quit.
This simulates failover locally without provisioning OpenStack.

## Offline tests

After installing Python dependencies, run `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` on Windows or `.venv/bin/python -m unittest discover -s tests -v` on Linux. These tests use isolated fixtures and cannot verify your actual cloud connection.
