# OpenStack lab

Omar owns the Nova, Neutron and Octavia setup. Record the provider, available capacity, host placement and sanitized test results here. Keep credentials and cloud configuration outside Git.

Deploy the same demo package on both test VMs. Set INSTANCE_NAME to web-01 or web-02. From the project root, run the demo with the virtual environment's Python interpreter on the VM's private network address.

```bash
INSTANCE_NAME=web-01 python -m uvicorn demo.main:app --host <private-ip> --port 8001
```

Replace the address placeholder before running. Allow checks only from the monitor and load balancer on the lab network. Configure the Octavia HTTP health monitor to check /health for HTTP 200.

Set WEB_01_HEALTH_URL and WEB_02_HEALTH_URL to the respective full health URLs in the monitoring environment. Run `python -m uvicorn backend.main:app` on the monitoring machine. The local launcher always overrides these variables to keep experiments on loopback.

Measure the Octavia endpoint separately. Direct member probes cannot establish client-facing availability or control plane redundancy.
