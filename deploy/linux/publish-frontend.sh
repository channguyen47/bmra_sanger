#!/usr/bin/env bash
# Publish Hub and enabled app frontend files without restarting API services.
set -Eeuo pipefail
repo_root="$(cd "$(dirname "$0")/../.." && pwd)"
python_bin="${BMRA_PYTHON:-python3}"
frontend_root="$("$python_bin" "$repo_root/deploy/linux/configure.py" suite-field frontend_release_root)"
frontend_current="$("$python_bin" "$repo_root/deploy/linux/configure.py" suite-field frontend_current)"
frontend_id="$("$python_bin" "$repo_root/deploy/linux/configure.py" frontend-id)"
frontend_release="$frontend_root/$frontend_id"
if [[ "${1:-}" == "--dry-run" ]]; then
    printf 'Frontend release: %s\nCurrent link: %s\n' "$frontend_release" "$frontend_current"
    exit 0
fi
[[ "$#" -eq 0 ]] || { printf 'Usage: sudo bash deploy/linux/publish-frontend.sh [--dry-run]\n' >&2; exit 2; }
[[ "$EUID" -eq 0 ]] || { printf 'Run as root or with sudo\n' >&2; exit 1; }
modules="$("$python_bin" "$repo_root/deploy/linux/configure.py" suite-field modules)"
IFS=, read -ra app_ids <<< "$modules"
for app_id in "${app_ids[@]}"; do
    app_id="${app_id// /}"
    app_host="$("$python_bin" "$repo_root/deploy/linux/configure.py" field host --app "$app_id")"
    app_port="$("$python_bin" "$repo_root/deploy/linux/configure.py" field port --app "$app_id")"
    if ! curl --fail --silent --noproxy '*' --max-time 3 \
        "http://${app_host}:${app_port}/api/${app_id}/v1/health/ready" >/dev/null; then
        printf '%s API is not ready; publish its service before the Hub.\n' "$app_id" >&2
        exit 1
    fi
done
if [[ -e "$frontend_current" && ! -L "$frontend_current" ]]; then
    printf 'Refusing non-symlink current frontend: %s\n' "$frontend_current" >&2
    exit 1
fi
install -d -m 0755 "$frontend_root"
if [[ -d "$frontend_release" && ! -f "$frontend_release/.complete" ]]; then
    printf 'Incomplete frontend release: %s\n' "$frontend_release" >&2
    exit 1
fi
if [[ ! -d "$frontend_release" ]]; then
    stage="$(mktemp -d "$frontend_root/.pending.XXXXXXXX")"
    trap 'rm -rf -- "$stage"' EXIT
    rmdir "$stage"
    "$python_bin" "$repo_root/deploy/linux/configure.py" build-frontend "$stage"
    chown -R root:root "$stage"
    chmod -R go-w "$stage"
    mv "$stage" "$frontend_release"
fi
pending="$frontend_current.pending.$$"
trap 'rm -f -- "$pending"' EXIT
ln -s "$frontend_release" "$pending"
mv -Tf "$pending" "$frontend_current"
printf 'Published frontend %s\n' "$frontend_id"
