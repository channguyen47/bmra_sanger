CREATE SCHEMA IF NOT EXISTS inventory;

CREATE TABLE IF NOT EXISTS inventory.editor_rows (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    module text NOT NULL CHECK (module IN ('canonical-items', 'consumables', 'kits', 'equipment')),
    source_row integer CHECK (source_row > 0),
    data jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(data) = 'object'),
    revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (module, source_row)
);

CREATE INDEX IF NOT EXISTS editor_rows_module_id ON inventory.editor_rows (module, id);

CREATE TABLE IF NOT EXISTS inventory.seed_imports (
    module text PRIMARY KEY CHECK (module IN ('canonical-items', 'consumables', 'kits', 'equipment')),
    source_file text NOT NULL,
    sha256 text NOT NULL,
    row_count integer NOT NULL CHECK (row_count >= 0),
    imported_at timestamptz NOT NULL DEFAULT now()
);
