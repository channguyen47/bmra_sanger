# BMRA Research & Genomics Tools Suite

A modular monorepo for independent BMRA research applications. **Sanger is the only implemented API application.** The shared browser Hub provides the Overview and loads app-owned frontend modules. Other internal applications are documented placeholders. The public student portal is a separate deployment and is not in this repository.

The current Sanger API and native HTML/CSS/JavaScript frontend support ApE/GenBank, FASTA, AB1/ABI and `.seq` imports; sequence and annotation display; AB1 chromatograms; same-length substitutions; project storage; and one-read reference alignment with forward/reverse-complement choice and terminal overhangs. These remain research tools, not clinical diagnostic software.

## Repository

```text
apps/
  sanger/backend/       FastAPI service and filesystem repository
  sanger/frontend/      Sanger-owned browser module
  hub/frontend/         Shared shell and Overview
  hub, sequence, ngs, protocol, budget, catalog/  Planned apps
packages/
  bmra_ui/              Shared frontend styles and helpers
  bmra_bio/             Sequence models, import, annotations and alignment
  bmra_core/            Shared flat configuration reader
  bmra_contracts/       Versioned artifact reference contract
  bmra_research/        Planned package
configs/                 Active Hub config and environment examples
infrastructure/          Nginx and systemd templates; optional Docker placeholder
scripts/                 Development setup and launch commands
apps/sanger/deploy/linux/    Sanger API service installer
deploy/linux/            Shared frontend publisher and deployment guide
tests/                   HTTP integration and fixture policy
docs/                    Implemented architecture and decision records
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

To start the Sanger API in a source checkout:

```bash
bash scripts/run-intranet.sh
```

The current local `apps/sanger/backend/config/framework.yaml` selects its host, port, data path and `serve_frontend` mode. With `serve_frontend: true`, the backend builds and serves the shared Hub at `/`; Sanger appears as a module on the Overview page. With `serve_frontend: false`, the backend serves only `/api/sanger/v1/`. Its OpenAPI documentation is at `/api/sanger/v1/docs`.

The Hub and app modules use same-origin `/api/<app>/v1` paths. Shared frontend code is in `packages/bmra_ui/frontend/`; Sanger's screen and behavior are in `apps/sanger/frontend/`. The Hub release is independent of the Sanger API release.

## API and compatibility

The authoritative API prefix is `/api/sanger/v1`. The existing `/api/...` routes remain as aliases for Phase 0 compatibility.

| Method | Versioned route | Purpose |
| --- | --- | --- |
| GET | `/health/live`, `/health/ready`, `/info` | Service status and version |
| GET | `/records` | List current records |
| POST | `/records/import` | Import one file with `project` and `name` form fields |
| GET | `/records/{project}/{entry_id}/{record_index}/trace?start_base=1&end_base=50` | Get a bounded AB1 trace window for a verified read |
| PUT | `/records` | Save a record |
| POST | `/records/features` | Add a feature to a submitted record |
| POST | `/align` | Align exactly one submitted read to a reference |

Feature coordinates remain **one-based, inclusive** in the current API and JSON storage. Errors from application and validation handlers use `{"error": {"code": "...", "message": "..."}}`. The API has no revision IDs or concurrency control yet.

The Python import path changed from `sanger_query` to `bmra_sanger` or `bmra_bio`. `pip install -e .` at the repository root is replaced by the per-package setup above. The Sanger screen is assembled into the shared Hub at `/`, and app assets are served under `/apps/sanger/`. Backend defaults live under `apps/sanger/backend/config/`.

## Configuration and storage

`configs/framework.yaml` defines the general Hub settings, enabled modules and frontend release paths. Each app owns `apps/<app>/backend/config/framework.yaml`; Sanger's current source-checkout file includes local host, port, data and deployment metadata. The local hosting script reads Sanger's in-repo config. Its `projects_dir` applies locally; `deploy_projects_dir` is the service-owned storage path. The installer copies the same config into its versioned release and generates the systemd unit from it. Changing the source config requires rerunning the app installer. The app-local `.env.example` is a variable reference; the hosting and setup scripts do not load it.

The filesystem repository keeps the existing `source.<extension>` and `records.json` format. A same-stem AB1 and sequence file imported into the same project are stored in one entry, regardless of import order; the second source is named `trace.ab1` or `companion.<extension>`. Both files remain available as records. Pairing uses an exact unique match or a unique contiguous substring of the AB1 base calls, including reverse-complement matches. For older entries without original-filename metadata, an AB1 can attach when the entry folder name matches its stem and the immutable source sequence verifies against its base calls. A mismatch leaves the AB1 visible but disables the trace overlay for that sequence record. Import the companion file into the same project using its original filename stem. Edits do not modify source files. Stable UUIDs, source checksums, SQLite metadata, immutable revision history and optimistic concurrency are planned work; no database migration has occurred.

## Deployment and security

On a Linux host running systemd, publish the Hub first when `serve_frontend: true`, then install Sanger:

```bash
sudo bash deploy/linux/publish-frontend.sh
bash apps/sanger/deploy/linux/setup.sh --dry-run
sudo bash apps/sanger/deploy/linux/setup.sh
```

The Sanger installer builds its wheels into an isolated API release under `/opt/bmra/apps/sanger/`, creates a dedicated service account, uses the app-owned repository config and enables `bmra-sanger.service` at boot. The installed listener follows the current app config (`10.10.20.11:8102` in this checkout). It copies legacy `data/projects/` to `/srv/bmra/data/sanger/projects/` only when the target is empty, verifies file checksums and leaves the source unchanged. Use `--skip-legacy-data` to start with empty storage. Repeated installs reuse an unchanged release and preserve existing config and data. See the [Linux deployment guide](deploy/linux/README.md) for verification and recovery commands.

Publish the Hub and enabled app modules separately with `sudo bash deploy/linux/publish-frontend.sh`. When Sanger's `serve_frontend` is `true`, publish before installing the Sanger service; the service then serves the Hub at `/` on its configured host and port. With `false`, Sanger serves only its API and Nginx can serve the Hub separately. Neither script enables Nginx. The [Nginx example](infrastructure/nginx/sanger.example.conf) requires a verified authentication gate. Other applications will receive their own runtime, configuration and storage when implemented.

The current Sanger backend retains a client-IP allowlist but has **no user authentication or project authorization**. Do not use it as a multiuser restricted-data service until verified identity, project permissions, HTTPS, audit, backups and restore testing are in place. Existing `data/raw/` files are tracked in Git; review their classification and repository access before wider distribution. Adding `data/raw/` to `.gitignore` prevents new files from being added accidentally but does not remove tracked files or Git history.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for implementation boundaries, planned decisions and migration work. The original proposed design remains at [`BMRA_ARCHITECTURE.md`](BMRA_ARCHITECTURE.md).
