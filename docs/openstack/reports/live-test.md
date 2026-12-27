# Live incident record · 27 December 2026

The operator stopped the application on web-01 for 30 seconds. HAProxy continued routing to web-02 and returned web-01 to service after its checks passed. The dashboard recorded no full pool outage.

| Dashboard event | Local time |
| --- | --- |
| Traffic snapshot | 17:56:27 |
| web-01 marked DOWN | 17:58:14 |
| web-01 marked UP | 17:58:46 |
| Report snapshot | 17:59:43 |

The observed DOWN interval lasted **32 seconds**. This interval includes the planned pause. It does not isolate failure detection or restart latency.

| HTTP responses | Earlier capture | Report | Difference |
| --- | ---: | ---: | ---: |
| Total | 272 | 647 | 375 |
| Successful | 269 | 643 | 374 |
| Failed | 3 | 4 | 1 |
| Attributed to web-01 | 117 | 272 | 155 |
| Attributed to web-02 | 152 | 371 | 219 |

**374/375 = 99.73%** of recorded responses succeeded between captures. The report shows **643/647 = 99.4%** over the full counter history. These windows include time outside the incident. The counters alone cannot place the extra error at a precise instant or measure requests that received no HTTP response.

## Dashboard evidence

[Traffic before the incident](../screenshots/traffic.webp) · [Overview after recovery](../screenshots/overview.webp) · [Service report](../screenshots/report.webp)

![Recovery log for web-01 showing a single 32-second incident](../screenshots/incident.webp)
