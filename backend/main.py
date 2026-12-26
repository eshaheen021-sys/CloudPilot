import asyncio
import os
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from monitoring.probes import probe

app = FastAPI(title="CloudPilot")
targets = {
    "web-01": os.getenv("WEB_01_HEALTH_URL", "http://127.0.0.1:8001/health"),
    "web-02": os.getenv("WEB_02_HEALTH_URL", "http://127.0.0.1:8002/health"),
}


@app.get("/api/status")
async def status():
    async with httpx.AsyncClient(timeout=1.5, trust_env=False) as client:
        members = await asyncio.gather(*(probe(client, name, url) for name, url in targets.items()))
    return {"checked_at": datetime.now(timezone.utc).isoformat(), "members": members}


app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[1] / "frontend", html=True))
