#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
lan_ip="${SANGER_LAN_IP:-10.10.20.11}"
lan_cidr="${SANGER_LAN_CIDR:-10.10.20.0/24}"
port="${SANGER_PORT:-8000}"
export SANGER_ALLOWED_CIDRS="127.0.0.0/8,::1/128,${lan_cidr}"

exec "${project_dir}/.venv/bin/python" -m uvicorn sanger_query.api:app --host "${lan_ip}" --port "${port}"
