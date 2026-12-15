# Inventory Browser architecture

## Goal and immediate plan

Inventory Browser is an app-owned module in the BMRA Hub. Its left menu selects
one of four editor modules: Canonical items, Consumables, Kits, and Equipment.
The right panel is a scrollable spreadsheet grid. Users search, edit cells,
add rows, save a row, and export the current table. All data operations use
`/api/inventory/v1`; browser code never connects to PostgreSQL or reads an
Excel file directly.

This first framework supplies the Hub module, the grid, a dedicated `api/`
package, API routes, a PostgreSQL row-store adapter, the initial schema, and
an idempotent XLSX seed importer. It deliberately starts with a generic JSONB
row representation so the four source sheets can be inspected and edited
without prematurely treating every priced row as stock. Host database
provisioning and live seed import are the next step.

## Boundaries

```text
apps/inventory/
  frontend/                 Hub module and spreadsheet UI
  backend/src/bmra_inventory/
    api/                     Versioned HTTP operations; future endpoints go here
    repository.py            PostgreSQL access
    main.py                  FastAPI entry point
  backend/migrations/       Versioned DDL
  backend/config/           App metadata and listener defaults
rss/inventory_browser/      Original Excel seeds; never edited by the API
```

The Inventory API owns the `inventory` schema in the shared `bmra_ws` database.
The shared `bmra_ws` login is used by this app and future database-backed apps.
Protocol and budget apps will use versioned Inventory API contracts rather than
querying its tables. The current Hub
deployment builder supports this frontend module and the generated gateway
includes its API route. The dedicated Inventory service installer lives in `deploy/linux/setup.sh`.

## Current data contract

| Editor module | Seed workbook and sheet | API path segment |
| --- | --- | --- |
| Canonical items | `DSM_VT_TB.xlsx` / `Canonical_Items` | `canonical-items` |
| Consumables | `DSSP_VT.xlsx` / `Sheet1` | `consumables` |
| Kits | `DSSP_KIT.xlsx` / `Sheet1` | `kits` |
| Equipment | `DSSP_TB.xlsx` / `Unique_Equipment` | `equipment` |

`inventory.editor_rows` stores module, source row, original field/value object,
stable database ID, revision, and timestamps. The schema permits incomplete
rows so import issues remain visible. A `PUT` requires the last read revision;
conflicts return HTTP 409. Search currently matches JSONB text, including
field names, and pages by database ID. CSV and JSON exports are API responses.
There is no deletion route in the first cut.

The current API routes are:

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/api/inventory/v1/health/live` | Process liveness |
| GET | `/api/inventory/v1/health/ready` | Database and schema readiness |
| GET | `/api/inventory/v1/tables` | Editor module metadata and columns |
| GET | `/api/inventory/v1/tables/{table}/rows?q=&limit=&offset=` | Search and page |
| GET | `/api/inventory/v1/tables/{table}/rows/{id}` | Fetch one row |
| POST | `/api/inventory/v1/tables/{table}/rows` | Add a row |
| PUT | `/api/inventory/v1/tables/{table}/rows/{id}` | Replace row data with revision check |
| PUT | `/api/inventory/v1/tables/{table}/rows` | Atomically replace multiple rows with revision checks |
| DELETE | `/api/inventory/v1/tables/{table}/rows/{id}` | Delete one row with revision check |
| GET | `/api/inventory/v1/tables/{table}/export?format=csv|json&q=` | Extract rows |

The database connection uses the root framework settings and a password
provided outside source control. `BMRA_INVENTORY_DATABASE_URL` is an optional
override. Until the database and schema are available, table operations
return HTTP 503.

## Next implementation steps

1. Create the shared `bmra_ws` database as described in the root README.
   Apply `backend/migrations/001_editor_rows.sql` as `bmra_ws`, import the
   seeds, and put connection details in a service-owned environment file.
2. Add a review report for the staged seeds and reconcile ambiguous input:
   duplicate canonical and equipment abbreviations,
   missing consumable/kit IDs, missing kit prefixes, and stray equipment cells.
   Import prices and product details without inferring opening stock from
   undated rows or blank equipment quantities.
3. Add typed inventory tables and APIs for item identity, product variants,
   suppliers, purchase lots, receipts, stock movements, and balances. Move
   validated editor rows into those tables with explicit mapping records.
4. Add field validation, audit identity, server-side permissions, focused
   search indexes, bulk edit/paste, and a reviewed opening-stock workflow.
5. Add a dedicated systemd service, authenticated gateway route, backup and
   restore procedure, and live migration checks. Publish the Hub module only
   when its API endpoint is reachable through the same origin.

The Protocol Editor later consumes exact `CON`/`KIT`/`EQ` lookup endpoints.
The financial estimator later consumes dated price snapshots; it does not
calculate from mutable editor rows.
