# Application failover with HAProxy retries

**27 December 2026 · DevStack · Two Ubuntu web instances · HAProxy 3.2**

The client recorded **100 HTTP 200 responses in 100 attempts** during the retry trial. The dashboard showed web-02 DOWN while web-01 served requests. Both members later appeared UP. The test covered the application process on one VM, with a single proxy and compute host.

| Client observation | Before retries | With retries |
| --- | ---: | ---: |
| GET /health attempts | 36 | 100 |
| Successful responses observed | 35 | 100 |
| Client timeouts observed | 1 | 0 |
| Observed success | 97.22% | 100% |
| Sleep between requests | 1 s | 0.5 s |

Both loops used a three-second curl deadline. The baseline counted healthy JSON responses and one timeout. The retry loop counted HTTP status 200 and discarded response bodies. The runs differed in length and pacing. No retry counter delta was captured, so the number of requests saved by redispatch is unknown. These results describe two runs and do not guarantee uninterrupted service.

## Before retries

At 16:26:14 UTC, systemd recorded SIGKILL for the web-02 application. It scheduled a restart at 16:26:19 and started the service at 16:26:20. The client timed out on the request begun at 16:26:16. Seven consecutive responses came from web-01 before the first observed response from web-02 at 16:26:28. The six seconds to process restart and fourteen seconds to the first observed response measure different events.

Dashboard times are UTC+3. Counters in the captures are cumulative within each HAProxy process and may include earlier traffic.

![19:26:19, web-02 down and web-01 still serving](../screenshots/baseline-down.webp)

![19:26:31, both members back up before the retry change](../screenshots/baseline-up.webp)

## With retries

At 19:31:47 the dashboard showed **80 successful responses**, split 46 and 34, with web-02 DOWN. At 19:31:57 it showed **94 successful responses**, split 54 and 40, with both UP. The two snapshots do not establish an exact outage duration.

![80 successful responses while web-02 is down](../screenshots/retry-down.webp)

![94 successful responses after web-02 rejoined](../screenshots/retry-up.webp)

The client continued past the second screenshot. Its final terminal summary was

```text
Total      : 100
Successful : 100
Failed     : 0
Success    : 100%
```

## Repeat in an isolated lab

1. Follow the [managed HAProxy upgrade](../../../SETUP-AR.md). Check that both backends are UP. Keep the dashboard visible and export any previous report before restarting the proxy.
2. Run this Bash loop on the DevStack host using your HAProxy address. This repeat procedure also checks curl's exit status to catch incomplete transfers.

```bash
url=http://192.168.56.10:9000/health
success=0
for i in {1..100}; do
    if code=$(curl -sS --max-time 3 -o /dev/null -w '%{http_code}' "$url") && [[ $code == 200 ]]; then
        success=$((success + 1))
    else
        printf 'Attempt %s failed (HTTP %s)\n' "$i" "$code"
    fi
    sleep 0.5
done
printf 'Successful %s/100, failed %s\n' "$success" "$((100 - success))"
```

3. During the loop, simulate a crash **only on the disposable web-02 guest** with `sudo systemctl kill --kill-whom=main --signal=SIGKILL cloudpilot-web`. Keep web-01 running. Confirm the restart with `systemctl show cloudpilot-web -p ActiveState -p NRestarts` and the service journal. If necessary, restore service with `sudo systemctl start cloudpilot-web`.
4. Confirm both members return to UP. Record client failures separately from dashboard HTTP errors. Compare HAProxy stats counters `wretr` and `wredis` before and after the run to measure retry activity.

The backend allows one retry with redispatch on the first retry. Layer 7 retries apply to GET and HEAD only. The 500 ms connection timeout applies to this lab backend. A slow response can still exceed the client deadline before the proxy's 30 s server timeout.
