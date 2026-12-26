from time import perf_counter

import httpx


async def probe(client, name, url):
    start = perf_counter()
    try:
        response = await client.get(url)
        data = response.json() if response.status_code == 200 else None
        ready = isinstance(data, dict) and data.get("status") == "ok" and data.get("instance") == name
    except (httpx.HTTPError, ValueError):
        ready = False
    return {"instance": name, "ready": ready, "latency_ms": round((perf_counter() - start) * 1000, 1)}
