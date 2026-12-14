#!/usr/bin/env bash
# Local Inventory API runner using central listener and PostgreSQL settings.
set -euo pipefail
suite_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export BMRA_FRAMEWORK_CONFIG="$suite_root/configs/framework.yaml"
export PYTHONPATH="$suite_root/packages/bmra_core/src:$suite_root/apps/inventory/backend/src${PYTHONPATH:+:$PYTHONPATH}"
bind_host="$(python3 "$suite_root/deploy/linux/configure.py" field host --app inventory)"
port="$(python3 "$suite_root/deploy/linux/configure.py" field port --app inventory)"
exec python3 -m uvicorn bmra_inventory.main:app --host "$bind_host" --port "$port"
