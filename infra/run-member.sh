#!/bin/sh
# Run on an Ubuntu Nova instance with Docker installed.
set -eu
case "${1:-}" in
    web-01|web-02) ;;
    *) echo "Usage: $0 web-01|web-02 PRIVATE_IPV4" >&2; exit 2 ;;
esac
ip=${2:?Pass the VM private IPv4 address as the second argument}
case "$ip" in
    0.0.0.0|*[!0-9.]*) echo "Use a specific local IPv4 address" >&2; exit 2 ;;
esac
cd "$(dirname "$0")/.."
docker build -t cloudpilot:lab .
docker run -d --name cloudpilot-member --restart unless-stopped \
    --read-only --cap-drop ALL --security-opt no-new-privileges:true \
    -e "DASHBOARD_URL=${DASHBOARD_URL:-}" -e "INSTANCE_NAME=$1" -p "$ip:8001:8001" cloudpilot:lab
curl --noproxy '*' --retry 10 --retry-connrefused --retry-delay 1 -fsS "http://$ip:8001/health"
