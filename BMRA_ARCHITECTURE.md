# BMRA Research & Genomics Tools Suite

**Architecture design and implementation blueprint**  
**Status:** Proposed baseline for implementation · **Revision:** 0.1 · **Date:** 2026-12-10  
**Scope:** Six independent internal research applications, internal application hub, shared software libraries, and a separately deployed public student research portal.  
**Audience:** Developers, research leads, server administrators and future maintainers.

> Design principle: independent applications, shared development standards, reusable scientific libraries, and optional integration through versioned interfaces.

## 1. Context and objectives

BMRA's research and genomics proposal targets six internal web applications and one public student research portal. The suite should reduce software setup overhead, improve consistency of scientific workflows and enable individual tools to be maintained and replaced independently. It is research and education software, not a validated clinical diagnostic system, LIMS, hospital record system or procurement approval system.

The original Sanger Query repository provided a working starting point: FastAPI, plain HTML/CSS/JavaScript, Biopython parsing, sequence visualization, annotation editing, same-length substitutions, reference/read pairwise alignment with orientation selection, JSON/file storage and a network allowlist. Phase 0 has since inspected and refactored that source. See [implemented architecture](docs/ARCHITECTURE.md) for current state; this document remains the proposed target design.

### 1.1 Architectural goals

- Independently deploy, restart, upgrade and scale each application.
- Preserve scientific correctness, source integrity, coordinate semantics and reproducibility.
- Reuse tested scientific and infrastructure code without creating mandatory shared runtime services.
- Support future interoperability through artifacts and documented APIs rather than direct database access.
- Provide a consistent browser experience over internal LAN/VPN with appropriate identity and project access controls.
- Keep large sequencing files outside relational databases and browser memory where practical.
- Keep the public portal and demos isolated from restricted internal data and services.
- Keep Phase 0 small enough to deliver incrementally using the current application.

### 1.2 Non-goals

No full NGS processing pipeline, clinical variant interpretation or diagnosis, full LIMS/inventory accounting, enterprise workflow engine, distributed scheduler, Kubernetes cluster, central research database, or public exposure of internal services is required for the initial delivery. Do not implement a feature merely because a future module might need it.

## 2. Architecture at a glance

The suite uses a **monorepo of independently deployable modular applications**. Each app is a modular monolith internally. Shared packages are build-time/install-time dependencies; each app runs its own process and owns its state. Nginx is the common ingress, not a business logic service. The hub provides navigation, not mandatory application orchestration.

```mermaid
flowchart TB
    U[Internal researchers / LAN or VPN] --> G[Nginx / HTTPS / access gate]
    G --> H[Application Hub]
    G --> S[DNA Sequence Editor]
    G --> A[Sanger Editor]
    G --> N[NGS Browser]
    G --> P[Protocol Editor]
    G --> B[Financial Estimator]
    G --> C[Reagent Catalog]
    S --> SD[(Sequence-owned storage)]
    A --> AD[(Sanger-owned storage)]
    N --> ND[(NGS-owned storage)]
    P --> PD[(Protocol-owned storage)]
    B --> BD[(Budget-owned storage)]
    C --> CD[(Catalog-owned storage)]
    L[Versioned shared packages: core / bio / contracts / UI]
    L -. installed dependency .-> S
    L -. installed dependency .-> A
    L -. installed dependency .-> N
    L -. installed dependency .-> P
    L -. installed dependency .-> B
    L -. installed dependency .-> C
    X[Public users] --> Y[Separate public ingress and student portal]
    Y --> Z[(Approved publication assets only)]
```

See the [internal server deployment illustration](BMRA_BACKEND_STACK.png) for the proposed physical deployment. The Mermaid diagram above is logical; it does not imply that each storage box is a different physical disk.

### 2.1 Architecture constraints

| Constraint | Design response |
| --- | --- |
| Small development team | Monorepo; shared tests and conventions; avoid unnecessary runtime dependencies |
| One initial internal host | Nginx and separate systemd services; independently assigned ports and storage roots |
| Scientific data sensitivity | LAN/VPN, TLS, authenticated users, project-level authorization, immutable originals |
| NGS file size | Indexed access, range/region queries, bounded processing, local SSD/NAS |
| Independent releases | Per-app version, dependency set, deploy unit, schema migrations and rollback plan |
| Public student portal | Separate repository, deployment, credentials, network and publication storage |

## 3. Applications and bounded contexts

| ID | Application | Owns | Consumes/exports |
| --- | --- | --- | --- |
| `hub` | Internal Application Hub | Application registry and navigation configuration | Links, health summaries (optional); no scientific records |
| `sequence` | DNA Sequence Editor | DNA records, annotations, plasmid maps, sequence revisions | FASTA/GenBank/ApE; curated sequences |
| `sanger` | Sanger Viewer & Editor | AB1 imports, trace signals, read revisions, trim selections, alignments | AB1/SEQ/FASTA/reference files; curated FASTA and provenance |
| `ngs` | NGS Data Browser | Dataset registry, reference builds, track configuration, saved views | QC outputs/FASTQ, indexed VCF/BAM/CRAM; bounded queries |
| `protocol` | Protocol Editor & Renderer | Structured protocol definitions, versions and rendering outputs | JSON, approved resource references; PDF/Word and requirements |
| `budget` | Research Financial Estimator | Scenarios, assumptions, cost snapshots and calculation results | Protocol requirements and quotation snapshots; spreadsheet/CSV exports |
| `catalog` | Kit & Reagent Catalog | Product identities, packaging, units, suppliers, dated quotations | Catalog/quote import and export |
| `portal` | Public student portal (separate deployment) | Approved student profiles, publications and demo metadata | Reviewed publication assets only |

