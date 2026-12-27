# Reproducing the Fedora lab

Start with the [team setup guide](../../SETUP-AR.md). These notes describe the existing lab and its local addresses. Replace them with your allocations before running checks.

1. Use Ubuntu Server 24.04 on KVM with nested virtualization, 8 vCPUs, 8 GiB RAM and an 80 GiB disk. Confirm that the DevStack host can reach the package repositories.
2. Select CloudPilot in Horizon. Connect cloudpilot-subnet to cloudpilot-router and set its external gateway to public. Confirm the floating IP network is reachable from the DevStack host.
3. Create one fixed port per [member](architecture/README.md). In Launch Instance select the existing port only. Adding the network separately created a second interface in the first test and caused intermittent asymmetric replies.
4. Use ubuntu-24.04-cloud and cloudpilot.small (1 vCPU, 1 GiB RAM, 10 GiB disk). Associate each floating IP with its corresponding port. Check management and web security groups on each port. The lab allowed TCP 8001 from the proxy source 172.24.4.1/32.
5. Run the demo service on each guest using the team instructions. Verify that each /health response identifies its own instance.

## DevStack host checks

```bash
for ip in 172.24.4.72 172.24.4.189; do
  curl -fsS --max-time 5 "http://$ip:8001/health"
  echo
done
sudo systemctl is-active cloudpilot-lb
curl -fsS 'http://127.0.0.1:9101/stats;csv' | grep '^cloudpilot_servers,web-' | cut -d, -f2,18
```

Expect two distinct healthy members and both rows UP. The lab used HAProxy 2.8 with round-robin scheduling on TCP 8080, backend cloudpilot_servers and HTTP checks on /health. The tuned default-server parameters were inter 2s fall 2 rise 2.

## Fedora dashboard

Keep one SSH tunnel running. Reuse an existing tunnel if the same ports are already occupied.

```bash
ssh -NT -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 \
  -L 127.0.0.1:9101:127.0.0.1:9101 \
  -L 127.0.0.1:9001:172.24.4.72:8001 \
  -L 127.0.0.1:9002:172.24.4.189:8001 \
  YOUR_USER@192.168.122.33
```

From the repository root, use a clean shell and a personal CloudPilot reader credential. Keep the secret outside Git. The launcher prompts for missing values. These HTTP endpoints are for the isolated lab.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
OS_AUTH_URL=http://192.168.122.33/identity/v3 \
DEMO_URL=http://192.168.122.33:8080 \
.venv/bin/python -m backend.run_nova --lab
```

The repository launcher uses Fedora loopback port 8080. The screenshots used a custom local launcher on 8085. The shared application uses port 8080 on the DevStack host. In another terminal check the local port in use.

```bash
DASH=http://127.0.0.1:8080
curl -sS "$DASH/api/status" | python3 -m json.tool
curl -sS "$DASH/api/traffic" | python3 -c 'import sys,json; print(json.load(sys.stdin)["state"])'
```

Expect connected, both instances ACTIVE and traffic live. If only traffic fails, check the tunnel. If only inventory fails, check the project, credential and Keystone URL. Export session evidence before restarting the dashboard.
