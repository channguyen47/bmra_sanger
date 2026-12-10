#!/usr/bin/env bash
# Local backend test runner. The installed host service uses systemd.
set -euo pipefail

suite_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PYTHONPATH="${suite_root}/packages/bmra_bio/src:${suite_root}/packages/bmra_core/src:${suite_root}/packages/bmra_contracts/src:${suite_root}/apps/sanger/backend/src${PYTHONPATH:+:${PYTHONPATH}}"
bind_host="$("${suite_root}/.venv/bin/python" -m bmra_sanger.config host)"
port="$("${suite_root}/.venv/bin/python" -m bmra_sanger.config port)"
exec "${suite_root}/.venv/bin/python" -m uvicorn bmra_sanger.main:app --host "${bind_host}" --port "${port}"
