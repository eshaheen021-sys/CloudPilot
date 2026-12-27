# CP-03 · OpenStack failover lab

**Omar Sherif · 27 December 2026 · CloudPilot**

During a controlled stop of the application on web-01, web-02 served traffic on its own. HAProxy recorded one recovered member incident and no full pool outage. One additional HTTP error appeared between the traffic and report captures.

| Question | Evidence |
| --- | --- |
| How did requests reach the two instances? | [Architecture](architecture/README.md) |
| How can a teammate repeat the lab? | [Deployment and checks](deployment-guide.md) |
| What changed after tuning? | [Six trials and methodology](failover-testing.md) · [CSV](benchmarks/trials.csv) |
| What did the live dashboard record? | [Incident report and screenshots](reports/live-test.md) |

## Additional DevStack experiment

[Retry and redispatch trial with four screenshots](reports/retry-failover.md) covers a separate web-02 process failure. The client recorded 100 HTTP 200 responses in 100 attempts.

## Scope

This single-host lab tests application failover. Both instances share a compute host and a single HAProxy process serves the site. A host or load balancer failure could interrupt both paths. The observed HTTP success rate describes a test window and cannot establish long-term availability.

The screenshots capture a point in time. For live monitoring, run the dashboard with a personal project reader credential and a local SSH tunnel.