### 3.1 Genomics scope

- **Sequence:** import/export supported FASTA and GenBank; ApE-compatible import where verified; annotate, reverse complement, translate, basic restriction analysis and sequence maps. Primer design is an extension. Length-changing edits are deferred until explicit feature remapping rules exist.
- **Sanger:** preserve original ABI/AB1 trace data, visualize four channels, quality and called bases; support manual base substitutions, trimming, reference alignment, orientation selection and FASTA export. Distinguish read sequence edits from edits to an annotated reference. Consensus generation or combined multi-read alignment is an optional later feature, not a replacement for current pairwise alignment.
- **NGS:** browse existing results: QC summaries, filtered VCF, indexed BAM/CRAM, coverage and annotation tracks. Treat NGS source files as read-only. Reference assembly and reference file identity are mandatory for coordinate-based queries; CRAM requires the appropriate reference where applicable. No end-to-end variant calling or modification of original BAM/VCF files in initial scope.

### 3.2 Research support scope

- **Protocol:** build on the existing structured protocol editor prototype if available. Maintain schema validation, nested steps, resource requirements, conditional steps, version history and deterministic rendering. Avoid arbitrary executable expressions in protocol content.
- **Catalog:** use stable product IDs, manufacturer codes, packaging, normalized units, quote dates, supplier and currency. Quotations are historical records, not overwritten current prices. This is a reference catalog, not a live stock or procurement approval system.
- **Budget:** calculate required quantities, pack rounding, wastage, sample and reaction counts, totals and cost per sample. Record units, explicit rounding, currency, source quotations, protocol version, formula version and assumptions. Use decimal arithmetic for monetary values. Distinguish consumption cost from actual purchase cost. Report missing prices explicitly, not as zero.

## 4. Repository and packaging

Proposed internal repository name: `bmra-research-suite`. Existing Git history should be preserved; the public portal is not part of this internal repository.

```text
bmra-research-suite/
├── apps/
│   ├── hub/
│   ├── sequence/
│   ├── sanger/
│   ├── ngs/
│   ├── protocol/
│   ├── budget/
│   └── catalog/
├── packages/
│   ├── bmra_core/
│   ├── bmra_bio/
│   ├── bmra_contracts/
│   └── bmra_ui/
├── configs/
│   ├── suite.yaml
│   └── environments/
│       ├── development.yaml
│       └── production.example.yaml
├── infrastructure/
│   ├── nginx/
│   ├── systemd/
│   ├── docker/                  # optional, later
│   └── security/
├── scripts/
│   ├── setup.sh
│   ├── deploy.sh
│   ├── backup.sh
│   ├── restore.sh
│   └── healthcheck.sh
├── tests/
│   ├── integration/
│   ├── contracts/
│   └── fixtures/                # synthetic or authorized fixtures only
├── docs/
│   ├── ARCHITECTURE.md
│   ├── BMRA_BACKEND_STACK.png
│   ├── development.md
│   ├── data_standards.md
│   ├── deployment.md
│   ├── security.md
│   └── decisions/
├── pyproject.toml               # workspace tooling / developer commands
├── .env.example
├── .gitignore
└── README.md
```

Only the Sanger app and actually used packages need to be populated in Phase 0. Other app directories may remain documented plans, not empty scaffolds with fake functionality.

### 4.1 Package boundaries

| Package | Purpose | Dependency rule |
| --- | --- | --- |
| `bmra_core` | Configuration, structured logging, error conventions, identifiers, optional security adapters | No scientific algorithms or app-specific persistence |
| `bmra_bio` | Sequence models, parsers, transformations, pairwise alignment, coordinates and molecular operations | No FastAPI, SQL, UI or app imports |
| `bmra_contracts` | Versioned data exchange schemas, artifact references and compatibility fixtures | Small dependency footprint; no app imports |
| `bmra_ui` | Common CSS tokens, accessible widgets, API client conventions, reusable sequence visualization | No app-specific business rules |

Each Python app/package has its own `pyproject.toml`, explicit dependencies and version. Use an isolated environment and locked dependency resolution per deployed app; install shared packages as pinned wheels or from pinned source revisions. Development may use editable installs; production must not rely on a mutable shared checkout. Release one app without requiring other apps to rebuild. Introduce shared abstractions only once there is a clear use or imminent second consumer.

Proposed eventual `bmra_bio` layout (implement incrementally):

```text
bmra_bio/src/bmra_bio/
├── sequences/       # records, features, parsing, serialization, operations
├── alignment/       # pairwise, orientation, scoring, coordinate maps
├── molecular/       # translation, restriction, primers (when needed)
└── genomic/         # reference IDs and interval conversions
```

