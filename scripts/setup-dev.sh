#!/usr/bin/env bash
# Local development and test environment only. Host installation uses apps/sanger/deploy/linux/setup.sh and deploy/linux/publish-frontend.sh.
set -euo pipefail
suite_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python3 -m venv "${suite_root}/.venv"
"${suite_root}/.venv/bin/python" -m pip install -e "${suite_root}/packages/bmra_core" -e "${suite_root}/packages/bmra_bio" -e "${suite_root}/packages/bmra_contracts" -e "${suite_root}/apps/sanger/backend" -e "${suite_root}/apps/inventory/backend" -e "${suite_root}/apps/student_portal/backend" -e "${suite_root}/apps/primer_design"
