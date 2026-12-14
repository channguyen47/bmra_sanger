# Inventory Browser

The Inventory Browser has four spreadsheet editor modules, a PostgreSQL row
store, and a versioned API. The original workbooks in `../../rss/inventory_browser/`
remain unchanged. See [ARCHITECTURE.md](ARCHITECTURE.md) for the data model and
future work.

## Initialize PostgreSQL

Run these commands once in the main shell on the PostgreSQL host, from the
repository root. They require host administrator access and prompt for role
passwords:

```bash
sudo -u postgres createuser --login --pwprompt bmra_ws
sudo -u postgres createdb --owner=bmra_ws bmra_inventory
sudo -u postgres createuser --login --pwprompt bmra_inventory_app
```

Use the owner role for migrations and seed imports, and the app role for the
running API. Store credentials in `~/.pgpass` (mode `0600`), a secure service
environment file, or a secret manager. Do not put passwords in this repository.

Apply the schema as the owner:

```bash
psql -X -v ON_ERROR_STOP=1 -h 127.0.0.1 -U bmra_ws \
  -d bmra_inventory -f apps/inventory/backend/migrations/001_editor_rows.sql
```

Grant only the privileges needed by the current API:

```bash
psql -X -v ON_ERROR_STOP=1 -h 127.0.0.1 -U bmra_ws \
  -d bmra_inventory <<'SQL'
GRANT CONNECT ON DATABASE bmra_inventory TO bmra_inventory_app;
GRANT USAGE ON SCHEMA inventory TO bmra_inventory_app;
GRANT SELECT, INSERT, UPDATE ON inventory.editor_rows TO bmra_inventory_app;
GRANT USAGE, SELECT ON SEQUENCE inventory.editor_rows_id_seq TO bmra_inventory_app;
SQL
```

## Preview and import the seeds

The importer uses Python's standard library and `psql`. Preview the four
workbooks, row counts, checksums, and generated SQL without connecting:

```bash
PYTHONPATH=apps/inventory/backend/src python -m bmra_inventory.seed \
  --sql-output /tmp/bmra-inventory-seed.sql
```

Import as the owner role. One transaction covers all four workbooks. Repeating
an import of unchanged files is safe and does not overwrite API edits. A changed
workbook is rejected for review.

```bash
PGHOST=127.0.0.1 PGPORT=5432 PGUSER=bmra_ws \
PGDATABASE=bmra_inventory PYTHONPATH=apps/inventory/backend/src \
python -m bmra_inventory.seed --apply
```

Verify the records:

```bash
psql -X -h 127.0.0.1 -U bmra_ws -d bmra_inventory \
  -c 'SELECT module, count(*) FROM inventory.editor_rows GROUP BY module ORDER BY module' \
  -c 'SELECT module, source_file, row_count FROM inventory.seed_imports ORDER BY module'
```

The current seeds produce 524 canonical items, 90 consumables, 62 kits, and
59 equipment rows: **735 total**. The importer strips whitespace from headers
and preserves cells beyond declared columns as `_extra_<column>`. An undated
priced row does not become received stock.

## Run the API

Install the backend package and supply a connection URL for the limited app
role in a service environment file or local shell environment:

```bash
python -m pip install -e apps/inventory/backend
export BMRA_INVENTORY_DATABASE_URL='postgresql://bmra_inventory_app:<password>@127.0.0.1:5432/bmra_inventory'
uvicorn bmra_inventory.main:app --host 127.0.0.1 --port 8103
```

Replace the password placeholder locally and never commit it. Liveness is at
`/api/inventory/v1/health/live`, database readiness at
`/api/inventory/v1/health/ready`, and OpenAPI documentation at
`/api/inventory/v1/docs`. The Hub expects a same-origin `/api/inventory/v1`
gateway route; configure an authenticated proxy before exposing the editor
beyond localhost. A dedicated service installer is still pending.

## Verified migration test

The schema and importer ran against an isolated PostgreSQL 18 test cluster.
The first import loaded all 735 rows and four checksum records. A second import
left counts unchanged. After editing a row, a third import preserved its edit
and revision. The host cluster was not changed during this test.