### 4.2 Application structure

```text
apps/sanger/
├── src/bmra_sanger/
│   ├── main.py                 # FastAPI application factory / composition root
│   ├── config.py
│   ├── api/                    # routers, HTTP dependencies
│   ├── schemas/                # request/response models
│   ├── domain/                 # app-specific scientific rules and entities
│   ├── services/               # import/edit/align/trim/export use cases
│   ├── repositories/           # interfaces and filesystem/SQLite adapters
│   └── web/                    # static UI and assets initially
├── config/framework.example.yaml
├── migrations/
├── tests/                      # unit, integration, regression, security
├── pyproject.toml
├── README.md
└── CHANGELOG.md
```

Dependency direction: `web → api → services → domain`; services depend on repository interfaces; adapters implement interfaces; the composition root wires dependencies. Domain code and scientific libraries do not know about the web or SQL. API schemas are not automatically persistence schemas. App A must not import app B's private modules or query its database.

## 5. Data architecture and ownership

### 5.1 Storage strategy

Use immutable original files on filesystem storage plus application-owned SQLite metadata initially. Use PostgreSQL per app or separately owned databases/schemas when concurrency, remote workers or operational needs justify migration. Store SQLite databases on a local filesystem, not on an unreliable network share; place large data on SSD/NAS as appropriate. Never put large raw genomic files in SQL. Small structured sequence revisions and protocol JSON can be stored transactionally in SQL or immutable sidecar files as justified.

```text
/opt/bmra/apps/<app>/releases/<release>/   # versioned code and app environment
/opt/bmra/apps/<app>/current              # selected release symlink
/etc/bmra/<app>/framework.yaml            # deployment settings (not secrets)
/etc/bmra/<app>/secrets.env               # restricted, if necessary
/var/lib/bmra/<app>/metadata.sqlite       # application-owned local metadata
/srv/bmra/data/<app>/projects/<uuid>/
    originals/<artifact-uuid>/source.ab1
    derived/<artifact-uuid>/...
    exports/<artifact-uuid>/...
/srv/bmra/references/                     # curated read-only reference files
/var/cache/bmra/<app>/                    # disposable, quota-limited caches
/var/lib/bmra-backup/staging/              # backup staging, not sole backup copy
```

`/srv/bmra/data` may be mounted on SSD/NAS. Keep service-specific ownership and permissions. Use dedicated service accounts, no shared writable data root. References can be shared read-only with controlled versioning. Backups must be copied to an independently protected destination and tested for restore.

### 5.2 Conceptual metadata model

| Entity | Required information (initial design) |
| --- | --- |
| Project | ID, display name, creation time, owner/access association, optional external research project ID |
| Artifact | ID, project ID, type, original filename, managed storage key, SHA-256, byte size, format, created time |
| Sequence/read | ID, source artifact ID, record identity, alphabet, topology if applicable, current revision pointer |
| Revision | ID, parent revision ID, entity ID, operation, parameters, actor if available, timestamp, content/checksum |
| Alignment | ID, reference/read revision IDs, orientation, scoring settings, algorithm version, result location |
| Export | ID, source revision IDs, format, artifact ID, creation time |
| Project access | Project ID, principal ID, role; enforce on every data access |

Use UUIDs as immutable entity identifiers, UTC timestamps, schema versions and explicit foreign keys within each app. Human-friendly names are labels, not paths or primary keys. Cross-app references must identify source app and immutable artifact/revision IDs. Shared project metadata can be introduced later; initially `research_project_id` is an optional external identifier, not a foreign key to a central database.

### 5.3 Data integrity and lifecycle

1. Upload into a bounded staging directory; validate size, format, parsing limits and allowed filename handling. Generate storage keys server-side.
2. Calculate the source checksum; persist original bytes immutably. Never rewrite them when editing a sequence.
3. Create metadata and initial revision; make the record visible only after file and metadata are durable. Filesystem and DB operations are not one atomic transaction: use staged writes, atomic rename on the same filesystem, transaction/status tracking and recovery of orphaned records/files.
4. Save edits as new immutable revisions, using optimistic concurrency (expected parent revision or ETag); return conflict on stale edits, rather than silently overwriting.
5. Record derived results with input revision IDs, reference/build identity, software and parameters; invalidate cache when these change.
6. Export selected revisions with source provenance; retain outputs as governed by project policy.
7. Enforce retention, access-controlled deletion, temporary file cleanup and backup/restore policy. Raw originals may be deleted by authorized lifecycle procedures, not overwritten by edits.

For SQLite enable foreign keys per connection, configure a bounded busy timeout, use transactions and consider WAL on local disk after testing. Use SQLite's backup API or a tested consistent snapshot; copying a live database file alone is not a sufficient backup strategy. For file-backed revisions coordinate consistent DB and file snapshots, or quiesce writes during backup.

## 6. Scientific models and invariants

### 6.1 Core models

