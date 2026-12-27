import secrets
from pathlib import Path

from dotenv import dotenv_values
from fastapi import Header, HTTPException, Request


ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def verify_admin(
    request: Request,
    x_admin_token: str | None = Header(default=None)
):
    settings = dotenv_values(
        ENV_FILE,
        encoding="utf-8-sig",
        interpolate=False
    )

    admin_token = settings.get("CLOUDPILOT_ADMIN_TOKEN")

    if not admin_token or len(admin_token) < 32:
        raise HTTPException(
            status_code=503,
            detail="Admin authentication is not configured"
        )

    if not x_admin_token:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )

    if not secrets.compare_digest(
        x_admin_token.encode(),
        admin_token.encode()
    ):
        raise HTTPException(
            status_code=403,
            detail="Access denied"
        )

    origin = request.headers.get("origin")

    if origin and origin != "http://127.0.0.1:8080":
        raise HTTPException(
            status_code=403,
            detail="Origin not allowed"
        )

    return True