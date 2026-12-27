# Request and monitoring paths

```mermaid
flowchart TD
  C["Fedora test client"] -->|"HTTP 8080"| L["HAProxy on DevStack"]
  L -->|"Floating IP A, TCP 8001"| A["web-01 · FastAPI container"]
  L -->|"Floating IP B, TCP 8001"| B["web-02 · FastAPI container"]
  D["Fedora dashboard"] -->|"SSH tunnel to loopback 9101"| L
  D -->|"Project authentication"| K["Keystone"]
  D -->|"Instance inventory"| N["Nova"]
```

Fedora hosts the DevStack VM through KVM. OpenStack runs the two Ubuntu instances inside that VM. Each instance has one Neutron port on cloudpilot-private. The router maps a floating IP to each fixed address.

| Member | Fixed IP | Lab floating IP | Flavor |
| --- | --- | --- | --- |
| web-01 | 10.77.10.11 | 172.24.4.72 | cloudpilot.small |
| web-02 | 10.77.10.12 | 172.24.4.189 | cloudpilot.small |

The subnet is 10.77.10.0/24 with gateway 10.77.10.1. Both fixed addresses sit outside the automatic allocation range of .50 through .200. The external network uses 172.24.4.0/24 in this lab.

Nova reports VM power state. HAProxy checks HTTP readiness. A container can stop serving while its VM remains ACTIVE. The test script restarts the container and HAProxy readmits it after successful checks.