| Model | Contract |
| --- | --- |
| `SequenceRecord` | Sequence, alphabet, topology, source record identity, features and metadata |
| `SequenceFeature` | Stable ID, type, strand, location segments, qualifiers, fuzzy/compound location semantics as supported |
| `SequenceRevision` | Immutable state or reconstructable edit, parent and provenance |
| `SangerRead` | Original base calls, edited calls/revisions, original quality and trace associations |
| `Chromatogram` | Four labeled channels, sample indices, original base-to-peak mapping, source tag provenance |
| `AlignmentResult` | Input revision IDs, orientation, alignment representation, scoring, coordinate maps, coverage/identity definitions |
| `GenomicRegion` | Reference assembly or exact reference identity, contig, start, end and coordinate convention |
| `ArtifactReference` | Source app, artifact/revision ID, type, format, checksum, schema version |

### 6.2 Coordinates and editing

Use **zero-based, half-open** internal intervals `[start, end)`, with explicit conversion at format/API/UI boundaries. UI displays biological positions one-based; GenBank and VCF conventions must be converted correctly. For a sequence `ATGCG`, displayed bases 2–4 correspond to internal `[1,4)` and `TGC`. Do not confuse trace sample indices, sequence offsets, alignment columns and reference genome coordinates.

- Linear intervals satisfy `0 ≤ start ≤ end ≤ length`; model circular-origin crossing as multiple segments rather than invalid linear ranges.
- Preserve strand, compound and fuzzy feature information where supported; reject or explicitly warn about unsupported lossy export. Do not assume every feature is a contiguous interval.
- Reverse complement of a linear interval `[s,e)` of length `L` maps to `[L-e,L-s)`; flip strand and preserve compound feature semantics.
- Same-length substitutions preserve coordinates, not necessarily biological validity (e.g. translated CDS changes). For future insertions/deletions, define explicit feature-overlap/remapping policies before implementation.
- Sanger base substitutions preserve raw trace, raw call and raw quality. Mark manual calls as edited; do not imply the old quality is a newly calibrated quality score. Store trimming as selection/mapping to original indices, not destruction of trace samples.
- Alignment must preserve gaps, mismatches, terminal overhangs, orientation and mappings to both original read and reference. Record scoring and tie behavior; report ambiguous orientations rather than silently overstating confidence when appropriate. Define identity and coverage denominators before displaying metrics.
- Never treat GRCh37 and GRCh38 (or different reference sequences) as interchangeable. Record exact reference identity/assembly and contig naming; use explicit validated conversions only.

## 7. HTTP API and integration contracts

### 7.1 Routing conventions

Externally visible routes are `/apps/<app>/` for UI and `/api/<app>/v1/` for APIs. Hub UI is `/`. Define whether Nginx strips or preserves prefixes and test the chosen convention. Proposed implementation: preserve public prefixes at the proxy, register matching app routes/static mounts, and configure docs/OpenAPI URLs explicitly. Do not combine prefix stripping and app prefix mounting. Existing routes may temporarily be aliased for compatibility during migration. UI API calls should use explicit configured same-origin paths, not hardcoded ports.

| App | UI | API prefix | Loopback port |
| --- | --- | --- | --- |
| Hub | `/` | — | static gateway files |
| Sequence | `/apps/sequence/` | `/api/sequence/v1` | 8101 |
| Sanger | `/apps/sanger/` | `/api/sanger/v1` | 18102 |
| Inventory | `/apps/inventory/` | `/api/inventory/v1` | 8103 |
| NGS | `/apps/ngs/` | `/api/ngs/v1` | future assignment |
| Protocol | `/apps/protocol/` | `/api/protocol/v1` | future assignment |
| Budget | `/apps/budget/` | `/api/budget/v1` | future assignment |
| Catalog | `/apps/catalog/` | `/api/catalog/v1` | future assignment |

The internal gateway binds `10.10.20.11:8102`. Future app ports require assignment in `configs/framework.yaml`. Services bind `127.0.0.1`; expose only the gateway on the LAN/VPN-facing interface. Public portal has separate ingress and routing, never a location in this internal gateway.

### 7.2 Sanger API examples

All paths below are relative to `/api/sanger/v1` and illustrative, not existing routes.

| Method | Path | Semantics |
| --- | --- | --- |
| GET | `/health/live`, `/health/ready` | Process liveness and safe readiness (DB/storage checks) |
| GET | `/info` | App ID, version, supported schema/features; no sensitive configuration |
| GET/POST | `/projects` | List authorized projects / create project |
| GET | `/projects/{id}` | Authorized project metadata |
| POST | `/projects/{id}/imports` | Validate and import a source file |
| GET | `/reads/{id}` | Read metadata and selected/current revision |
| GET | `/reads/{id}/chromatogram` | Bounded trace window and peak mapping |
| GET | `/reads/{id}/quality` | Quality values with original-call provenance |
| GET/POST | `/reads/{id}/revisions` | List revisions / create edit or trim with expected parent |
| POST | `/alignments` | Align explicitly identified reference/read revisions |
| GET | `/alignments/{id}` | Alignment status/result |
| POST | `/exports` | Create export of identified revisions |
| GET | `/exports/{id}/download` | Authorized file download |

