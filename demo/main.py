import os

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

app = FastAPI(title="CloudPilot demo")
name = os.getenv("INSTANCE_NAME", "web-01")


@app.get("/health")
def health():
    return {"status": "ok", "instance": name}


@app.get("/", response_class=PlainTextResponse)
def index():
    return f"CloudPilot demo served by {name}"
