import asyncio
import json
import os
from collections import deque
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic

import httpx
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.nova import router as nova_router
from monitoring.probes import probe

targets = {
    "web-01": os.getenv("WEB_01_HEALTH_URL", "http://127.0.0.1:8001/health"),
    "web-02": os.getenv("WEB_02_HEALTH_URL", "http://127.0.0.1:8002/health"),
}


async def sample(client):
    members = await asyncio.gather(*(probe(client, name, url) for name, url in targets.items()))
    result = {"checked_at": datetime.now(timezone.utc).isoformat(), "members": members}
    # Only the public demo URL belongs in the browser, never internal probe URLs.
    if demo_url := os.getenv("DEMO_URL"):
        result["demo_url"] = demo_url
    return result


async def monitor(state):
    # One probe loop per API worker, independent of the number of browsers.
    async with httpx.AsyncClient(timeout=1.5, trust_env=False) as client:
        while True:
            start = monotonic()
            try:
                snapshot = await asyncio.wait_for(sample(client), timeout=3)
            except asyncio.TimeoutError:
                await asyncio.sleep(1)
                continue
            async with state.changed:
                state.history.append(snapshot)
                state.version += 1
                state.frame = "retry: 1500\ndata: " + json.dumps(list(state.history)) + "\n\n"
                state.changed.notify_all()
            await asyncio.sleep(max(0.1, 2 - (monotonic() - start)))


@asynccontextmanager
async def lifespan(app):
    state = app.state
    state.history = deque(maxlen=60)
    state.version = 0
    state.changed = asyncio.Condition()
    task = asyncio.create_task(monitor(state))
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="CloudPilot", lifespan=lifespan)
app.include_router(nova_router)


@app.get("/api/status")
async def status():
    async with httpx.AsyncClient(timeout=1.5, trust_env=False) as client:
        return await sample(client)


@app.get("/api/live", response_class=StreamingResponse)
async def live():
    async def frames():
        state = app.state
        seen = 0
        while True:
            async with state.changed:
                await state.changed.wait_for(lambda: state.version != seen)
                seen, frame = state.version, state.frame
            yield frame

    return StreamingResponse(frames(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})


app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[1] / "frontend", html=True))
