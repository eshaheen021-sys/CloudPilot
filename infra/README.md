# Docker and Octavia deployment

For the lightweight Ubuntu + HAProxy path, use the [team setup guide](../SETUP-AR.md). Do not run both HTTP services on port 8001 on the same VM.

Omar owns Nova, Neutron and Octavia. Record available capacity, provider, host placement and sanitized test results. Keep cloud credentials off the demo VMs and out of Git.

## Two Nova instances

Use two Ubuntu VMs with Docker Engine, curl and Git. Check out the same reviewed commit on both. The examples assume private IP addresses 10.0.0.11 and 10.0.0.12. Replace each with the actual fixed IPv4 address on that VM. Restrict inbound TCP 8001 in the lab security group to the load balancer, health monitor and authorized monitoring host.

Run on the first VM from the repository root.

```sh
sh infra/run-member.sh web-01 10.0.0.11
```

Run on the second VM.

```sh
sh infra/run-member.sh web-02 10.0.0.12
```

The script builds the same Dockerfile, starts one unprivileged application container and checks its health. It leaves any existing container intact if the name is occupied. For identical image artifacts, build once and transfer the image with docker save/load, then run the script's docker run command with the correct instance name and address on each VM.

## Octavia configuration

| Resource | Lab configuration |
|---|---|
| VIP | A subnet reachable by the test client |
| Listener | HTTP on port 80 |
| Pool | HTTP, ROUND_ROBIN |
| Members | Each VM's fixed IP on port 8001 |
| Monitor | HTTP GET /health, expected 200, delay 5s, timeout 3s, retries 3 |

Check that both members are online. Request the VIP repeatedly and record the instance names. Stop one test container with `docker stop cloudpilot-member`, keep probing the VIP and record any failures. Restart with `docker start cloudpilot-member` and verify that traffic returns. Repeat with a VM outage for CP-14.

## Dashboard host

Run the [Nova dashboard](../docs/local-demo.md) on a machine that can reach Keystone
and the Nova endpoint in its service catalog. Keep the dashboard running independently
of the OpenStack host so it can report an outage. Set DEMO_URL to the reachable
Octavia VIP if available. Set DASHBOARD_URL on each demo VM to the browser-facing
dashboard URL. Check HTTP availability through the VIP separately. A single physical
compute host remains a shared failure point.
