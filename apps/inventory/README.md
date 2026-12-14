# Inventory Browser

The Inventory Browser has four spreadsheet editor modules, a PostgreSQL row
store, and a versioned API. The original workbooks in `../../rss/inventory_browser/`
remain unchanged. See [ARCHITECTURE.md](ARCHITECTURE.md) for the data model and
future work.

## Create the Inventory schema and tables

First complete the shared PostgreSQL setup in the [root README](../../README.md#shared-postgresql-workspace).
The `bmra_ws` role and `bmra_ws` database are shared across the suite. Run the
following commands from the repository root as `bmra_ws`; the migration creates
the app-owned `inventory` schema, `editor_rows` table, index, and `seed_imports`
table:

```bash
psql -X -v ON_ERROR_STOP=1 -h 127.0.0.1 -U bmra_ws \
  -d bmra_ws -f apps/inventory/backend/migrations/001_editor_rows.sql
```

## Preview and import the seeds

The importer uses Python's standard library and `psql`. Preview the four
workbooks, row counts, checksums, and generated SQL without connecting:

```bash
PYTHONPATH=apps/inventory/backend/src python -m bmra_inventory.seed \
  --sql-output /tmp/bmra-inventory-seed.sql
```

Import as the shared role. One transaction covers all four workbooks. Repeating
an import of unchanged files is safe and does not overwrite API edits. A changed
workbook is rejected for review.

```bash
PGHOST=127.0.0.1 PGPORT=5432 PGUSER=bmra_ws \
PGDATABASE=bmra_ws PYTHONPATH=apps/inventory/backend/src \
python -m bmra_inventory.seed --apply
```

Verify the records:

```bash
psql -X -h 127.0.0.1 -U bmra_ws -d bmra_ws \
  -c 'SELECT module, count(*) FROM inventory.editor_rows GROUP BY module ORDER BY module' \
  -c 'SELECT module, source_file, row_count FROM inventory.seed_imports ORDER BY module'
```

The current seeds produce 524 canonical items, 90 consumables, 62 kits, and
59 equipment rows: **735 total**. The importer strips whitespace from headers
and preserves cells beyond declared columns as `_extra_<column>`. An undated
priced row does not become received stock.

## Run the API

Install the backend package. The API reads the PostgreSQL host, port, user,
and database from `configs/framework.yaml` in a source checkout. Provide the
password through PostgreSQL's password file or a service-owned environment
file; `BMRA_INVENTORY_DATABASE_URL` remains an optional override.

```bash
python -m pip install -e packages/bmra_core -e apps/inventory/backend
bash scripts/run-inventory.sh
```

Never commit the database password. Liveness is at
`/api/inventory/v1/health/live`, database readiness at
`/api/inventory/v1/health/ready`, and OpenAPI documentation at
`/api/inventory/v1/docs`. The generated gateway includes the same-origin
`/api/inventory/v1/` route, but the Inventory API still needs its own running
service and database credentials. A dedicated service installer is pending.

## Verified migration test

The schema and importer ran against an isolated PostgreSQL 18 test cluster.
The first import loaded all 735 rows and four checksum records. A second import
left counts unchanged. After editing a row, a third import preserved its edit
and revision. The host cluster was not changed during this test.
