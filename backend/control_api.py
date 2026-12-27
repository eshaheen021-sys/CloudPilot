from uuid import UUID
from typing import Literal

from fastapi import APIRouter, HTTPException, Depends
from backend.security import verify_admin

from backend.controls import (
    get_controller,
    start_server,
    stop_server,
    reboot_server,
)

router = APIRouter(
    prefix="/api/openstack/servers",
    tags=["VM Management"],
    dependencies=[Depends(verify_admin)]
)


@router.post("/{server_id}/{action}", status_code=202)
def control_server(
    server_id: UUID,
    action: Literal["start", "stop", "reboot"]
):
    conn = None

    try:
        conn = get_controller()

        operations = {
            "start": start_server,
            "stop": stop_server,
            "reboot": reboot_server,
        }

        operations[action](conn, str(server_id))

        return {
            "success": True,
            "server_id": str(server_id),
            "action": action,
            "message": f"{action} request accepted"
        }

    except ValueError:
        raise HTTPException(
            status_code=409,
            detail="Invalid server state"
        ) from None

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="OpenStack operation failed"
        ) from None

    finally:
        if conn is not None:
            conn.close()