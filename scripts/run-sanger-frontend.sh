#!/usr/bin/env bash
set -euo pipefail
suite_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec "${suite_root}/.venv/bin/python" -m http.server "${SANGER_FRONTEND_PORT:-8108}" --bind 127.0.0.1 --directory "${suite_root}/apps/sanger/frontend"
