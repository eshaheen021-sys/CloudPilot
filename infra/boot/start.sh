#!/usr/bin/env bash
# Run once per DevStack host boot. No polling after the boot sequence.
cd /opt/stack/devstack || exit 1
# shellcheck disable=SC1091
source ./openrc demo demo
[[ ${OS_PROJECT_NAME:-} == demo ]] || exit 1
exec /usr/bin/python3 /opt/cloudpilot-lab/start.py
