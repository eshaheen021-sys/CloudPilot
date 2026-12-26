# CloudPilot

CloudPilot tests how a web application running on two OpenStack instances responds to failure. The team monitors one endpoint while stopping and restarting an instance, records failed requests and measures how quickly Telegram alerts arrive.

[CP-01](https://github.com/mohamadsaid79/CloudPilot/issues/1) tracks whether the project also requires a redundant OpenStack control plane.

[All tasks](https://github.com/mohamadsaid79/CloudPilot/issues?q=is%3Aissue+sort%3Acreated-asc) · [Contribution guide](CONTRIBUTING.md) · [Pull requests](https://github.com/mohamadsaid79/CloudPilot/pulls)

## Run the local demo

Run `docker compose up -d --build` from this directory, then open http://127.0.0.1:8000. Stop the stack with `docker compose down`.

[Setup and controls for Windows and Ubuntu](docs/local-demo.md) · [OpenStack lab notes](infra/README.md)

The starter uses FastAPI, HTTPX and a plain HTML/CSS/JavaScript dashboard. Alternatively, run `run_local.py` after installing the dependencies. Enter `1` in the terminal to stop or restart web-01. This checks monitoring only. Octavia, OpenStack provisioning and Telegram alerts are upcoming tasks.

## Start here

| Owner | First task | Starting branch | Suggested directory |
|---|---|---|---|
| Mohamad | [Confirm and document the HA scope](https://github.com/mohamadsaid79/CloudPilot/issues/1) | [`docs/cp-01-ha-scope`](https://github.com/mohamadsaid79/CloudPilot/tree/docs/cp-01-ha-scope) | `docs/` |
| Emad | [Build the demo page and health endpoint](https://github.com/mohamadsaid79/CloudPilot/issues/2) | [`feat/cp-02-demo-health`](https://github.com/mohamadsaid79/CloudPilot/tree/feat/cp-02-demo-health) | `demo/` |
| Omar | [Check OpenStack and boot a VM](https://github.com/mohamadsaid79/CloudPilot/issues/3) | [`infra/cp-03-openstack`](https://github.com/mohamadsaid79/CloudPilot/tree/infra/cp-03-openstack) | `infra/` |
| Waleed | [Test Telegram alerts](https://github.com/mohamadsaid79/CloudPilot/issues/4) | [`feat/cp-04-telegram`](https://github.com/mohamadsaid79/CloudPilot/tree/feat/cp-04-telegram) | `monitoring/` |

For each subsequent task, create a new branch from the latest `develop`. You can delete task branches after merging them. Mohamad handles API integration in `backend/` and Emad builds the dashboard in `frontend/`.

## Schedule

| Target dates | Goal | Tasks |
|---|---|---|
| Dec 26–28, 2026 | Run two instances and prepare monitoring | CP-01–08 |
| Dec 29, 2026 – Jan 3, 2027 | Integrate load balancing and alerts, then test failover | CP-09–14 |
| Jan 4–9, 2027 | Analyze results, prepare the report and presentation, and submit | CP-15–20 |

If two instances or Octavia are unavailable, report the blocker in [CP-03](https://github.com/mohamadsaid79/CloudPilot/issues/3) by December 28. Confirm the submission deadline with the professor before relying on the January schedule.
