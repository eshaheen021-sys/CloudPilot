"""Project-scoped control with optional extra checks for the HAProxy pair."""
import threading
from typing import Literal
from time import monotonic
from uuid import UUID

import httpx
from dotenv import dotenv_values
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from backend import controls, traffic
from backend.dashboard_session import verify_admin

router = APIRouter(prefix="/api/openstack/servers", tags=["VM Management"])
LOCAL = "127.0.0.1:8080"
_lock = threading.Lock()
# Reserve the affected member until Nova or HAProxy confirms a transition.
_pending = None
_deleting = {}


def mark_deleting(key):
    _deleting[key] = monotonic() + 30


def settings():
    env = dotenv_values(controls.ENV_FILE, encoding="utf-8-sig", interpolate=False)
    # Optional mapping for HA checks and direct links, never an access list.
    values = [env.get("CLOUDPILOT_WEB_" + n) for n in ("01", "02")]
    if not any(values):
        return {}, env.get("CLOUDPILOT_CONTROL_MODE") == "live"
    try:
        ids = {str(UUID(value or "")): f"web-{i:02}" for i, value in enumerate(values, 1)}
        if len(ids) != 2:
            raise ValueError
    except ValueError:
        raise HTTPException(503, "Configure two distinct VM IDs") from None
    return ids, env.get("CLOUDPILOT_CONTROL_MODE") == "live"


def health():
    try:
        result = httpx.get(traffic.FEED, timeout=2, trust_env=False, follow_redirects=False)
        result.raise_for_status()
        return traffic.parse(result.text)[1]
    except Exception:
        raise HTTPException(503, "Cannot verify HAProxy. Check the SSH tunnel.") from None


def project_id(conn):
    project = conn.session.get_project_id()
    if not project:
        raise HTTPException(403, "A project-scoped controller is required.")
    return project


def server(conn, key):
    """Resolve one UUID against Nova on every mutation, including preview."""
    project = project_id(conn)
    vm = conn.compute.get_server(key)
    if vm.id != key or getattr(vm, "project_id", None) != project:
        raise HTTPException(403, "Server outside the controller project.")
    if _deleting.get(key, 0) > monotonic():
        raise HTTPException(409, "Deletion already requested.")
    _deleting.pop(key, None)
    if getattr(vm, "task_state", None) or getattr(vm, "locked", False) or getattr(vm, "is_locked", False):
        raise HTTPException(409, "Server locked or Nova operation in progress.")
    return vm


def validate(conn, ids, key, action):
    global _pending
    vm = server(conn, key)
    if action == "start":
        if vm.status != "SHUTOFF":
            raise HTTPException(409, "Start requires SHUTOFF")
        return None
    if vm.status != "ACTIVE":
        raise HTTPException(409, "Stop and reboot require ACTIVE")
    from backend import pools
    if pools.KEY.is_file():
        base = pools.remote({"op":"read"})["original"]
        matched = next((m for m in base["members"] if m.get("uuid")==key or m["ip"] in pools.floating(vm)), None)
        if not matched:
            return None
        rows = health()
        if not any(m["id"]!=matched["id"] and not m["drain"] and
                   rows.get(m["id"],{}).get("status")=="UP" for m in base["members"]):
            raise HTTPException(409, "Keep another healthy member on port 9000.")
        if _pending:
            name, downs = _pending
            if name in rows and rows[name]["downs"]<=downs and rows[name]["status"]=="UP":
                raise HTTPException(409, "Previous power action not yet observed.")
            _pending = None
        name = matched["id"]
        if rows.get(name,{}).get("status")=="UP" and not matched["drain"]:
            return (name, rows[name]["downs"])
        return None
    if key not in ids:
        return None
    peer = next(k for k in ids if k != key)
    if server(conn, peer).status != "ACTIVE":
        raise HTTPException(409, "The other VM is not ACTIVE")
    rows = health()
    if not all(n in rows for n in ids.values()):
        raise HTTPException(503, "Incomplete HAProxy membership")
    if rows[ids[peer]]["status"] != "UP":
        raise HTTPException(409, "The other web service is not UP")
    if _pending:
        name, downs = _pending
        previous = rows.get(name)
        if not previous or previous["downs"] <= downs or previous["status"] != "UP":
            raise HTTPException(409, "Previous operation not confirmed. Verify both VMs and HAProxy.")
        _pending = None
    if rows[ids[key]]["status"] != "UP":
        raise HTTPException(409, "Wait for both services to be UP")
    return (ids[key], rows[ids[key]]["downs"])


@router.post("/{server_id}/{action}", dependencies=[Depends(verify_admin)])
def manage(request: Request, server_id: UUID, action: Literal["start", "stop", "reboot"]):
    global _pending
    if (request.headers.get("host") != LOCAL or request.headers.get("origin") != "http://" + LOCAL
            or not request.client or request.client.host != "127.0.0.1"):
        raise HTTPException(403, "Use the local dashboard")
    ids, live = settings()
    key = str(server_id)
    if not _lock.acquire(blocking=False):
        raise HTTPException(409, "Another action is being checked")
    try:
        conn = controls.get_controller()
        try:
            reservation = validate(conn, ids, key, action)
            if not live or request.headers.get("x-control-mode") != "live":
                return {"mode": "preview", "message": "Checks passed. No command sent."}
            if reservation:
                _pending = reservation
            operations = {"start": controls.start_server, "stop": controls.stop_server,
                          "reboot": controls.reboot_server}
            operations[action](conn, key)
            return JSONResponse({"mode": "live", "message": "Accepted. Monitor Nova and HAProxy."},
                                status_code=202)
        finally:
            conn.close()
    except HTTPException:
        raise
    except ValueError:
        raise HTTPException(409, "Check VM state and configuration") from None
    except Exception as exc:
        code = getattr(exc, "http_status", None) or getattr(exc, "status_code", None)
        errors = {403: "Action denied by Nova policy.", 404: "Server no longer available.",
                  409: "Nova operation in progress."}
        if code in errors:
            raise HTTPException(code, errors[code]) from None
        raise HTTPException(502, "Check Nova before retrying. Outcome unknown.") from None
    finally:
        _lock.release()
