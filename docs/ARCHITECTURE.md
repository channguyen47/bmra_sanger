# BMRA Research & Genomics Tools Suite — implemented architecture

**Status:** Phase 0 refactor with student portal MVP added 2026-12-15. This document describes code present in the repository. The fuller [proposed blueprint](../BMRA_ARCHITECTURE.md) and [stack illustration](BMRA_BACKEND_STACK.png) remain design inputs; their future services and storage components are not yet deployed.

## Scope and application boundaries

The repository is a modular monorepo. `apps/sanger`, `apps/inventory`, and `apps/student_portal` have functional APIs. The Hub frontend is implemented as a shared shell and module registry. `apps/sequence`, `apps/ngs`, `apps/protocol`, `apps/budget` and `apps/catalog` each have a short responsibility statement and no runtime. The portal source is in this monorepo, while its public demo and ingress deploy separately from the internal Hub.

The student portal owns the `student_portal` schema in `bmra_ws`, an asset directory, and its API. The editor role owns base tables. A separate public role has only `SELECT` on security-barrier views filtered by project and asset publication status. Its public API routes use that role; admin routes use the editor role and require a bearer token. The public ingress example routes only GET project and asset requests. The Hub provides a curator module but does not yet have per-user identity or an audit trail. See [portal API and deployment](../apps/student_portal/README.md).

This differs from the original blueprint's separate public repository and publication database: the user requested one monorepo and one PostgreSQL database. Separate DB roles, schema privileges, filtered views, and a separate public ingress preserve the practical publication boundary. A future public deployment must verify PostgreSQL grants, HTTPS, gateway routing, backups, and the absence of confidential material before exposure.

Sanger currently owns its imported files and editable records. It can import an annotated reference and reads because the pre-refactor UI supports both. A future Sequence Editor will own curated reference records; Sanger will import a copy with provenance instead of reading Sequence's database. No application may import another application's private Python modules or access its database directly.

```text
apps/sanger/
  backend/src/bmra_sanger/
    api/          HTTP handlers
    schemas/      Sanger request, response and legacy JSON record shapes
    services/     import, edit and align use cases
    repositories/ storage interface and existing filesystem adapter
    domain/       reserved for Sanger-specific scientific rules
    config.py     typed settings and config loading
    main.py       FastAPI application factory
  backend/config/ example settings
  backend/tests/  service and legacy-data checks
  frontend/       Sanger-owned screen and browser behavior
packages/
  bmra_bio/       scientific models, parsing, annotations, pairwise alignment
  bmra_core/      shared flat config reader
  bmra_contracts/ versioned artifact reference schema
  bmra_research/  documented placeholder
  bmra_ui/        shared frontend assets and helpers
```

Each implemented package has its own build metadata and tests. `bmra_bio` imports Biopython and Pydantic but neither FastAPI nor Sanger storage. `bmra_core` and `bmra_contracts` contain only code used or justified in this phase. There is no shared backend runtime service or JavaScript framework. Inventory and Student Portal use separate app-owned schemas in the shared PostgreSQL database; Sanger retains filesystem storage. The Hub frontend uses shared static assets from `bmra_ui`.

```mermaid
flowchart LR
    F[Native or external frontend] --> A[Sanger HTTP API]
    A --> S[Sanger service]
    S --> B[bmra_bio]
    S --> R[RecordRepository interface]
    R --> J[Filesystem JSON adapter]
    A --> C[bmra_core config]
    J --> D[(Sanger project files)]
```

The browser calls the API; the API invokes the Sanger service; the service uses scientific functions and a repository interface. `bmra_contracts` defines a versioned artifact reference but no cross-application exchange endpoint exists yet. The repository interface permits a future SQLite adapter without changing HTTP handlers or scientific functions.

## API and frontend

The Sanger API is registered under `/api/sanger/v1/`. The old `/api/...` routes are retained as undocumented aliases for the current UI and existing clients. Versioned endpoints include `/records`, `/records/import`, `/records/features`, `/align`, `/health/live`, `/health/ready` and `/info`. OpenAPI and Swagger UI are at `/api/sanger/v1/openapi.json` and `/api/sanger/v1/docs`. A `/docs` redirect remains for existing users. Application and validation errors use an `error.code` and `error.message` envelope.

The Hub frontend at `apps/hub/frontend` owns the Overview, navigation and shared shell. `configs/framework.yaml` lists enabled app modules and owns the gateway. Each app owns its listener and storage settings in `configs/apps/<id>.yaml`; Inventory owns its PostgreSQL connection identity there. Each app owns a `frontend/module.html` fragment and JavaScript module; Sanger's module calls `/api/sanger/v1`. Shared CSS, branding and API helpers are in `packages/bmra_ui/frontend`. The frontend assembler copies enabled modules into one static release at `/opt/bmra/frontend/current`. Nginx serves that release and proxies app APIs to loopback listeners. Sanger is API-only. Same-origin API paths need no CORS; CORS remains available for explicitly configured independent origins.

