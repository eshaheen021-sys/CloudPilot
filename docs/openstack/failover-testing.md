# HAProxy health-check tuning

The lab ran three trials per profile against the same two members. The [trial table](benchmarks/trials.csv) combines the original summary rows with a profile column.

| Metric | Baseline | Tuned | Change |
| --- | ---: | ---: | ---: |
| Check interval | 5 s | 2 s | 3 s shorter |
| Failures to mark DOWN | 3 | 2 | 1 fewer |
| Successes to mark UP | 2 | 2 | Unchanged |
| Mean detection | 13.51 s | 3.66 s | 72.9% shorter |
| Mean recovery | 9.99 s | 4.93 s | 50.7% shorter |
| Failed probes / total | 19/100 | 3/55 | |
| Successful probes | 81.00% | 94.55% | +13.55 percentage points |

## Measurement protocol

1. Verify that both members are UP and the shared endpoint returns both names. Start repeated GET requests to /health via the load balancer.
2. Arm a fallback restart on web-01. Request a stop of the cloudpilot-member container. Measure detection from the stop request to the first observed DOWN state.
3. Keep web-02 online. Record which member serves each probe until the restart request. All six trials recorded five successful solo web-02 probes each.
4. Request a start of the same container. Measure recovery from that request to the first observed UP state. Confirm that web-01 serves traffic again.
5. Verify both members are stable before the next trial. Stop testing if web-02 degrades.

Times include command and polling delays. Each mean uses three trials. Success rates pool requests within each profile because the observation windows varied. The shorter checks can increase probe frequency and sensitivity to brief failures. Six trials provide lab evidence only.

The [separate dashboard exercise](reports/live-test.md) measured time between DOWN and UP, including a deliberate pause. Keep that duration separate from restart-to-UP recovery.
