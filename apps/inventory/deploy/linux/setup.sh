#!/usr/bin/env bash
# Install the Inventory API after its PostgreSQL schema and credentials exist.
set -Eeuo pipefail
# The release is root-owned but must be traversable by the service account.
# The PostgreSQL password file is separately locked down to 0600 below.
umask 022

repo_root="$(cd "$(dirname "$0")/../../../.." && pwd)"
framework="$repo_root/configs/framework.yaml"
app_config="$repo_root/configs/apps/inventory.yaml"
renderer="$repo_root/deploy/linux/configure.py"
python_bin="${BMRA_PYTHON:-$repo_root/.venv/bin/python3}"
service="bmra-inventory.service"
service_user="bmra-inventory"
unit="/etc/systemd/system/$service"
passfile="/etc/bmra/inventory/pgpass"

[[ -x "$python_bin" ]] || { printf 'Python not found: %s\n' "$python_bin" >&2; exit 1; }
"$python_bin" "$renderer" validate --config "$framework" >/dev/null
release_root="$("$python_bin" "$renderer" field release_root --app inventory)"
current="${release_root%/releases}/current"
host="$("$python_bin" "$renderer" field host --app inventory)"
port="$("$python_bin" "$renderer" field port --app inventory)"
[[ "$("$python_bin" "$renderer" field service_name --app inventory)" == "bmra-inventory" ]] || { printf 'Unexpected service name\n' >&2; exit 1; }

release_id="$("$python_bin" - "$repo_root" <<'PY'
import hashlib, sys, tomllib
from pathlib import Path
root = Path(sys.argv[1])
version = tomllib.loads((root / 'apps/inventory/backend/pyproject.toml').read_text())['project']['version']
digest = hashlib.sha256()
for part in ('apps/inventory/backend', 'packages/bmra_core'):
    for path in sorted((root / part).rglob('*')):
        if path.is_file() and not any(piece in {'tests', '__pycache__', 'build', 'dist'} or piece.endswith('.egg-info') for piece in path.relative_to(root).parts):
            digest.update(path.relative_to(root).as_posix().encode() + b'\0' + path.read_bytes())
digest.update((root / 'configs/apps/inventory.yaml').read_bytes())
print(f'{version}-{digest.hexdigest()[:12]}')
PY
)"
release="$release_root/$release_id"

if [[ "${1:-}" == "--dry-run" && "$#" -eq 1 ]]; then
    printf 'Release: %s\nService: %s\nConfig: %s\nPassword file: %s\n' "$release" "$service" "$app_config" "$passfile"
    exit 0
fi
[[ "$#" -eq 0 ]] || { printf 'Usage: sudo bash apps/inventory/deploy/linux/setup.sh [--dry-run]\n' >&2; exit 2; }
[[ "$EUID" -eq 0 && -d /run/systemd/system ]] || { printf 'Run as root on a systemd host\n' >&2; exit 1; }
for command in systemctl flock useradd groupadd getent install curl runuser; do command -v "$command" >/dev/null; done
[[ -f "$passfile" && ! -L "$passfile" ]] || { printf 'Create the private PostgreSQL password file first: %s\n' "$passfile" >&2; exit 1; }
[[ -L "$current" || ! -e "$current" ]] || { printf 'Current release is not a symlink\n' >&2; exit 1; }
[[ ! -L "$unit" ]] || { printf 'Refusing symlinked service unit\n' >&2; exit 1; }
if [[ -f "$unit" ]] && ! grep -q '^Description=BMRA Inventory API$' "$unit"; then
    printf 'Refusing unmanaged service unit\n' >&2; exit 1
fi
exec 9>/run/lock/bmra-inventory-setup.lock
flock -n 9 || { printf 'Another Inventory setup is running\n' >&2; exit 1; }
previous=""
if [[ -L "$current" ]]; then
    previous="$(readlink -f "$current")"
    [[ "$previous" == "$release_root/"* && -f "$previous/.complete" ]] || { printf 'Invalid current release\n' >&2; exit 1; }
fi
work="$(mktemp -d /tmp/bmra-inventory-setup.XXXXXXXX)"
had_unit=false
if [[ -f "$unit" ]]; then cp "$unit" "$work/previous.service"; had_unit=true; fi
started=false
new_release=false
rollback() {
    status="$?"
    trap - ERR
    if [[ "$started" == true ]]; then
        systemctl stop "$service" || true
        if [[ -n "$previous" ]]; then
            ln -s "$previous" "$current.rollback.$$"
            mv -Tf "$current.rollback.$$" "$current"
        else
            rm -f "$current"
        fi
        if [[ "$had_unit" == true ]]; then install -m 0644 "$work/previous.service" "$unit"; else rm -f "$unit"; fi
        systemctl daemon-reload || true
        if [[ -n "$previous" ]]; then systemctl restart "$service" || true; else systemctl disable --now "$service" || true; fi
        printf 'Inventory deployment failed; previous service restored.\n' >&2
    fi
    rm -f -- "$current.pending.$$"
    if [[ "$new_release" == true && ! -f "$release/.complete" ]]; then rm -rf -- "$release"; fi
    exit "$status"
}
trap 'rm -rf -- "$work"' EXIT
trap rollback ERR

