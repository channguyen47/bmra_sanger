# Inventory Browser

The app owns the frontend in `frontend/`, a versioned API in `backend/`, and
its PostgreSQL `inventory` schema. The Hub publishes the frontend; the API runs
as a separate service. The browser edits rows in `inventory.editor_rows`
through the API. It does not expose arbitrary SQL execution.

See [the Inventory deployment guide](deploy/README.md) for database creation,
private password file setup, schema migration, seed import, API installation,
and Hub publication. `configs/apps/inventory.yaml` holds the app's non-secret
listener and PostgreSQL connection identity. The password stays outside Git in
`/etc/bmra/inventory/pgpass` on the deployed host. Set
`BMRA_INVENTORY_CONFIG` to the app YAML path outside a source checkout.

The four seed workbooks in `../../rss/inventory_browser/` remain unchanged.
The importer loads 735 editor rows into the PostgreSQL table. The API supports
listing, search, paging, creating, revision-checked updates, and CSV/JSON
exports for Canonical items, Consumables, Kits, and Equipment.

The ordered `visible_columns_<table>` lists in `configs/apps/inventory.yaml`
control which fields appear in each editor. Use JSON-style arrays, which are
valid YAML flow lists, and choose names from each table's API `fields` list.
The API still loads and saves the full row, including fields hidden from the grid.
The grid uses the locally published Tabulator 6.7.1 assets in
`frontend/vendor/tabulator/` under its MIT license. Cell edits save when editing
ends; block paste saves the affected rows through a revision-checked batch API.
Click a row to enable Delete row; deletion requires confirmation and checks the
row revision. `frontend_max_cell_length` limits editable cell text in Tabulator
and is checked again before frontend saves, including after a block paste.

Liveness is at `/api/inventory/v1/health/live`, database readiness at
`/api/inventory/v1/health/ready`, and OpenAPI documentation at
`/api/inventory/v1/docs`. See [ARCHITECTURE.md](ARCHITECTURE.md) for the
current data model and planned typed inventory workflows.
