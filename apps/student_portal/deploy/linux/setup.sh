#!/usr/bin/env bash
# Build and activate an independent portal API release after migrations.
set -Eeuo pipefail
umask 022
repo_root="$(cd "$(dirname "$0")/../../../.." && pwd)"
python_bin="${BMRA_PYTHON:-$repo_root/.venv/bin/python3}"
renderer="$repo_root/deploy/linux/configure.py"
"$python_bin" "$renderer" validate >/dev/null
release_root="$("$python_bin" "$renderer" field release_root --app student_portal)"
host="$("$python_bin" "$renderer" field host --app student_portal)"
port="$("$python_bin" "$renderer" field port --app student_portal)"
current="${release_root%/releases}/current"
service="bmra-student-portal.service"
unit="/etc/systemd/system/$service"
user="bmra-student-portal"
passfile="/etc/bmra/student_portal/pgpass"
tokenfile="/etc/bmra/student_portal/admin_token"
assets="/srv/bmra/data/student_portal/assets"
release_id="$("$python_bin" - "$repo_root" <<'PY'
import hashlib,sys
from pathlib import Path
root=Path(sys.argv[1]); digest=hashlib.sha256()
for name in ('apps/student_portal/backend','packages/bmra_core','configs/apps/student_portal.yaml'):
    path=root/name
    for file in ([path] if path.is_file() else sorted(path.rglob('*'))):
        if file.is_file() and not any(part in ('__pycache__','tests') for part in file.parts):
            digest.update(file.relative_to(root).as_posix().encode()+b'\0'+file.read_bytes())
print(digest.hexdigest()[:16])
PY
)"
release="$release_root/$release_id"
if [[ "${1:-}" == "--dry-run" && "$#" -eq 1 ]]; then
  printf 'Release: %s\nService: %s\nAssets: %s\n' "$release" "$service" "$assets"; exit 0
fi
[[ "$#" -eq 0 ]] || { printf 'Usage: setup.sh [--dry-run]\n' >&2; exit 2; }
[[ "$EUID" -eq 0 && -d /run/systemd/system ]] || { printf 'Run as root on a systemd host\n' >&2; exit 1; }
[[ -f "$passfile" && ! -L "$passfile" && -f "$tokenfile" && ! -L "$tokenfile" ]] || { printf 'Private pgpass and admin_token files are required\n' >&2; exit 1; }
[[ -L "$current" || ! -e "$current" ]] || { printf 'Current release must be a symlink\n' >&2; exit 1; }
for cmd in systemctl install runuser curl; do command -v "$cmd" >/dev/null; done
if ! getent group "$user" >/dev/null; then groupadd --system "$user"; fi
if ! id -u "$user" >/dev/null 2>&1; then useradd --system --gid "$user" --home-dir /var/lib/bmra/student_portal --no-create-home --shell /usr/sbin/nologin "$user"; fi
install -d -m 0750 -o root -g "$user" /etc/bmra/student_portal
chown "$user:$user" "$passfile" "$tokenfile"
chmod 0600 "$passfile" "$tokenfile"
install -d -m 0700 -o "$user" -g "$user" "$assets"
previous=""; [[ ! -L "$current" ]] || previous="$(readlink -f "$current")"
work="$(mktemp -d /tmp/bmra-student-portal.XXXXXXXX)"
trap 'rm -rf "$work"' EXIT
if [[ ! -f "$release/.complete" ]]; then
  install -d -m 0755 "$release/backend/config"
  "$python_bin" -m venv "$release/backend/.venv"
  "$release/backend/.venv/bin/python" -m pip install "$repo_root/packages/bmra_core" "$repo_root/apps/student_portal/backend"
  install -m 0644 "$repo_root/configs/apps/student_portal.yaml" "$release/backend/config/student_portal.yaml"
  touch "$release/.complete"
fi
chmod -R a+rX "$release/backend/.venv"
runuser -u "$user" -- "$release/backend/.venv/bin/uvicorn" --version >/dev/null
cat > "$work/service" <<EOF
[Unit]
Description=BMRA Student Portal API
After=network.target postgresql.service

[Service]
Type=simple
User=$user
Group=$user
WorkingDirectory=$current/backend
Environment=BMRA_STUDENT_PORTAL_CONFIG=$current/backend/config/student_portal.yaml
Environment=PGPASSFILE=$passfile
ExecStart=$current/backend/.venv/bin/uvicorn bmra_student_portal.main:app --host $host --port $port
Restart=on-failure
RestartSec=3
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=$assets

[Install]
WantedBy=multi-user.target
EOF
[[ ! -L "$unit" ]] || { printf 'Refusing symlinked unit\n' >&2; exit 1; }
if [[ -f "$unit" ]]; then cp "$unit" "$work/previous.service"; fi
rollback() {
  status=$?
  if [[ "$status" -ne 0 ]]; then
    if [[ -n "$previous" ]]; then ln -sfn "$previous" "$current"; else rm -f "$current"; fi
    if [[ -f "$work/previous.service" ]]; then cp "$work/previous.service" "$unit"; else rm -f "$unit"; fi
    systemctl daemon-reload || true
    if [[ -n "$previous" ]]; then systemctl restart "$service" || true; fi
  fi
}
trap rollback ERR
install -m 0644 "$work/service" "$unit"
ln -sfn "$release" "$current"
systemctl daemon-reload
systemctl enable "$service"
systemctl restart "$service"
ready=false
for attempt in {1..20}; do
  if curl --fail --silent --noproxy '*' --max-time 2 "http://$host:$port/api/student_portal/v1/health/ready" >/dev/null; then ready=true; break; fi
  sleep 0.5
done
[[ "$ready" == true ]] || { printf 'Portal API failed readiness; inspect journalctl -u %s\n' "$service" >&2; false; }
trap - ERR
printf 'Installed %s; portal API ready on %s:%s\n' "$release_id" "$host" "$port"
