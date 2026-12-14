#!/usr/bin/env bash
# Install the generated Nginx gateway after the Sanger API moves to loopback.
set -Eeuo pipefail

repo_root="$(cd "$(dirname "$0")/../.." && pwd)"
config="$repo_root/configs/framework.yaml"
renderer="$repo_root/deploy/linux/configure.py"
target="/etc/nginx/conf.d/bmra-gateway.conf"

if [[ "${1:-}" == "--dry-run" && "$#" -eq 1 ]]; then
    python3 "$renderer" render-nginx --config "$config"
    exit 0
fi
[[ "$#" -eq 0 ]] || { printf 'Usage: sudo bash deploy/linux/install-gateway.sh [--dry-run]\n' >&2; exit 2; }
[[ "$EUID" -eq 0 ]] || { printf 'Run with sudo or as root\n' >&2; exit 1; }
command -v nginx >/dev/null || { printf 'Nginx is not installed\n' >&2; exit 1; }
command -v systemctl >/dev/null || { printf 'systemctl is required\n' >&2; exit 1; }
command -v curl >/dev/null || { printf 'curl is required\n' >&2; exit 1; }

python3 "$renderer" validate --config "$config" >/dev/null
frontend="$(python3 "$renderer" suite-field frontend_current --config "$config")"
tls_certificate="$(python3 "$renderer" suite-field gateway_tls_certificate --config "$config")"
tls_key="$(python3 "$renderer" suite-field gateway_tls_key --config "$config")"
password_file="$(python3 "$renderer" suite-field gateway_password_file --config "$config")"
if [[ -n "$tls_certificate" ]]; then
    [[ -r "$tls_certificate" && -r "$tls_key" ]] ||
        { printf 'Gateway TLS certificate or key is not readable\n' >&2; exit 1; }
fi
if [[ -n "$password_file" && ! -s "$password_file" ]]; then
    printf 'Gateway password file is missing or empty: %s\n' "$password_file" >&2
    exit 1
fi
[[ -f "$frontend/.complete" ]] || { printf 'Publish the Hub first: %s\n' "$frontend" >&2; exit 1; }
modules="$(python3 "$renderer" suite-field modules --config "$config")"
IFS=, read -ra app_ids <<< "$modules"
for app_id in "${app_ids[@]}"; do
    app_id="${app_id// /}"
    app_host="$(python3 "$renderer" field host --app "$app_id" --config "$config")"
    app_port="$(python3 "$renderer" field port --app "$app_id" --config "$config")"
    if ! curl --fail --silent --noproxy '*' --max-time 3 \
        "http://${app_host}:${app_port}/api/${app_id}/v1/health/ready" >/dev/null; then
        printf '%s API is not ready on its loopback listener\n' "$app_id" >&2
        exit 1
    fi
done
if [[ -L "$target" || ( -e "$target" && ! -f "$target" ) ]]; then
    printf 'Refusing non-file gateway config: %s\n' "$target" >&2
    exit 1
fi
if [[ -f "$target" ]] && ! grep -q '^# Generated from BMRA configs/framework.yaml$' "$target"; then
    printf 'Refusing to overwrite unmanaged gateway config: %s\n' "$target" >&2
    exit 1
fi

stage="$(mktemp /tmp/bmra-gateway.XXXXXXXX)"
backup="$(mktemp /tmp/bmra-gateway-backup.XXXXXXXX)"
had_previous=false
if [[ -f "$target" ]]; then cp "$target" "$backup"; had_previous=true; fi
cleanup() { rm -f -- "$stage" "$backup"; }
restore() {
    if [[ "$had_previous" == true ]]; then
        install -m 0644 "$backup" "$target"
    else
        rm -f -- "$target"
    fi
}
trap cleanup EXIT
printf '# Generated from BMRA configs/framework.yaml\n' > "$stage"
python3 "$renderer" render-nginx --config "$config" >> "$stage"
install -m 0644 "$stage" "$target"
if ! nginx -t; then
    restore
    printf 'Nginx config test failed; previous gateway restored\n' >&2
    exit 1
fi
if systemctl is-active --quiet nginx; then
    if ! systemctl reload nginx; then
        restore
        systemctl reload nginx || true
        printf 'Nginx reload failed; previous gateway restored\n' >&2
        exit 1
    fi
else
    if ! systemctl enable --now nginx; then
        restore
        systemctl restart nginx || true
        printf 'Nginx start failed; previous gateway restored\n' >&2
        exit 1
    fi
fi
printf 'Installed BMRA gateway at %s\n' "$target"
