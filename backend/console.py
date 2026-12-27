"""Authenticated, project-scoped Nova console requests. Never persist console URLs."""
from urllib.parse import urlsplit
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from backend import dashboard_session as auth, guarded_controls as guard, instances

router = APIRouter(prefix='/api/openstack/servers', dependencies=[Depends(auth.verify_admin)])


def target(conn, server_id):
    project = guard.project_id(conn)
    vm = conn.compute.get_server(str(server_id))
    if vm.id != str(server_id) or getattr(vm,'project_id',None) != project:
        raise HTTPException(403, 'Server outside the controller project.')
    return vm


@router.post('/{server_id}/console')
def console(server_id: UUID):
    with instances.controller() as conn:
        vm = target(conn,server_id)
        if vm.status not in ('ACTIVE','REBOOT','HARD_REBOOT'):
            raise HTTPException(409,'Start the VM first, or view the boot log.')
        if auth.config().get('CLOUDPILOT_CONTROL_MODE') != 'live':
            raise HTTPException(403,'Console access requires live mode.')
        try:
            data = conn.compute.create_console(vm.id, 'novnc', 'vnc')
            url = data.get('url') or data.get('remote_console',{}).get('url')
            origin = auth.config().get('CLOUDPILOT_NOVNC_ORIGIN') or 'http://192.168.56.10:6080'
            parsed = urlsplit(url)
            if (not isinstance(url,str) or parsed.scheme not in ('http','https') or
                parsed.username is not None or '\\' in url or any(ord(c)<33 for c in url)
                or parsed.scheme+'://'+parsed.netloc != origin.rstrip('/')):
                raise HTTPException(409,'Check CLOUDPILOT_NOVNC_ORIGIN against the trusted Nova proxy.')
            return {'url':url}
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(502,'noVNC unavailable. Check Nova proxy and console permission.') from None


@router.get('/{server_id}/console-log')
def log(server_id: UUID):
    with instances.controller() as conn:
        vm = target(conn,server_id)
        data = conn.compute.get_server_console_output(vm.id,length=100)
        return {'output':str(data.get('output') or '')[-48000:]}
