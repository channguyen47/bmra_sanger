#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
bind_host="$("${project_dir}/.venv/bin/python" -m sanger_query.config host)"
port="$("${project_dir}/.venv/bin/python" -m sanger_query.config port)"
if [[ -n "${SANGER_LAN_CIDR:-}" && -z "${SANGER_ALLOWED_CIDRS:-}" ]]; then
  export SANGER_ALLOWED_CIDRS="127.0.0.0/8,::1/128,${SANGER_LAN_CIDR}"
fi

exec "${project_dir}/.venv/bin/python" -m uvicorn sanger_query.api:app --host "${bind_host}" --port "${port}"