The Sanger browser screen, sequence wrapping, annotation tracks, substitutions and pairwise alignment presentation are retained. Shared shell and styles are published with the Hub; app-specific Sanger styles stay in its frontend directory. There is no React build, frontend credential store or shared frontend runtime.

## Current storage and scientific behavior

The filesystem adapter reads and writes the existing `data/projects/<project>/<entry>/source.<extension>` and `records.json` layout. Existing data was not moved or rewritten. The original source file is written on import and not changed by record edits. `records.json` remains a single current-state file with no historical revisions, conflict check or source checksum. The repository interface and service boundary make a future copy-based migration possible; that migration has **not** been performed.

Current model behavior is intentionally compatible with the old API:

- Feature positions are one-based and inclusive in `records.json` and HTTP responses. The target architecture proposes zero-based, half-open internal coordinates; conversion and migration require dedicated tests before changing stored data.
- FASTA, ApE/GenBank, AB1/ABI and `.seq` import paths retain the previous parser behavior. The stored source retains original bytes. Current parsed GenBank features flatten compound/fuzzy locations and retain only selected qualifiers; do not claim lossless annotation round trips.
- AB1 import currently extracts base calls for sequence use. Trace channels, raw qualities and peak mapping are not yet modeled or exposed.
- Pairwise alignment retains the existing local-core scoring, orientation selection, terminal overhang behavior and one-to-three-query limit. Scores and alignment results are not persisted with provenance.
- Same-length substitutions are enforced by the native frontend; the API still accepts its legacy record shape. There is no server-side revision or expected-parent contract yet.

`bmra_contracts.ArtifactReference` defines v1 source application, UUID, optional revision ID and checksum fields. It is a schema for later exchange, not authorization and not an implemented import/export workflow. Stable record/project UUIDs, SQLite metadata, immutable revisions and conflict handling remain planned. Do not fabricate historical actors or edit events when migrating legacy records.

## Configuration and deployment

The root `configs/framework.yaml` holds Hub and gateway settings. Sanger binds `127.0.0.1:18102` using `configs/apps/sanger.yaml`; Inventory uses `configs/apps/inventory.yaml`. The Sanger installer copies its app file into the release. Its unit sets `BMRA_SANGER_CONFIG` to that copy and `SANGER_PROJECTS_DIR` to the deployed storage path.

The proposed first host is Ubuntu/Linux with Nginx, independent systemd services and application-specific Python environments. The [Sanger installer](../apps/sanger/deploy/linux/setup.sh) builds only the Sanger API release, prepares Sanger-owned data, generates its systemd unit from the app config, enables auto-start and checks API readiness. The [Hub publisher](../deploy/linux/publish-frontend.sh) separately publishes the static frontend release. `deploy/linux/configure.py render-nginx` generates the gateway server block from the same config, preserves API prefixes, and applies the configured intranet CIDR allowlist. Optional HTTPS and a shared password apply to all gateway routes together. No host installation has been run from this workspace. The Docker directory is a placeholder. Future apps receive their own ports, dependencies and storage when implemented.

The current one-host design is not highly available. For a future app, add its own backend and native frontend while following these path and ownership conventions; integration begins with versioned file/artifact exchange, then authenticated APIs only for proven workflows. The shared PostgreSQL database does not replace app-owned schemas or Sanger's filesystem storage.

## Security and data governance

The current Sanger API has an IP allowlist and a 5 MB parser limit. It has **no user authentication, project authorization, audit trail, TLS endpoint or tested backup/restore process**. The frontend and API must remain in an approved development environment until those controls are implemented and verified for restricted data. Nginx authentication alone will not replace authorization on each project's records and downloads. A future trusted gateway must supply verified identity in a way direct backend callers cannot forge.

`data/projects/` is Git ignored and still contains the legacy working data. Existing `data/raw/` research files are tracked in Git history; their classification and repository access need review before sharing this repository. The new ignore rule prevents accidental tracking of additional raw files but does not change historical commits. Do not delete or rewrite those files as part of a code refactor.

## Verification and next decisions

The pre-refactor six regression checks passed. After restructuring, the installable packages, repository adapter and HTTP integration tests cover existing imports, annotated ApE reference, substitutions, source immutability, reverse orientation, terminal overhangs, legacy API aliases, versioned routes, frontend assets, CORS and headless startup. Tests use existing read-only fixtures or temporary synthetic project data. The current test command is `.venv/bin/python -m pytest -q` after `bash scripts/setup-dev.sh`.

The next foundation iteration should establish a reviewed baseline of stored data, decide identity and project roles, design stable IDs and immutable revisions, then implement a dry-run and copy-based storage migration with checksum and rollback checks. Only after HTTPS, authorization, audit and verified restore are ready should restricted multiuser deployment proceed. The deeper roadmap and proposed ADR list are in the [original blueprint](../BMRA_ARCHITECTURE.md).
