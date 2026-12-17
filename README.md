# BMRA Research & Genomics Tools Suite

A modular monorepo for independent BMRA research applications. Sanger, Inventory, the Student Project Portal, and [Primer Design](apps/primer_design/README.md) have implemented APIs and Hub modules. Primer Design also provides a standalone offline Python CLI and library. The shared browser Hub provides the Overview and loads app-owned frontend modules. Other internal applications are documented placeholders. The portal's public demo and ingress deploy separately from the internal Hub.

The current Sanger API and native HTML/CSS/JavaScript frontend support ApE/GenBank, FASTA, AB1/ABI and `.seq` imports; sequence and annotation display; AB1 chromatograms; same-length substitutions; project storage; and one-read reference alignment with forward/reverse-complement choice and terminal overhangs. These remain research tools, not clinical diagnostic software.

## Repository

```text
apps/
  sanger/backend/       FastAPI service and filesystem repository
  sanger/frontend/      Sanger-owned browser module
  inventory/            Inventory API and browser module
  student_portal/       Project API, Hub curator module, public demo
  primer_design/        Primer3 API, Hub panel, CLI and reusable engine
  hub/frontend/         Shared shell and Overview
  sequence, ngs, protocol, budget, catalog/  Planned apps
packages/
  bmra_ui/              Shared frontend styles and helpers
  bmra_bio/             Sequence models, import, annotations and alignment
  bmra_core/            Shared flat configuration reader
  bmra_contracts/       Versioned artifact reference contract
  bmra_research/        Planned package
configs/                 Hub config and app-owned config files
infrastructure/          Nginx and systemd templates; optional Docker placeholder
scripts/                 Development setup and launch commands
apps/<id>/deploy/linux/  App API service installers
deploy/linux/            Hub publisher, gateway installer and deployment guide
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

These scripts are local test tools. The setup script creates `.venv` and installs `bmra_core`, `bmra_bio`, `bmra_contracts`, `bmra_sanger`, `bmra_inventory`, `bmra_student_portal`, and `bmra_primer` in editable mode. It needs access to the declared Python packages. HTTP integration tests bind a temporary local loopback port and use synthetic data. The portal's six fictional project folders and importer are described in its [README](apps/student_portal/README.md).

To start the Sanger API in a source checkout:

```bash
bash scripts/run-intranet.sh
```

`configs/framework.yaml` selects the gateway address and enabled module IDs. Each app owns its listener and storage settings in `configs/apps/<id>.yaml`; Inventory also owns its PostgreSQL connection identity there. Sanger now serves only `/api/sanger/v1/` on `127.0.0.1:18102`; the gateway serves the Hub at `10.10.20.11:8102`. Sanger's OpenAPI documentation is at `/api/sanger/v1/docs`.

The Hub and app modules use same-origin `/api/<app>/v1` paths. Shared frontend code is in `packages/bmra_ui/frontend/`; Sanger's screen and behavior are in `apps/sanger/frontend/`. The Hub release is independent of the Sanger API release.

## Shared PostgreSQL workspace

Apps that need relational storage use one PostgreSQL database, `bmra_ws`, with
one schema per app (`inventory` and `student_portal` are implemented). Inventory uses the
`bmra_ws` login; the portal has separate editor and public-read roles. An app owns its schema and tables; other
apps obtain its data through its API rather than querying those tables.
Sanger currently keeps its existing filesystem storage. Portal files also live on
the filesystem, with metadata in PostgreSQL. See [portal setup](apps/student_portal/README.md).
Connection identifiers are set in each app's config file.

If the database has not yet been created, run this once in the main shell on
the PostgreSQL host:

```bash
sudo -u postgres createdb --owner=bmra_ws bmra_ws
```

Check that the account can connect using the host's configured authentication:

```bash
psql -X -h 127.0.0.1 -U bmra_ws -d bmra_ws \
  -c 'SELECT current_user, current_database()'
