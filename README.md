# BMRA Research & Genomics Tools Suite

A modular monorepo for independent BMRA research applications. **Phase 0 implements the Sanger application** and three small shared Python packages. Other internal applications are documented placeholders. The public student portal is a separate deployment and is not in this repository.

The current Sanger API and native HTML/CSS/JavaScript frontend support ApE/GenBank, FASTA, AB1/ABI and `.seq` imports; sequence and annotation display; same-length substitutions; project storage; and reference alignment against up to three reads with forward/reverse-complement choice and terminal overhangs. These remain research tools, not clinical diagnostic software.

## Repository

```text
apps/
  sanger/backend/       FastAPI service and filesystem repository
  sanger/frontend/      Native standalone browser frontend
  hub, sequence, ngs, protocol, budget, catalog/  Planned apps
packages/
  bmra_bio/             Sequence models, import, annotations and alignment
  bmra_core/            Shared flat configuration reader
  bmra_contracts/       Versioned artifact reference contract
  bmra_research, bmra_ui/  Planned packages
configs/                 Suite registry and environment examples
infrastructure/          Nginx and systemd templates; optional Docker placeholder
scripts/                 Development setup and launch commands
deploy/linux/            Host installer for the Sanger systemd service
tests/                   HTTP integration and fixture policy
docs/                    Implemented architecture and decision records
config/framework.yaml    Preserved legacy configuration (not the new default)
data/projects/            Preserved legacy project data (Git ignored)
data/raw/                 Existing tracked research fixtures; review classification
```

Each implemented Python package has its own `pyproject.toml` and can be built or released independently. The root `pyproject.toml` holds workspace tooling only. Existing Git history and project files remain in place.

## Local development and testing

Requires Python 3.11 or newer. From the repository root:

```bash
bash scripts/setup-dev.sh
.venv/bin/python -m pytest -q
```

These scripts are local test tools. The setup script creates `.venv` and installs `bmra_core`, `bmra_bio`, `bmra_contracts` and `bmra_sanger` in editable mode. It needs access to the declared Python packages. HTTP integration tests bind a temporary local loopback port and use synthetic data.

To start the **headless backend**:

```bash
bash scripts/run-intranet.sh
```

It binds `127.0.0.1:8102` by default. OpenAPI documentation is at `http://127.0.0.1:8102/api/sanger/v1/docs`; liveness is at `/api/sanger/v1/health/live`. The backend runs without frontend files installed.

For a convenient **same-origin development UI**:

```bash
SANGER_SERVE_FRONTEND=true bash scripts/run-intranet.sh
```

Open `http://127.0.0.1:8102/apps/sanger/`. For an **independently hosted frontend**, run the backend headless, set `window.BMRA_SANGER_API_BASE_URL` in [`apps/sanger/frontend/config/api.js`](apps/sanger/frontend/config/api.js) to its full API URL, set `SANGER_CORS_ORIGINS` to the frontend's exact origin, then run:

```bash
bash scripts/run-sanger-frontend.sh
```

The frontend then opens at `http://127.0.0.1:8108/`. The default API base is `/api/sanger/v1`, suited to same-origin proxy routing. No privileged credentials belong in frontend code. CORS permits browser access from specified origins; it does not authenticate users.

## API and compatibility

The authoritative API prefix is `/api/sanger/v1`. The existing `/api/...` routes remain as aliases for Phase 0 compatibility.

| Method | Versioned route | Purpose |
| --- | --- | --- |
| GET | `/health/live`, `/health/ready`, `/info` | Service status and version |
| GET | `/records` | List current records |
| POST | `/records/import` | Import one file with `project` and `name` form fields |
| PUT | `/records` | Save a record |
| POST | `/records/features` | Add a feature to a submitted record |
| POST | `/align` | Align one to three submitted reads to a reference |

Feature coordinates remain **one-based, inclusive** in the current API and JSON storage. Errors from application and validation handlers use `{"error": {"code": "...", "message": "..."}}`. The API has no revision IDs or concurrency control yet.

The Python import path changed from `sanger_query` to `bmra_sanger` or `bmra_bio`. `pip install -e .` at the repository root is replaced by the per-package setup above. The native frontend moved from `/` and `/static/` to `/apps/sanger/` when optionally served by the backend; a `/` redirect is provided in that mode. The old `config/framework.yaml` is preserved but the new backend uses its own example config by default.

## Configuration and storage

The backend reads [`apps/sanger/backend/config/framework.example.yaml`](apps/sanger/backend/config/framework.example.yaml) in a source checkout. Set `BMRA_SANGER_CONFIG` to an external config path for deployment; **a wheel installation requires this setting**. `SANGER_PROJECTS_DIR`, `SANGER_BIND_HOST`, `SANGER_PORT`, `SANGER_ALLOWED_CIDRS`, `SANGER_CORS_ORIGINS`, `SANGER_SERVE_FRONTEND` and `SANGER_FRONTEND_DIR` are optional overrides. The backend defaults to the existing `data/projects/` in a source checkout, so existing records load without migration. Use an absolute storage path outside the source tree for deployment.

The filesystem repository keeps the existing `source.<extension>` and `records.json` format. Edits do not modify source files. Stable UUIDs, source checksums, SQLite metadata, immutable revision history and optimistic concurrency are planned work; no database migration has occurred.

## Deployment and security

On a Linux host running systemd, preview and install the Sanger backend with:

```bash
bash deploy/linux/setup.sh --dry-run
sudo bash deploy/linux/setup.sh
```

The installer builds non-editable wheels into an isolated release under `/opt/bmra/apps/sanger/`, creates a dedicated service account, writes `/etc/bmra/sanger/framework.yaml` only if absent, and enables `bmra-sanger.service` at boot on `127.0.0.1:8102`. It copies legacy `data/projects/` to `/srv/bmra/data/sanger/projects/` only when the target is empty, verifies file checksums and leaves the source unchanged. Use `--skip-legacy-data` to start with empty storage. Repeated installs reuse an unchanged release and preserve existing config and data. See the [Linux deployment guide](deploy/linux/README.md) for verification and recovery commands.

The frontend is included as static release files for an internal Nginx gateway; the installer does not enable Nginx. The [Nginx example](infrastructure/nginx/sanger.example.conf) requires a verified authentication gate. No host installation has been run from this workspace. Other applications will receive their own runtime, configuration and storage when implemented.

The current Sanger backend retains a client-IP allowlist but has **no user authentication or project authorization**. Do not use it as a multiuser restricted-data service until verified identity, project permissions, HTTPS, audit, backups and restore testing are in place. Existing `data/raw/` files are tracked in Git; review their classification and repository access before wider distribution. Adding `data/raw/` to `.gitignore` prevents new files from being added accidentally but does not remove tracked files or Git history.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for implementation boundaries, planned decisions and migration work. The original proposed design remains at [`BMRA_ARCHITECTURE.md`](BMRA_ARCHITECTURE.md).
