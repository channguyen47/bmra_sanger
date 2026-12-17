#!/usr/bin/env bash
# Build and activate an isolated Primer Design API release.
set -Eeuo pipefail
umask 022

repo_root="$(cd "$(dirname "$0")/../../../.." && pwd)"
renderer="$repo_root/deploy/linux/configure.py"
framework="$repo_root/configs/framework.yaml"
app_config="$repo_root/configs/apps/primer_design.yaml"
python_bin="${BMRA_PYTHON:-$repo_root/.venv/bin/python3}"
service="bmra-primer-design.service"
service_user="bmra-primer-design"
unit="/etc/systemd/system/$service"
bind_target="/srv/bmra/data/primer_design/reference"

[[ "$#" -eq 0 || ( "$#" -eq 1 && "$1" == "--dry-run" ) ]] || {
    printf 'Usage: sudo bash apps/primer_design/deploy/linux/setup.sh [--dry-run]\n' >&2; exit 2;
}
[[ -x "$python_bin" ]] || { printf 'Python not found: %s\n' "$python_bin" >&2; exit 1; }
"$python_bin" "$renderer" validate --config "$framework" >/dev/null
release_root="$("$python_bin" "$renderer" field release_root --app primer_design)"
host="$("$python_bin" "$renderer" field host --app primer_design)"
port="$("$python_bin" "$renderer" field port --app primer_design)"
reference="$("$python_bin" "$renderer" field reference_fasta --app primer_design)"
build="$("$python_bin" "$renderer" field genome_build --app primer_design)"
max_bases="$("$python_bin" "$renderer" field max_template_bases --app primer_design)"
[[ "$("$python_bin" "$renderer" field service_name --app primer_design)" == "bmra-primer-design" ]] || {
    printf 'Unexpected Primer Design service name\n' >&2; exit 1;
}
[[ -f "$reference" && -f "$reference.fai" && ! -L "$reference" && ! -L "$reference.fai" ]] || {
    printf 'Indexed reference FASTA is missing or symlinked: %s\n' "$reference" >&2; exit 1;
}
source_dir="$(dirname "$reference")"
service_reference="$bind_target/$(basename "$reference")"
current="${release_root%/releases}/current"

release_id="$("$python_bin" - "$repo_root" <<'PY'
import hashlib, sys, tomllib
from pathlib import Path
root = Path(sys.argv[1])
version = tomllib.loads((root / 'apps/primer_design/pyproject.toml').read_text())['project']['version']
digest = hashlib.sha256()
for part in ('apps/primer_design/pyproject.toml', 'apps/primer_design/src', 'configs/apps/primer_design.yaml'):
    path = root / part
    files = [path] if path.is_file() else sorted(path.rglob('*'))
    for file in files:
        if file.is_file() and not any(piece in {'__pycache__', 'build', 'dist'} or piece.endswith('.egg-info')
                                      for piece in file.relative_to(root).parts):
            digest.update(file.relative_to(root).as_posix().encode() + b'\0' + file.read_bytes())
print(f'{version}-{digest.hexdigest()[:12]}')
PY
)"
release="$release_root/$release_id"

if [[ "${1:-}" == "--dry-run" ]]; then
    printf 'Release: %s\nService: %s on %s:%s\n' "$release" "$service" "$host" "$port"
    printf 'Reference: %s (%s)\nRead-only service mount: %s\n' "$reference" "$build" "$service_reference"
    printf 'Maximum template: %s bases\n' "$max_bases"
    exit 0
fi

[[ "$EUID" -eq 0 && -d /run/systemd/system ]] || {
    printf 'Run as root on a systemd host\n' >&2; exit 1;
}
for command in systemctl flock useradd groupadd getent install curl runuser; do
    command -v "$command" >/dev/null || { printf 'Missing command: %s\n' "$command" >&2; exit 1; }
done
[[ -L "$current" || ! -e "$current" ]] || { printf 'Current release is not a symlink\n' >&2; exit 1; }
[[ ! -L "$unit" ]] || { printf 'Refusing symlinked service unit\n' >&2; exit 1; }
if [[ -f "$unit" ]] && ! grep -q '^Description=BMRA Primer Design API$' "$unit"; then
    printf 'Refusing unmanaged service unit\n' >&2; exit 1
