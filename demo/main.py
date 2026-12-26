import os
from html import escape
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles


BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(
    title="CloudPilot Demo",
    version="1.0.0"
)

name = os.getenv("INSTANCE_NAME", "web-01")


# Static files
app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static"
)


# Demo page
@app.get("/", include_in_schema=False)
def index():
    page = (BASE_DIR / "templates" / "index.html").read_text(encoding="utf-8")
    page = page.replace("{{DASHBOARD_URL}}", escape(os.getenv("DASHBOARD_URL", "")))
    return HTMLResponse(page, headers={"Cache-Control": "no-store", "X-CloudPilot-Instance": name})


# Health check
@app.get("/health")
def health():
    return {
        "status": "ok",
        "instance": name
    }
