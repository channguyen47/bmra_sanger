#!/usr/bin/env bash
# Install only the Sanger API as a systemd service enabled at boot.
set -Eeuo pipefail
umask 022

repo_root="$(cd "$(dirname "$0")/../../../.." && pwd)"
service_name="bmra-sanger.service"
service_user="bmra-sanger"
release_root="/opt/bmra/apps/sanger/releases"
current_link="/opt/bmra/apps/sanger/current"
pending_link="$current_link.pending.$$"
unit_file="/etc/systemd/system/$service_name"
config_file="$repo_root/apps/sanger/backend/config/framework.yaml"
data_root="/srv/bmra/data/sanger"
projects_dir="$data_root/projects"
state_dir="/var/lib/bmra/sanger"
# sudo may use a different PATH and an older system python3.
python_bin="${BMRA_PYTHON:-$repo_root/.venv/bin/python3}"
dry_run=false
skip_legacy_data=false

usage() {
    cat <<'USAGE'
Usage: bash apps/sanger/deploy/linux/setup.sh --dry-run
       sudo bash apps/sanger/deploy/linux/setup.sh [--skip-legacy-data]

Build an isolated Sanger release from the repository config, install its
systemd unit and enable it at boot. Project data are preserved. On a first
install, data/projects/ is copied when the target is empty.
USAGE
}

fail() {
    printf 'BMRA Sanger setup: %s\n' "$*" >&2
    return 1
}

for argument in "$@"; do
    case "$argument" in
        --dry-run) dry_run=true ;;
        --skip-legacy-data) skip_legacy_data=true ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; fail "Unknown option: $argument" ;;
    esac
done

[[ -n "$python_bin" ]] || fail "Python 3.11 or newer was not found; set BMRA_PYTHON to an absolute interpreter path"
command -v "$python_bin" >/dev/null || fail "Python executable not found: $python_bin"
if ! "$python_bin" -c 'import sys; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1; then
    fail "Python 3.11 or newer is required; selected $python_bin ($("$python_bin" --version 2>&1))"
fi
# The app-owned repository file is the only configuration source.
[[ -f "$config_file" && ! -L "$config_file" ]] || fail "Missing or symlinked app config: $config_file"
"$python_bin" "$repo_root/deploy/linux/configure.py" validate --config "$config_file" >/dev/null
release_root="$("$python_bin" "$repo_root/deploy/linux/configure.py" field release_root --config "$config_file")"
projects_dir="$("$python_bin" "$repo_root/deploy/linux/configure.py" field deploy_projects_dir --config "$config_file")"
serve_frontend="$("$python_bin" "$repo_root/deploy/linux/configure.py" field serve_frontend --config "$config_file")"
if [[ "$serve_frontend" == "true" ]]; then
    frontend_current="$("$python_bin" "$repo_root/deploy/linux/configure.py" suite-field frontend_current)"
fi
data_root="$(dirname "$projects_dir")"
current_link="${release_root%/releases}/current"
pending_link="$current_link.pending.$$"

release_id="$("$python_bin" - "$repo_root" <<'PY'
import hashlib
import sys
import tomllib
from pathlib import Path

root = Path(sys.argv[1])
version = tomllib.loads((root / "apps/sanger/backend/pyproject.toml").read_text())["project"]["version"]
digest = hashlib.sha256()
parts = (
    "apps/sanger/backend",
    "packages/bmra_bio",
    "packages/bmra_core",
    "packages/bmra_contracts",
)
for part in parts:
    for path in sorted((root / part).rglob("*")):
        if not path.is_file() or any(piece in {"tests", "docs", "__pycache__", "build", "dist"} or piece.endswith(".egg-info") for piece in path.relative_to(root).parts):
            continue
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
print(f"{version}-{digest.hexdigest()[:12]}")
PY
)"
release_dir="$release_root/$release_id"

if [[ "$dry_run" == true ]]; then
    printf 'Python: %s (%s)\n' "$python_bin" "$("$python_bin" --version)"
    printf 'Release: %s\n' "$release_dir"
    printf 'Service: %s (enabled at boot)\n' "$service_name"
    printf 'Config source: %s\n' "$config_file"
    printf 'Project data: %s (existing data preserved)\n' "$projects_dir"
    if [[ "$serve_frontend" == "true" ]]; then printf 'Frontend: %s (publish before setup)\n' "$frontend_current"; fi
    if [[ "$skip_legacy_data" == false && -d "$repo_root/data/projects" ]]; then
        printf 'Legacy data: copy %s/data/projects/ if the target is empty\n' "$repo_root"
    fi
    exit 0
fi

