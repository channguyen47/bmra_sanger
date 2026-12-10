# Sanger Query

Python foundation for a compact, linear DNA sequence editor and reference-centered comparison app.

## Product

1. **Sequence editor:** Open FASTA, ApE/GenBank, ABI base calls, or plain `.seq`; view and edit DNA and its position-based annotations. The ApE reference file is a primary input, including its feature labels and colors.
2. **Alignment:** Select one reference and compare up to three reads. Automatically evaluate forward and reverse-complement orientations. Show only the reference's annotations over the comparison.

The browser UI has an overview page and one module. The editor wraps the annotated sequence to the available width with positions on both sides. Each alignment pair wraps into reference, match, read, feature label, and feature direction tracks. The editor supports same-length base substitutions and new annotations. Imports and edits are saved on the server; insertions/deletions in the editor are not yet supported.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
uvicorn sanger_query.api:app --reload
```

Open `http://127.0.0.1:8000/docs` for the API explorer.

## Intranet hosting

For intranet access, install into a repository-local virtual environment and run:

```bash
python -m venv .venv
.venv/bin/python -m pip install -e .
bash scripts/run-intranet.sh
```

The defaults are in `config/framework.yaml`: bind host, port, allowed client CIDRs, and project storage directory. The default bind host is `0.0.0.0`, and access is limited to localhost and `10.10.20.0/24` by the app middleware. Environment overrides are `SANGER_BIND_HOST` (or `SANGER_LAN_IP`), `SANGER_PORT`, `SANGER_ALLOWED_CIDRS` (or `SANGER_LAN_CIDR` in the launch script), and `SANGER_PROJECTS_DIR`. Do not forward this port from the router; the app has no user authentication or HTTPS.

The browser and API share one origin, so no CORS configuration or separate frontend server is needed. The frontend uses plain HTML, CSS, and JavaScript to avoid a second build toolchain for this small text-focused intranet app.

## API

| Endpoint | Purpose |
| --- | --- |
| `POST /api/records/import` | Import one uploaded file with `project` and `name` form fields. |
| `GET /api/records` | Load saved records. |
| `PUT /api/records` | Save sequence substitutions or features for an imported record. |
| `POST /api/records/features` | Add a feature to a submitted record and return the updated record. |
| `POST /api/align` | Align one to three query sequences against a linear reference. |
| `GET /api/health` | Health check. |

Feature coordinates in the API are **one-based and inclusive**, matching ApE's displayed positions. Alignment rows are pairwise and include both complete sequences, including terminal overhangs. The algorithm finds an affine-gap local core in each orientation, then pairs available flanking bases and pads excess ends. This approximates ApE's published anchor plus affine-gap alignment approach; it is not an exact port of ApE's block heuristic. Reverse orientation is selected by alignment score, with forward chosen on a tie. Query annotations are ignored by the comparison view.

Imports live under `data/projects/{project}/{name}/` by default. Each folder contains `source.{extension}` with the original bytes and `records.json` with the editable sequence and features. The storage location can be absolute or relative to the repository root. Names are limited to letters, numbers, dots, dashes, and underscores. Existing names are rejected to prevent accidental overwrite. `data/projects/` is ignored by Git.

## Tests

```bash
python -m pip install -e '.[test]'
python -m pytest
```

The test extra contains only pytest; the app has no HTTP test-client dependency. Top-level packages are pinned to the versions used to verify this foundation, which keeps pip from searching wide version ranges during installation.
