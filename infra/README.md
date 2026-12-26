# OpenStack deployment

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

## Separate monitoring host

On a machine with private network access to both members, build the image from the same checkout. Replace the private addresses below.

```sh
docker build -t cloudpilot:lab .
docker run -d --name cloudpilot-dashboard --restart unless-stopped \
  --health-cmd="python -c 'from urllib.request import urlopen; urlopen(\"http://127.0.0.1:8000/openapi.json\", timeout=2)'" \
  -p 127.0.0.1:8000:8000 \
  -e WEB_01_HEALTH_URL=http://10.0.0.11:8001/health \
  -e WEB_02_HEALTH_URL=http://10.0.0.12:8001/health \
  cloudpilot:lab backend.main:app --host 0.0.0.0 --port 8000
```

Access the dashboard locally or via an SSH tunnel. The dashboard checks individual members. Test client-visible availability through the VIP separately. A single physical compute host remains a shared point of failure. Octavia redundancy depends on the provider and topology selected for CP-13.

The [local Compose setup](../docs/local-demo.md) runs all three containers on one machine and does not create OpenStack resources.