[[ "$EUID" -eq 0 ]] || fail "Run with sudo or as root"
if [[ "$serve_frontend" == "true" && ! -f "$frontend_current/.complete" ]]; then
    fail "Frontend release missing at $frontend_current; run sudo bash deploy/linux/publish-frontend.sh first"
fi
[[ -d /run/systemd/system ]] || fail "This host is not running systemd"
for required in systemctl flock useradd groupadd getent install curl; do
    command -v "$required" >/dev/null || fail "Missing required command: $required"
done
exec 9>/run/lock/bmra-sanger-setup.lock
flock -n 9 || fail "Another BMRA Sanger setup is running"

if [[ -L "$current_link" ]]; then
    previous_release="$(readlink -f "$current_link")"
    [[ "$previous_release" == "$release_root/"* ]] || fail "Current release points outside $release_root"
    [[ -f "$previous_release/.complete" ]] || fail "Current release is incomplete: $previous_release"
elif [[ -e "$current_link" ]]; then
    fail "$current_link exists and is not a symlink"
else
    previous_release=""
fi
[[ ! -L "$unit_file" ]] || fail "Refusing symlinked service unit: $unit_file"
if [[ -e "$unit_file" ]] && ! grep -q '^Description=BMRA Sanger API$' "$unit_file"; then
    fail "$unit_file belongs to an unrecognized service"
fi
[[ ! -L "$release_dir" ]] || fail "Refusing symlinked release directory: $release_dir"
[[ ! -L "$data_root" ]] || fail "Refusing symlinked data root: $data_root"

work_dir="$(mktemp -d /tmp/bmra-sanger-setup.XXXXXXXX)"
legacy_stage=""
new_release=false
deployment_started=false
had_unit=false
was_enabled=false
if [[ -f "$unit_file" ]]; then
    cp "$unit_file" "$work_dir/previous.service"
    had_unit=true
fi
if systemctl is-enabled --quiet "$service_name" 2>/dev/null; then
    was_enabled=true
fi

cleanup() {
    [[ -z "$legacy_stage" || ! -e "$legacy_stage" ]] || rm -r -- "$legacy_stage"
    [[ ! -L "$pending_link" ]] || rm -f -- "$pending_link"
    if [[ "$new_release" == true && ! -f "$release_dir/.complete" ]]; then
        rm -rf -- "$release_dir"
    fi
    rm -rf -- "$work_dir"
}

rollback() {
    local status="$?"
    trap - ERR
    if [[ "$deployment_started" == true ]]; then
        if [[ -z "$previous_release" ]]; then
            systemctl disable --now "$service_name" || true
        fi
        if [[ -n "$previous_release" ]]; then
            ln -s "$previous_release" "$current_link.rollback.$$"
            mv -Tf "$current_link.rollback.$$" "$current_link"
        else
            rm -f -- "$current_link"
        fi
        if [[ "$had_unit" == true ]]; then
            install -m 0644 "$work_dir/previous.service" "$unit_file"
        else
            rm -f -- "$unit_file"
        fi
        systemctl daemon-reload || true
        if [[ -n "$previous_release" ]]; then
            systemctl restart "$service_name" || true
        fi
        if [[ "$was_enabled" == false ]]; then
            systemctl disable "$service_name" || true
        fi
        printf 'BMRA Sanger setup failed; previous service release restored.\n' >&2
    fi
    exit "$status"
}
trap cleanup EXIT
trap rollback ERR

