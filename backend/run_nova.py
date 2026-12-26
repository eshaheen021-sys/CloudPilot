"""Interactive dashboard launcher for Nova and optional HAProxy telemetry."""

import os
import sys
from urllib.parse import urlsplit
from getpass import getpass
from pathlib import Path

import uvicorn
from dotenv import dotenv_values


ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def main():
    settings = dotenv_values(ENV_FILE, encoding="utf-8-sig", interpolate=False)
    for key in (
        "DEMO_URL",
        "CLOUDPILOT_LAB",
        "OS_AUTH_URL",
        "OS_APPLICATION_CREDENTIAL_ID",
        "OS_APPLICATION_CREDENTIAL_SECRET",
    ):
        if not os.getenv(key) and settings.get(key):
            os.environ[key] = settings[key]

    default = "http://192.168.56.10/identity/v3"
    if not os.getenv("OS_AUTH_URL"):
        os.environ["OS_AUTH_URL"] = input(f"Keystone URL [{default}]: ").strip() or default
    if not os.getenv("OS_APPLICATION_CREDENTIAL_ID"):
        os.environ["OS_APPLICATION_CREDENTIAL_ID"] = input("Credential ID: ").strip()
    if not os.getenv("OS_APPLICATION_CREDENTIAL_SECRET"):
        os.environ["OS_APPLICATION_CREDENTIAL_SECRET"] = getpass("Credential Secret: ").strip()
    if "--lab" in sys.argv[1:]:
        os.environ["CLOUDPILOT_LAB"] = "1"
    if os.getenv("CLOUDPILOT_LAB") == "1" and not os.getenv("DEMO_URL"):
        host = urlsplit(os.environ["OS_AUTH_URL"]).hostname
        if host:
            os.environ["DEMO_URL"] = f"http://{host}:9000/"
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8080)


if __name__ == "__main__":
    main()