Use Pydantic request/response schemas and OpenAPI. Resource creation returns IDs; list endpoints use pagination. Return structured errors (code, safe message, request ID, optional field details). Use standard HTTP status semantics, including 401, 403 or policy-consistent 404, 409, 413 and 422. Keep user-facing error messages free of filesystem paths and raw genetic data. Document API version compatibility and deprecation; do not conflate API major version, release version, data schema version and record revision.

### 7.3 Integration strategy

- Level 1 (now): import/export standard files and versioned JSON/CSV sidecars. Applications run without any peer application.
- Level 2 (later): explicit authenticated API adapters for proven workflows. Apply timeouts, bounded retries and idempotency to safe operations; never reuse user-supplied unrestricted URLs for backend fetching.
- Level 3 (later): workflow automation only once use cases and failure semantics are established. No event bus or orchestration service in Phase 0.

Example artifact manifest (a proposed v1 contract; UUIDs and digest are illustrative):

```json
{
  "schema_version": "1.0",
  "artifact_id": "84ae4b5b-4afe-453e-a1f2-6a822b453423",
  "artifact_type": "dna_sequence",
  "source_application": "sanger",
  "source_revision_id": "f02bc573-486d-4c73-81bc-0a0d91f7094a",
  "source_project_id": "726435e5-c449-476c-b3d2-22d63485979e",
  "format": "fasta",
  "filename": "sample_001.fasta",
  "sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "metadata": {"length": 742, "orientation": "forward", "manually_edited": true}
}
```

Validate manifests against a schema and verify checksums. The receiver must authenticate and authorize the operation, generate its own IDs/storage keys, and create an owned copy with source provenance. Never trust a manifest as authorization or a filesystem path. Do not include sensitive subject identifiers unless specifically authorized.

**Genomics workflow:** Sequence exports a reference → Sanger imports it, aligns and curates reads → Sequence imports a curated FASTA if desired. **Research workflow:** Protocol exports resource requirements → Catalog supplies products and dated quotes → Budget creates a calculation snapshot. Protocol and Catalog remain independently usable; Budget must retain input assumptions and quote snapshots even if external records subsequently change.

## 8. Frontend architecture

Preserve the existing static HTML/CSS/JavaScript Sanger UI during Phase 0. Standardize CSS design tokens, application navigation, file import, error handling, keyboard access, coordinate labels and common API client behavior. Extract sequence wrapping/annotation rendering only after behavior is covered by tests. Adopt TypeScript and a component framework such as React incrementally when the complexity justifies a build system; do not rewrite the working UI solely for consistency.

Use DOM/text rendering for wrapped sequence views, Canvas for dense chromatogram data and SVG for compact maps or annotations when appropriate. NGS should evaluate an existing licensed genomic viewer such as IGV.js and its authenticated data access requirements before implementing a custom renderer. Use bounded requests and virtualized rendering; avoid sending entire BAM/CRAM or huge VCF files as JSON. Restrict range requests and signed/authorized file access to project-owned data.

Common components: `AppHeader`, `ProjectBrowser`, `FileImporter`, `SequenceViewer`, `CoordinateRuler`, `AnnotationTrack`, `DataTable`, `ErrorNotice` and API client. Each app can ship its own compatible UI bundle. No common frontend runtime or mandatory central SPA is required.

## 9. Internal server deployment

![Proposed internal backend deployment stack](BMRA_BACKEND_STACK.png)

### 9.1 Initial runtime stack

| Layer | Initial selection | Notes |
| --- | --- | --- |
| Network | Existing LAN/VPN, firewall | Only approved internal networks access HTTPS |
| OS | Ubuntu Server | Managed OS packages, updates and time synchronization |
| Ingress | Nginx | TLS termination, route forwarding, request limits, access gate |
| Identity | Authenticated gateway/identity adapter + app project authorization | Select institutional OIDC or equivalent verified identity mechanism before restricted use |
| Runtime | Python, isolated virtual environment per app | Pin a supported interpreter after dependency validation; no system Python replacement |
| HTTP application | Uvicorn + FastAPI | One independently managed process/service per app initially |
| Scientific libraries | Biopython and `bmra_bio`; NGS-specific adapters later | Pin dependencies and record computational versions |
| Service supervision | systemd | Per-service account, restart policy, resource limits, journald |
| Metadata | Per-app SQLite on local disk | PostgreSQL optional migration; no central database requirement |
| Files | Local SSD and/or internal NAS | Per-app ownership, immutable sources, bounded scratch space |
| Operations | Shell scripts, backups, health checks | Explicit release, recovery and monitoring procedures |

Use systemd + venv for the initial host, since it minimizes operational overhead and matches the existing Python application. Docker Compose is an alternative deployment profile, not a second required supervisor for the same service. If containers are used, bind app ports to loopback or keep them on a private container network; enforce equivalent storage ownership and resource restrictions.

### 9.2 Example service unit (illustrative; adapt after inspecting the actual app)

```ini
[Unit]
Description=BMRA Sanger Editor
After=network.target

[Service]
Type=simple
User=bmra-sanger
Group=bmra-sanger
WorkingDirectory=/opt/bmra/apps/sanger/current
EnvironmentFile=-/etc/bmra/sanger/secrets.env
Environment=BMRA_CONFIG=/etc/bmra/sanger/framework.yaml
ExecStart=/opt/bmra/apps/sanger/current/backend/.venv/bin/uvicorn bmra_sanger.main:app --host 127.0.0.1 --port 18102
Restart=on-failure
RestartSec=3
UMask=0027
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/bmra/sanger /srv/bmra/data/sanger /var/cache/bmra/sanger

[Install]
WantedBy=multi-user.target
```

