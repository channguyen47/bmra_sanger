#!/usr/bin/env bash
# Local backend test runner. The installed host service uses systemd.
set -euo pipefail

suite_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Local hosting reads the central framework config and serves only the API.
export BMRA_FRAMEWORK_CONFIG="${suite_root}/configs/framework.yaml"
unset BMRA_SANGER_CONFIG SANGER_CONFIG SANGER_PROJECTS_DIR SANGER_BIND_HOST SANGER_PORT SANGER_ALLOWED_CIDRS SANGER_CORS_ORIGINS SANGER_SERVE_FRONTEND SANGER_FRONTEND_DIR
export PYTHONPATH="${suite_root}/packages/bmra_bio/src:${suite_root}/packages/bmra_core/src:${suite_root}/packages/bmra_contracts/src:${suite_root}/apps/sanger/backend/src${PYTHONPATH:+:${PYTHONPATH}}"
bind_host="$("${suite_root}/.venv/bin/python" -m bmra_sanger.config host)"
port="$("${suite_root}/.venv/bin/python" -m bmra_sanger.config port)"
exec "${suite_root}/.venv/bin/python" -m uvicorn bmra_sanger.main:app --host "${bind_host}" --port "${port}"