fi
exec 9>/run/lock/bmra-primer-design-setup.lock
flock -n 9 || { printf 'Another Primer Design setup is running\n' >&2; exit 1; }

previous=""
if [[ -L "$current" ]]; then
    previous="$(readlink -f "$current")"
    [[ "$previous" == "$release_root/"* && -f "$previous/.complete" ]] || {
        printf 'Invalid previous release\n' >&2; exit 1;
    }
fi
work="$(mktemp -d /tmp/bmra-primer-design-setup.XXXXXXXX)"
had_unit=false
was_enabled=false
if [[ -f "$unit" ]]; then cp "$unit" "$work/previous.service"; had_unit=true; fi
if systemctl is-enabled --quiet "$service" 2>/dev/null; then was_enabled=true; fi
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
        if [[ "$was_enabled" == false ]]; then systemctl disable "$service" || true; fi
        printf 'Primer Design deployment failed; previous service restored.\n' >&2
    fi
    rm -f -- "$current.pending.$$"
    if [[ "$new_release" == true && ! -f "$release/.complete" ]]; then rm -rf -- "$release"; fi
    exit "$status"
}
trap 'rm -rf -- "$work"' EXIT
trap rollback ERR

if ! getent group "$service_user" >/dev/null; then groupadd --system "$service_user"; fi
if ! id -u "$service_user" >/dev/null 2>&1; then
    useradd --system --gid "$service_user" --home-dir /var/lib/bmra/primer_design \
        --no-create-home --shell /usr/sbin/nologin "$service_user"
fi
install -d -m 0755 "$release_root" "$bind_target"
if [[ ! -d "$release" ]]; then
    "$python_bin" -m venv "$work/build-venv"
    install -d -m 0755 "$work/wheels"
    "$work/build-venv/bin/python" -m pip wheel --no-deps --wheel-dir "$work/wheels" "$repo_root/apps/primer_design"
    install -d -m 0755 "$release/backend/config"
    new_release=true
    "$python_bin" -m venv "$release/backend/.venv"
    "$release/backend/.venv/bin/python" -m pip install "$work"/wheels/bmra_primer_design*.whl
    install -m 0644 "$app_config" "$release/backend/config/primer_design.yaml"
    chown -R root:root "$release"
    chmod -R go-w "$release"
    touch "$release/.complete"
elif [[ ! -f "$release/.complete" || ! -x "$release/backend/.venv/bin/python" ]]; then
    printf 'Incomplete release: %s\n' "$release" >&2; exit 1
fi
chmod -R a+rX "$release/backend/.venv"
runuser -u "$service_user" -- "$release/backend/.venv/bin/python" -c 'import bmra_primer.api, primer3, matplotlib' >/dev/null

cat > "$work/service" <<EOF
[Unit]
Description=BMRA Primer Design API
After=network.target

[Service]
Type=simple
User=$service_user
Group=$service_user
WorkingDirectory=$current/backend
Environment=BMRA_PRIMER_REFERENCE=$service_reference
Environment=BMRA_PRIMER_BUILD=$build
Environment=BMRA_PRIMER_MAX_TEMPLATE_BASES=$max_bases
Environment=MPLCONFIGDIR=/tmp/bmra-primer-mpl
ExecStart=$current/backend/.venv/bin/uvicorn bmra_primer.api:app --host $host --port $port
Restart=on-failure
RestartSec=3
UMask=0027
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
BindReadOnlyPaths=$source_dir:$bind_target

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
    if curl --fail --silent --noproxy '*' --max-time 2 \
        "http://${host}:${port}/api/primer_design/v1/health/ready" >/dev/null; then
        ready=true
        break
    fi
    sleep 0.5
done
if [[ "$ready" != true ]]; then
    printf 'Primer Design API failed readiness; inspect journalctl -u %s\n' "$service" >&2
    false
fi
systemctl is-active --quiet "$service"
started=false
printf 'Installed %s; Primer Design API ready on %s:%s\n' "$release_id" "$host" "$port"