Create paths and service account first. The import target and config variable are proposed contracts, not verified against the existing repo. Test sandboxing and scientific dependencies before enabling the production unit. Add service-specific `MemoryMax`, `CPUQuota`, `TasksMax` and open-file limits after measuring load; keep capacity available for Nginx and other apps. Place long tasks in bounded workers only when justified. CPU-heavy alignments should not block the async HTTP event loop; use bounded execution and explicit input limits.

### 9.3 Proxy routing example (prefix-preserving fragment)

```nginx
# The gateway serves / and /apps/<id>/ from its static Hub release.
# Apply verified gateway authentication and network policy to all locations.
location /api/sanger/v1/ {
    proxy_pass http://127.0.0.1:18102;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For $remote_addr;
}
location /api/inventory/v1/ {
    proxy_pass http://127.0.0.1:8103;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For $remote_addr;
}
```

The above assumes a single directly facing trusted gateway, matching application routes and trusted proxy-header processing only from the gateway. Set the real TLS certificate/trust chain, authentication, upstream timeouts and route-specific body limits before deployment. Strip or overwrite identity headers supplied by clients; trust only those generated by the authenticated gateway. If other proxies are present, establish a specific trusted proxy chain. Expose gateway port 8102 on the intranet and keep backend ports on loopback. The example is deliberately not a complete production security configuration.

### 9.4 Configuration

Use typed config validation at startup. The proposed precedence is defaults < YAML < environment overrides < explicit command-line flags, with secrets supplied only via restricted environment files or an approved secret store. Fail startup for missing required settings. Do not commit secrets, production paths containing confidential identifiers, raw data or private certificates. Keep dev/test/prod configurations separate. Typical keys:

```yaml
app:
  id: sanger
  environment: production
  api_prefix: /api/sanger/v1
  web_prefix: /apps/sanger
server:
  host: 127.0.0.1
  port: 18102
storage:
  metadata_path: /var/lib/bmra/sanger/metadata.sqlite
  data_root: /srv/bmra/data/sanger
  cache_root: /var/cache/bmra/sanger
security:
  require_authentication: true
  # identity provider and project access policy must be explicitly configured
```

Set input limits, worker limits and timeouts in deployment settings; do not infer production-safe thresholds without workload tests. A synthetic-data-only development profile can disable authentication explicitly but must be restricted to an isolated development environment.

## 10. Security and governance

Network allowlisting supplements identity checks; it does not replace them. Before restricted data or routine multiuser use, implement and test the following:

| Control | Requirement |
| --- | --- |
| Transport | HTTPS with a certificate trusted by authorized clients; restrict gateway to LAN/VPN |
| Authentication | Verified institutional identity or approved local authentication; no anonymous access to research data |
| Authorization | Per-project viewer/editor/admin grants, least privilege, authorization on every record, export and download |
| Service isolation | Unprivileged separate OS users, explicit writable paths, no shared service credentials, no direct external app ports |
| Uploads | Size and parse bounds, safe server-generated names, no path traversal, no executable uploads, no unrestricted remote fetches |
| Browser | Escape annotations/filenames; sanitize protocol rendering; use CSP as practical; CSRF protection for cookie-authenticated writes; restrictive CORS |
| Auditing | Record actor, operation, project/record IDs, timestamp, request ID and outcome; avoid raw sequence and identifiable subject data in logs |
| Data governance | Pseudonymous sample IDs, explicit retention and export policy, authorized access and deletion; institute-specific review |
| Backups | Protected off-host copies, consistent DB and file snapshots, access controls and verified restoration |
| Public boundary | Separate network/host or isolated environment, credentials and storage; only reviewed exports cross the boundary |

Do not trust source IP alone for user identity or project membership. Establish a documented trust relationship between proxy and application. Apps must reject missing or invalid identity information for protected operations. Keep public demos unconnected to internal databases, file shares, credentials and APIs. Public asset promotion should be an explicit reviewed export, not live synchronization.

## 11. Operations, reliability and release management

### 11.1 Operational requirements

- Version each app and its scientific dependencies. Keep deployable releases and dependency locks; log version at startup.
- Provide `/health/live` and `/health/ready`, plus safe version metadata. Readiness verifies required local storage/config, not optional peer services. Do not disclose sensitive diagnostics.
- Use structured application logs with request IDs; log latency/status, resource failures and audit events. Rotate logs and alert on repeated failures, storage exhaustion and backup failures.
- Maintain per-app upload, cache and temp quotas; reject requests when safe capacity is unavailable. NGS may need a distinct SSD/NAS mount and memory budget.
- Define backup retention, recovery point objective and recovery time objective with research owners. Test restore to a nonproduction location. A local backup alone does not protect from host failure.
- Document host dependencies, update procedure, certificate renewal, incident response, service restart and data recovery. A single host and gateway remain failure domains; this initial architecture is not high availability.

