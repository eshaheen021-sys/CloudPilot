#!/usr/bin/env bash
# Ubuntu manages the lab infrastructure only. The dashboard stays on Windows.
set -eo pipefail
[[ $(id -un) == stack ]] || { echo "Run as the DevStack stack user."; exit 1; }
cd "$(dirname "$0")/../.."
root=$PWD
app=/opt/cloudpilot-lab
cfg=/etc/cloudpilot-lab
sudo -v

# Retire only the services created by the earlier CloudPilot boot installer.
for unit in cloudpilot-gateway cloudpilot-dashboard; do
    file="/etc/systemd/system/$unit.service"
    [[ -f "$file" ]] || continue
    if [[ "$unit" == cloudpilot-dashboard ]]; then
        grep -Fxq 'ExecStart=/opt/cloudpilot-lab/venv/bin/python -B dashboard.py' "$file" || exit 1
    else
        grep -Fxq 'ExecStart=/usr/sbin/haproxy -db -f /etc/cloudpilot-lab/gateway.cfg' "$file" || exit 1
    fi
    sudo systemctl disable --now "$unit.service"
    sudo rm -f -- "$file"
done
# The old installer stored a dedicated reader copy here, separate from Windows .env.
if [[ -f "$cfg/reader" && -f "$app/dashboard.py" ]] &&
    grep -Fq 'CREDENTIALS_DIRECTORY' "$app/dashboard.py"; then
    sudo rm -f -- "$cfg/reader" "$cfg/gateway.cfg" "$cfg/urls" "$app/dashboard.py"
fi
sudo systemctl daemon-reload
if [[ ${1:-} == --disable-autostart ]]; then
    if [[ -f /etc/systemd/system/cloudpilot-guests.service ]]; then
        sudo systemctl disable --now cloudpilot-guests.service
    fi
    echo "Guest autostart disabled. Running Nova instances and load balancer unchanged."
    exit 0
fi
systemctl is-enabled --quiet cloudpilot-network.service
systemctl is-enabled --quiet cloudpilot-lb.service
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
(
    cd /opt/stack/devstack
    set +e
    # shellcheck disable=SC1091
    source ./openrc demo demo
    set -e
    [[ ${OS_PROJECT_NAME:-} == demo ]] || { echo "Expected the demo project."; exit 1; }
    cd "$root"
    /usr/bin/python3 infra/boot/enroll.py > "$tmp/guests.json"
)
sudo install -d -m 0755 "$cfg" "$app"
sudo install -m 0644 "$tmp/guests.json" "$cfg/guests.json"
sudo install -m 0644 infra/boot/start.sh infra/boot/start.py "$app/"
sudo install -m 0644 infra/boot/cloudpilot-guests.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable cloudpilot-guests
sudo systemctl restart --no-block cloudpilot-guests
echo "Guest startup requested. Follow with sudo journalctl -fu cloudpilot-guests."