if ! getent group "$service_user" >/dev/null; then groupadd --system "$service_user"; fi
if ! id -u "$service_user" >/dev/null 2>&1; then
    useradd --system --gid "$service_user" --home-dir /var/lib/bmra/inventory --no-create-home --shell /usr/sbin/nologin "$service_user"
fi
install -d -m 0750 -o root -g "$service_user" /etc/bmra/inventory
chown "$service_user:$service_user" "$passfile"
chmod 0600 "$passfile"

if [[ ! -d "$release" ]]; then
    "$python_bin" -m venv "$work/build-venv"
    install -d -m 0755 "$work/wheels"
    "$work/build-venv/bin/python" -m pip wheel --no-deps --wheel-dir "$work/wheels" "$repo_root/packages/bmra_core" "$repo_root/apps/inventory/backend"
    install -d -m 0755 "$release/backend/config"
    new_release=true
    "$python_bin" -m venv "$release/backend/.venv"
    "$release/backend/.venv/bin/python" -m pip install "$work"/wheels/*.whl
    install -m 0644 "$app_config" "$release/backend/config/inventory.yaml"
    chown -R root:root "$release"
    chmod -R go-w "$release"
    touch "$release/.complete"
elif [[ ! -f "$release/.complete" || ! -x "$release/backend/.venv/bin/python" ]]; then
    printf 'Incomplete release: %s\n' "$release" >&2; exit 1
fi
# Repair releases built by earlier installers with umask 027 as well as new ones.
# The venv contains code and dependencies, never the PostgreSQL password.
chmod -R a+rX "$release/backend/.venv"
runuser -u "$service_user" -- "$release/backend/.venv/bin/uvicorn" --version >/dev/null
# Check the exact credentials and schema as the service account before touching
# the unit. This reports authentication and missing-schema errors directly.
env -u BMRA_INVENTORY_DATABASE_URL -u PGPASSWORD \
    BMRA_INVENTORY_CONFIG="$release/backend/config/inventory.yaml" PGPASSFILE="$passfile" \
    runuser -u "$service_user" -- "$release/backend/.venv/bin/python" - "$passfile" <<'PY'
import os
import sys
from pathlib import Path

import psycopg
from bmra_inventory.config import database_dsn
from bmra_core.config import read_flat_config

passfile = Path(sys.argv[1])
if os.environ.get("PGPASSFILE") != str(passfile):
    raise SystemExit("Inventory database preflight failed: PGPASSFILE was not passed to the service account")
try:
    lines = passfile.read_text().splitlines()
except OSError as error:
    raise SystemExit(f"Inventory database preflight failed: cannot read password file: {error}") from error

settings = read_flat_config(Path(os.environ["BMRA_INVENTORY_CONFIG"]))
expected = (settings["postgres_host"], settings["postgres_port"],
            settings["postgres_database"], settings["postgres_user"])

def fields_of(line):
    fields, part, escaped = [], [], False
    for char in line:
        if escaped:
            part.append(char)
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == ":":
            fields.append("".join(part))
            part = []
        else:
            part.append(char)
    fields.append("".join(part))
    return fields

matches = [parts for line in lines if line and not line.startswith("#")
           if len(parts := fields_of(line)) == 5
           and all(actual in (want, "*") for actual, want in zip(parts[:4], expected))]
if not matches or not matches[0][4]:
    raise SystemExit("Inventory database preflight failed: password file has no matching nonempty entry for "
                     + ":".join(expected) + "; use host:port:database:user:password")

try:
    with psycopg.connect(database_dsn(), connect_timeout=3) as connection:
        connection.execute("SELECT 1 FROM inventory.editor_rows LIMIT 0")
except Exception as error:
    raise SystemExit(f"Inventory database preflight failed: {error}") from error
PY

cat > "$work/service" <<EOF
[Unit]
Description=BMRA Inventory API
After=network.target postgresql.service

[Service]
Type=simple
User=$service_user
Group=$service_user
WorkingDirectory=$current/backend
Environment=BMRA_INVENTORY_CONFIG=$current/backend/config/inventory.yaml
Environment=PGPASSFILE=$passfile
ExecStart=$current/backend/.venv/bin/uvicorn bmra_inventory.main:app --host $host --port $port
Restart=on-failure
RestartSec=3
UMask=0027
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true

[Install]
WantedBy=multi-user.target
EOF
started=true
install -m 0644 "$work/service" "$unit"
ln -s "$release" "$current.pending.$$"
mv -Tf "$current.pending.$$" "$current"
systemctl daemon-reload
systemctl enable "$service"
systemctl restart "$service"
ready=false
for attempt in {1..20}; do
    if curl --fail --silent --noproxy '*' --max-time 2 "http://${host}:${port}/api/inventory/v1/health/ready" >/dev/null; then ready=true; break; fi
    sleep 0.5
done
if [[ "$ready" != true ]]; then
    printf 'Inventory API failed readiness; response:\n' >&2
    curl --silent --show-error --noproxy '*' --max-time 3 \
        "http://${host}:${port}/api/inventory/v1/health/ready" >&2 || true
    printf '\nInspect journalctl -u %s\n' "$service" >&2
    false
fi
systemctl is-active --quiet "$service"
started=false
printf 'Installed %s; Inventory API ready on %s:%s\n' "$release_id" "$host" "$port"