### 11.2 Deployment sequence

1. Build a pinned release, run unit/integration/security tests and generate package metadata.
2. Stage the release and environment in `/opt/bmra/apps/<app>/releases/<version>/` without modifying the running release.
3. Verify config and permissions; create a consistent backup before any data migration.
4. Apply schema migrations under controlled conditions, switching the release symlink only after preflight checks.
5. Restart only the targeted app; verify readiness and authenticated smoke tests through Nginx.
6. Record release and migration state. Roll back code only if the schema remains compatible; otherwise follow the tested database restore or forward-fix plan.

Use scripts for repeatability; production changes should not rely on developer shell state. Prefer CI checks on each app/package change, with shared package changes testing their consumers. No auto-deployment of unreviewed changes to valuable research data.

## 12. Testing and scientific acceptance

| Scope | Minimum acceptance examples |
| --- | --- |
| Existing Sanger regression | All supported imports, wrapped sequence display, annotations, substitutions, forward/reverse alignments, terminal overhangs and save/reload remain correct |
| Scientific unit tests | IUPAC cases; reverse complement; coordinate boundaries; compound features; gaps and ambiguity; AB1 trace/channel/peak mapping; trim and raw-quality provenance |
| Data and API integration | Upload → read → edit → revision → alignment → export; concurrent edits return conflict; source checksums unchanged |
| Format round trips | FASTA and supported GenBank annotations; documented unsupported/lossy fields; AB1 source remains immutable |
| Authorization/security | Cross-project reads/downloads denied; malicious paths, excessive payloads and unauthenticated direct requests rejected; safe HTML rendering |
| Deployment | Nginx paths, static assets, docs, auth and API function; restart one service without disrupting others; verify no LAN access to backend ports |
| Recovery | Restore DB plus originals and revisions; verify checksums and reopen sample projects |
| Research tools | Protocol renders known cases; catalog preserves dated prices; budget agrees with independently calculated 24/48/96-sample scenarios |
| NGS | Known indexed datasets return expected regions, coverage and variant filters with correct reference build |
| Public portal | Approved profiles/demos accessible; negative tests confirm no route or credentials to restricted services |

Use synthetic or explicitly authorized fixtures; include AB1 with known trace/base mapping, a GenBank record with compound/reverse features and alignments with known orientation and gaps. Do not use identifiable research samples in source control or CI. Split current tests into focused modules only while keeping a clear regression baseline. Document expected results and validation methods for formal proposal acceptance. No clinical diagnostic performance claim follows from passing functional tests.

## 13. Migration from Sanger Query — Phase 0

### 13.1 Baseline inventory and protection

- Inspect `git status`, diffs, tracked/untracked files, dependencies, configuration and existing test command. Ensure research data and credentials are excluded. Preserve reviewed current changes in a baseline commit or equivalent reviewed snapshot; do not reset or overwrite uncommitted work.
- Inspect all current routes and data models, actual storage semantics, frontend requests and AB1 parsing behavior. Capture representative screenshots and golden scientific fixtures. Record baseline test results and known limitations before moving code.

### 13.2 Mapping current components

| Existing location | Intended destination / action |
| --- | --- |
| `src/sanger_query/api.py` | Sanger app composition root and routers; move workflow logic into services |
| `models.py` | Separate scientific models, Sanger domain models, HTTP schemas and exchange contracts |
| `sequence_io.py` | General FASTA/GenBank parsing in `bmra_bio`; AB1-specific trace/read mapping in Sanger domain/adapters |
| `alignment.py` | Extract reusable pairwise/orientation logic into `bmra_bio` with unchanged scoring and regression tests |
| `storage.py` | Sanger repository adapters; preserve legacy reader until migration is verified |
| `web/` | Move unchanged first; fix route mounting; extract only proven reusable UI assets later |
| `config/framework.yaml` | Validate app config and provide example; move production data path outside Git |
| `tests/test_foundation.py` | Preserve tests, then split into unit/integration/regression categories |

### 13.3 Ordered migration work

| Step | Work | Exit criterion |
| --- | --- | --- |
| 0 | Protect working tree; baseline test/route/data inventory | Reviewed baseline and documented known failures |
| 1 | Add architecture docs and decision records; introduce workspace and Sanger package | Existing app starts and tests run from new structure |
| 2 | Extract pure scientific functions and typed models | No change in existing scoring, overhangs or annotations |
| 3 | Split API/service/repository boundaries, retaining old persistence adapter | Existing UI and API smoke tests pass |
| 4 | Add UUIDs, immutable originals, SQLite metadata and revision contracts | Tested copy-based migration, no lost data, conflict protection |
| 5 | Add versioned API routes and minimal Nginx/systemd deployment templates | Synthetic-data smoke test through gateway; no direct app exposure |
| 6 | Add authentication/authorization and operational controls before restricted use | Negative access tests, backup/restore, reviewed deployment |

Legacy storage migration should scan `data/projects/{project}/{name}/`, validate each source and `records.json`, copy immutable originals, assign stable IDs, record old-to-new mapping, compare source checksums and reconstructed sequence/annotation content, and report malformed or unsupported records without destructive changes. Use a dry-run and migration journal; preserve the original directory until verification and rollback testing. Do not invent historical authorship or edit events that were not recorded; mark the imported legacy state and unknown provenance explicitly.