if [[ ! -d "$release_dir" ]]; then
    printf 'Building %s\n' "$release_id"
    "$python_bin" -m venv "$work_dir/build-venv"
    install -d -m 0755 "$work_dir/wheels"
    "$work_dir/build-venv/bin/python" -m pip wheel --no-deps --wheel-dir "$work_dir/wheels" \
        "$repo_root/packages/bmra_core" \
        "$repo_root/packages/bmra_bio" \
        "$repo_root/packages/bmra_contracts" \
        "$repo_root/apps/sanger/backend"
    install -d -m 0755 "$release_dir/backend/config"
    new_release=true
    "$python_bin" -m venv "$release_dir/backend/.venv"
    "$release_dir/backend/.venv/bin/python" -m pip install "$work_dir"/wheels/*.whl
    install -m 0644 "$config_file" "$release_dir/backend/config/framework.yaml"
    chown -R root:root "$release_dir"
    chmod -R go-w "$release_dir"
    touch "$release_dir/.complete"
elif [[ ! -f "$release_dir/.complete" || ! -x "$release_dir/backend/.venv/bin/python" ]]; then
    fail "Incomplete release exists at $release_dir; inspect it before retrying"
else
    printf 'Reusing release %s\n' "$release_id"
fi

if ! getent group "$service_user" >/dev/null; then
    groupadd --system "$service_user"
fi
if ! id -u "$service_user" >/dev/null 2>&1; then
    useradd --system --gid "$service_user" --home-dir "$state_dir" --no-create-home \
        --shell /usr/sbin/nologin "$service_user"
fi
id -nG "$service_user" | tr ' ' '\n' | grep -qx "$service_user" ||
    fail "Existing $service_user account is not in the $service_user group"
install -d -m 0750 -o "$service_user" -g "$service_user" "$state_dir"
install -d -m 0750 -o root -g "$service_user" "$data_root"
env -i PATH="$PATH" BMRA_SANGER_CONFIG="$release_dir/backend/config/framework.yaml" SANGER_PROJECTS_DIR="$projects_dir" \
    "$release_dir/backend/.venv/bin/python" - <<'PY'
from pathlib import Path
from bmra_sanger.config import load_settings

settings = load_settings()
PY

[[ "$("$python_bin" "$repo_root/deploy/linux/configure.py" field service_name --config "$config_file")" == "bmra-sanger" ]] || fail "This installer manages bmra-sanger only"
bind_host="$("$python_bin" "$repo_root/deploy/linux/configure.py" field host --config "$config_file")"
port="$("$python_bin" "$repo_root/deploy/linux/configure.py" field port --config "$config_file")"
[[ ! -L "$projects_dir" ]] || fail "Refusing symlinked project storage: $projects_dir"
[[ ! -e "$projects_dir" || -d "$projects_dir" ]] || fail "$projects_dir is not a directory"
target_empty=false
if [[ ! -e "$projects_dir" ]]; then
    target_empty=true
elif [[ -z "$(find "$projects_dir" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
    target_empty=true
fi
if [[ "$target_empty" == true && "$skip_legacy_data" == false && -d "$repo_root/data/projects" ]]; then
    [[ ! -L "$repo_root/data/projects" ]] || fail "Refusing symlinked legacy project root"
    legacy_stage="$data_root/.projects-import.$$"
    "$python_bin" - "$repo_root/data/projects" "$legacy_stage" <<'PY'
import hashlib
import shutil
import sys
from pathlib import Path

source, target = map(Path, sys.argv[1:])
for path in source.rglob("*"):
    if path.is_symlink():
        raise SystemExit(f"Legacy project data contains a symlink: {path}")
shutil.copytree(source, target)
target.chmod(0o750)
for path in source.rglob("*"):
    if path.is_file():
        copy = target / path.relative_to(source)
        with path.open("rb") as original, copy.open("rb") as copied:
            if hashlib.file_digest(original, "sha256").digest() != hashlib.file_digest(copied, "sha256").digest():
                raise SystemExit(f"Legacy project copy verification failed: {path}")
for path in target.rglob("*"):
    path.chmod(0o750 if path.is_dir() else 0o640)
PY
    chown -R "$service_user:$service_user" "$legacy_stage"
    if [[ -d "$projects_dir" ]]; then rmdir "$projects_dir"; fi
    mv "$legacy_stage" "$projects_dir"
    legacy_stage=""
    printf 'Copied legacy projects; the source data remains unchanged.\n'
else
    install -d -m 0750 -o "$service_user" -g "$service_user" "$projects_dir"
    if [[ "$target_empty" == false ]]; then
        printf 'Using existing project data at %s\n' "$projects_dir"
    fi
fi

deployment_started=true
"$python_bin" "$repo_root/deploy/linux/configure.py" render-unit "$current_link/backend/config/framework.yaml" --config "$config_file" > "$work_dir/bmra-sanger.service"
install -m 0644 "$work_dir/bmra-sanger.service" "$unit_file"
ln -s "$release_dir" "$pending_link"
mv -Tf "$pending_link" "$current_link"
systemctl daemon-reload
systemctl enable "$service_name"
systemctl restart "$service_name"

ready=false
for attempt in {1..20}; do
    if curl --fail --silent --noproxy '*' --max-time 2 \
        "http://${bind_host}:${port}/api/sanger/v1/health/ready" >/dev/null 2>&1; then
        ready=true
        break
    fi
    sleep 0.5
done
[[ "$ready" == true ]] || fail "Service did not pass readiness; see journalctl -u $service_name"
systemctl is-active --quiet "$service_name" || fail "Service is not active"
systemctl is-enabled --quiet "$service_name" || fail "Service is not enabled at boot"
deployment_started=false
printf 'Installed %s and enabled %s at boot.\n' "$release_id" "$service_name"
printf 'Readiness: http://%s:%s/api/sanger/v1/health/ready\n' "$bind_host" "$port"
