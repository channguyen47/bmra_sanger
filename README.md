# Sanger Query

Python foundation for a compact, linear DNA sequence editor and reference-centered comparison app.

## Product

1. **Sequence editor:** Open FASTA, ApE/GenBank, ABI base calls, or plain `.seq`; view and edit DNA and its position-based annotations. The ApE reference file is a primary input, including its feature labels and colors.
2. **Alignment:** Select one reference and compare up to three reads. Automatically evaluate forward and reverse-complement orientations. Show only the reference's annotations over the comparison.

The browser UI has an overview page and one module. The editor imports records, shows reference annotations, allows new annotations and same-length base substitutions, and calls the alignment API. Records and edits remain in the browser session; there is no database or export yet. Insertions/deletions in the editor and a synchronized multi-row alignment display remain future work.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
uvicorn sanger_query.api:app --reload
```

Open `http://127.0.0.1:8000/docs` for the API explorer.

## Intranet hosting

This machine currently has LAN address `10.10.20.11/24`. For intranet access, install into a repository-local virtual environment and run:

```bash
python -m venv .venv
.venv/bin/python -m pip install -e .
bash scripts/run-intranet.sh
```

Open `http://10.10.20.11:8000/` from a machine on `10.10.20.0/24`. The launch script binds only to `10.10.20.11` and sets an app-level allowlist for localhost and `10.10.20.0/24`. Set `SANGER_LAN_IP`, `SANGER_LAN_CIDR`, or `SANGER_PORT` before launching if the LAN changes. Do not forward this port from the router; the app currently has no user authentication or HTTPS. A host firewall rule for the same subnet should be added by the network administrator before wider departmental use.

The browser and API share one origin, so no CORS configuration or separate frontend server is needed. The frontend uses plain HTML, CSS, and JavaScript to avoid a second build toolchain for this small text-focused intranet app.

## API

| Endpoint | Purpose |
| --- | --- |
| `POST /api/records/import` | Parse one uploaded `.ape`, `.gb`, `.gbk`, FASTA, `.ab1`, or plain `.seq` file. |
| `POST /api/records/features` | Add a feature to a submitted record and return the updated record. |
| `POST /api/align` | Align one to three query sequences against a linear reference. |
| `GET /api/health` | Health check. |

Feature coordinates in the API are **one-based and inclusive**, matching ApE's displayed positions. Alignment rows are pairwise and report their span on the reference; the browser view will later merge them into shared columns. Reverse orientation is selected by alignment score, with forward chosen on a tie. Query annotations are ignored by the comparison view.

Raw example files under `data/raw/` and `data/reference/` remain local and are ignored by Git. No uploaded data is persisted by the API.

## Tests

```bash
python -m pip install -e '.[test]'
python -m pytest
```

The test extra contains only pytest; the app has no HTTP test-client dependency. Top-level packages are pinned to the versions used to verify this foundation, which keeps pip from searching wide version ranges during installation.
