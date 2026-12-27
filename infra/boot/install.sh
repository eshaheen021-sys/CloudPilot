#!/usr/bin/env bash
# Called from setup.sh on the existing two-server VirtualBox lab.
set -eo pipefail
[[ $(id -un) == stack ]] || { echo "Run as the DevStack stack user."; exit 1; }
cd "$(dirname "$0")/../.."
root=$PWD
app=/opt/cloudpilot-lab
cfg=/etc/cloudpilot-lab
sudo -v
if [[ ${1:-} == --disable-autostart ]]; then
    sudo systemctl disable --now cloudpilot-guests.service cloudpilot-dashboard.service cloudpilot-gateway.service
    echo "Autostart disabled. Nova instances and the original load balancer are unchanged."
    exit 0
fi
systemctl is-enabled --quiet cloudpilot-network.service
systemctl is-enabled --quiet cloudpilot-lb.service
curl --noproxy '*' -fsS --max-time 5 'http://127.0.0.1:9101/stats;csv' >/dev/null || {
    echo "Check cloudpilot-lb and run bash setup.sh --metrics before enabling autostart."
    exit 1
}
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
(
    cd /opt/stack/devstack
    set +e
    # shellcheck disable=SC1091
    source ./openrc demo demo
    set -e
    cd "$root"
    python3 infra/boot/enroll.py "$tmp" "${CLOUDPILOT_CLIENT_IP:-192.168.56.1}"
)
/usr/sbin/haproxy -c -f "$tmp/gateway.cfg"
for port in 18080 8080 9001 9002; do
    owner=cloudpilot-gateway
    if [[ $port == 18080 ]]; then owner=cloudpilot-dashboard; fi
    if ! systemctl is-active --quiet "$owner" && [[ -n $(ss -H -lnt sport = "$port") ]]; then
        echo "Port $port in use. Check the existing listener first."
        exit 1
    fi
done
sudo install -d -m 0755 "$cfg"
sudo install -d -m 0755 -o stack "$app"
umask 022
if [[ ! -x $app/venv/bin/python ]]; then
    python3 -m venv "$app/venv" || { echo "Install python3-venv and retry."; exit 1; }
fi
"$app/venv/bin/python" -m pip install -r requirements.txt
"$app/venv/bin/python" -c 'import openstack, uvicorn, httpx, fastapi'
if ! sudo test -s "$cfg/reader" || [[ ${CLOUDPILOT_REPLACE_READER:-0} == 1 ]]; then
    "$app/venv/bin/python" - "$tmp" <<'PY'
from getpass import getpass
import json
from pathlib import Path
import sys
from keystoneauth1 import session
from keystoneauth1.identity import v3

folder = Path(sys.argv[1])
url = (folder / "urls").read_text().splitlines()[0].split("=", 1)[1]
key = getpass("Reader application credential ID (hidden): ").strip()
secret = getpass("Reader application credential secret (hidden): ").strip()
try:
    auth = v3.ApplicationCredential(auth_url=url, application_credential_id=key, application_credential_secret=secret)
    info = auth.get_access(session.Session(auth=auth, timeout=10))
    if set(info.role_names) != {"reader"}:
        raise ValueError()
except Exception:
    raise SystemExit("Use a valid reader-only application credential from the lab.")
(folder / "reader").write_text(json.dumps(dict(id=key, secret=secret)))
PY
    sudo install -m 0600 "$tmp/reader" "$cfg/reader"
fi
install -d -m 0755 "$app"/{backend,frontend}
install -m 0644 backend/{nova,main,traffic}.py "$app/backend/"
install -m 0644 frontend/{index.html,status.js,traffic.js,style.css} "$app/frontend/"
install -m 0644 infra/boot/{start.sh,start.py,dashboard.py} "$app/"
sudo install -m 0644 "$tmp"/{gateway.cfg,guests.json,urls} "$cfg/"
sudo install -m 0644 infra/boot/cloudpilot-{dashboard,gateway,guests}.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable cloudpilot-guests cloudpilot-dashboard cloudpilot-gateway
sudo systemctl restart cloudpilot-dashboard cloudpilot-gateway
sudo systemctl start --no-block cloudpilot-guests
curl --noproxy '*' -fsS --retry 10 --retry-connrefused --max-time 5 http://127.0.0.1:18080/api/traffic >/dev/null
echo "Dashboard started. Follow guest startup with journalctl -fu cloudpilot-guests."