Phase 0 should not change the current substitution-only limitation or pairwise display merely to introduce a new architecture. Full chromatograms, trimming and export are functional Phase 1 tasks, except that the revision/provenance model must anticipate them. Avoid splitting the UI into a DNA application until the shared scientific and visualization boundaries are tested.

## 14. Roadmap

| Phase | Scope | Deliverable |
| --- | --- | --- |
| 0 | Foundations and non-destructive Sanger refactor | Monorepo, reusable scientific core, versioned routes, repository adapters, safe storage, regression suite |
| 1 | Sanger Editor | Four-channel trace, raw quality, edits, trim, alignment/trace synchronization, FASTA exports |
| 2 | DNA Sequence Editor | Reused sequence parsing/visualization, annotations, maps, molecular tools, FASTA/GenBank exports |
| 3 | Research support tools | Protocol prototype adapted, catalog/quote history, budget snapshots and documented file exchange |
| 4 | NGS Browser | QC, indexed variants and genomic tracks, exact reference identity and bounded requests |
| 5 | Optional integration and public portal | Authenticated API adapters where useful, complete hub, separate approved public demos |

This is a technical dependency order, not a replacement for the proposal's formal 12-month schedule. The written proposal places the three research-support prototypes by month 5, DNA/Sanger by month 8, and NGS/portal by months 9–10; develop research support in parallel or reprioritize to meet those milestones. The presentation proposes months 11–12 for integration, testing and handover; confirm this milestone with the team because the written proposal repeats the preparation task at month 12.

## 15. Architecture decision records (ADRs)

Record decisions as short Markdown files with context, options, decision, consequences and status. Proposed initial records:

| ADR | Decision | Status |
| --- | --- | --- |
| 001 | Monorepo for internal applications; independently released services | Proposed |
| 002 | Shared libraries, no mandatory central runtime service | Proposed |
| 003 | Application-owned SQLite + files; PostgreSQL on demonstrated need | Proposed |
| 004 | Immutable originals, revision provenance and stable UUIDs | Proposed |
| 005 | Zero-based half-open internal coordinates and explicit reference identities | Proposed |
| 006 | Versioned artifact exchange before direct API integration | Proposed |
| 007 | systemd + isolated Python environments behind Nginx initially | Proposed |
| 008 | Public portal separated from internal deployment | Proposal-aligned |
| 009 | Preserve current frontend during architectural migration | Proposed |
| 010 | Verified identity at ingress; project authorization within apps | Proposed |

## 16. Definition of done for the first architectural release

- [ ] Reviewed baseline preserves existing working tree and known behavior.
- [ ] Sanger starts independently with pinned dependencies and documented configuration.
- [ ] Scientific functions are callable without FastAPI or persistence dependencies.
- [ ] Existing UI works through documented versioned routes, including static assets.
- [ ] File originals and revision history have verified integrity and legacy data migration is non-destructive.
- [ ] Unit, integration and scientific regression tests pass; no new unexplained failures.
- [ ] Synthetic-data deployment works behind Nginx, backend bound only to loopback.
- [ ] Restricted-data deployment remains blocked until identity, project permissions, HTTPS, audit, backup and restore checks are complete.
- [ ] Architecture decisions, installation, testing and rollback procedures are documented.
- [ ] New app can be added without modifying the internal domain logic or storage of existing apps.

## 17. Decisions to confirm before production

1. Available server hardware, OS/interpreter, existing listeners, VPN/firewall policy and internal DNS/TLS certificate approach.
2. Actual Sanger source code, Git state, existing tests and data volume; whether legacy data includes restricted samples.
3. Institutional identity provider or approved local authentication method; project role definitions and data classification/retention rules.
4. Local SSD versus NAS allocation, off-host backup destination and recovery requirements.
5. Which application-specific features are mandatory versus extensions; whether primer design and consensus generation are in the acceptance scope.
6. Formal milestone sequencing and available development personnel.

No production configuration or code in this document has been tested on the BMRA server. The port numbers, paths, service names, API shapes, monorepo and initial database decisions are recommended design defaults, not facts about the current machine. Validate them before deploying. All examples are illustrative and need adaptation to the implementation.

## 18. Source basis

- BMRA written proposal, *Bộ công cụ tin sinh hỗ trợ nghiên cứu và phân tích di truyền BMRA* (2026), §§2.2.2–2.2.6, 3.1–3.4 and research plan: application scope, independent deployment, storage and access control, public separation and acceptance targets.
- BMRA proposal presentation, *Bộ công cụ tin sinh hỗ trợ nghiên cứu và phân tích di truyền* (2026), slides on architecture, data handling, milestones and validation: six internal tools, navigation hub concept, separate public deployment and proposed final integration stage.
- Sanger Query repository source tree, inspected during Phase 0 (2026-12-10): implementation baseline and limitations. Current implementation is recorded in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
- All detailed engineering conventions beyond the proposal are proposed implementation design decisions, not claims of existing implementation.