```

Keep the database password outside Git. The Inventory service uses a private
PostgreSQL password file at `/etc/bmra/inventory/pgpass`. Each app README provides its
own schema migration, seed import, and API startup commands. Start with the
[Inventory Browser setup](apps/inventory/README.md).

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

The Python import path changed from `sanger_query` to `bmra_sanger` or `bmra_bio`. `pip install -e .` at the repository root is replaced by the per-package setup above. The Sanger screen is assembled into the shared Hub at `/`, and app assets are served under `/apps/sanger/`.

## Configuration and storage

`configs/framework.yaml` contains only Hub and gateway settings. App-specific non-secret settings live in `configs/apps/<id>.yaml`. Sanger, Inventory, and Student Portal have separate backend releases and deployment guides in their app directories. Keep database passwords and the portal admin token outside Git; database-backed services use service-owned PostgreSQL password files.

The filesystem repository keeps the existing `source.<extension>` and `records.json` format. A same-stem AB1 and sequence file imported into the same project are stored in one entry, regardless of import order; the second source is named `trace.ab1` or `companion.<extension>`. Both files remain available as records. Pairing uses an exact unique match or a unique contiguous substring of the AB1 base calls, including reverse-complement matches. For older entries without original-filename metadata, an AB1 can attach when the entry folder name matches its stem and the immutable source sequence verifies against its base calls. A mismatch leaves the AB1 visible but disables the trace overlay for that sequence record. Import the companion file into the same project using its original filename stem. Edits do not modify source files. Stable UUIDs, source checksums, SQLite metadata, immutable revision history and optimistic concurrency are planned work; no database migration has occurred.

## Deployment and security

On a Linux host running systemd, install each enabled API before publishing the Hub. See [Sanger deployment](apps/sanger/deploy/README.md) and [Inventory deployment](apps/inventory/deploy/README.md). Example:

```bash
bash apps/sanger/deploy/linux/setup.sh --dry-run
sudo bash apps/sanger/deploy/linux/setup.sh
bash apps/inventory/deploy/linux/setup.sh --dry-run
sudo bash apps/inventory/deploy/linux/setup.sh
bash apps/student_portal/deploy/linux/setup.sh --dry-run
sudo bash apps/student_portal/deploy/linux/setup.sh
bash apps/primer_design/deploy/linux/setup.sh --dry-run
sudo bash apps/primer_design/deploy/linux/setup.sh
sudo bash deploy/linux/publish-frontend.sh
sudo bash deploy/linux/install-gateway.sh
```

The Sanger installer builds an isolated API release under `/opt/bmra/apps/sanger/`, creates a dedicated service account, and enables `bmra-sanger.service` at boot. It binds `127.0.0.1:18102`, copies legacy `data/projects/` to `/srv/bmra/data/sanger/projects/` only when the target is empty, verifies checksums, and leaves the source unchanged. Use `--skip-legacy-data` to start with empty storage. Primer Design binds `127.0.0.1:18105` and uses a read-only mount of the local GRCh38 reference. See the [Linux deployment guide](deploy/linux/README.md) for gateway cutover and recovery.

Complete each app's database setup before running its installer. Publish the Hub and enabled app modules with `sudo bash deploy/linux/publish-frontend.sh`. Generate the Nginx server block with `python3 deploy/linux/configure.py render-nginx`; `deploy/linux/install-gateway.sh` installs it after the API services move to loopback. It serves the static Hub and proxies all enabled app API routes. The gateway currently permits only `10.10.20.0/24`; the central config can later add HTTPS and one shared password without changing app code. The publisher and gateway installer require every enabled API to pass readiness first. The portal's public demo uses a separate ingress described in its README.

The current Sanger backend retains a client-IP allowlist but has **no user authentication or project authorization**. Do not use it as a multiuser restricted-data service until verified identity, project permissions, HTTPS, audit, backups and restore testing are in place. Existing `data/raw/` files are tracked in Git; review their classification and repository access before wider distribution. Adding `data/raw/` to `.gitignore` prevents new files from being added accidentally but does not remove tracked files or Git history.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for implementation boundaries, planned decisions and migration work. The original proposed design remains at [`BMRA_ARCHITECTURE.md`](BMRA_ARCHITECTURE.md).
