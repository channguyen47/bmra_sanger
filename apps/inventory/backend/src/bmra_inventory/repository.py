"""Small PostgreSQL row store; app-specific inventory tables follow later."""

from __future__ import annotations

from collections.abc import Callable


class DatabaseUnavailable(Exception):
    pass


class RowConflict(Exception):
    pass


class RowStore:
    def __init__(self, database_url: Callable[[], str]):
        self.database_url = database_url

    def connect(self):
        try:
            url = self.database_url()
        except (OSError, KeyError, ValueError) as error:
            raise DatabaseUnavailable("Inventory framework config is unavailable") from error
        if not url:
            raise DatabaseUnavailable("Inventory database connection is not configured")
        try:
            import psycopg
            from psycopg.rows import dict_row
            return psycopg.connect(url, row_factory=dict_row, connect_timeout=3)
        except Exception as error:
            raise DatabaseUnavailable("Inventory PostgreSQL is unavailable") from error

    def check(self):
        try:
            with self.connect() as connection:
                connection.execute("SELECT 1 FROM inventory.editor_rows LIMIT 0")
        except DatabaseUnavailable:
            raise
        except Exception as error:
            raise DatabaseUnavailable("Inventory schema is unavailable") from error

    def list(self, table: str, q: str, limit: int, offset: int):
        try:
            with self.connect() as connection:
                condition = "module = %s AND (%s = '' OR data::text ILIKE '%%' || %s || '%%')"
                args = (table, q, q)
                total = connection.execute(f"SELECT count(*) AS n FROM inventory.editor_rows WHERE {condition}", args).fetchone()["n"]
                rows = connection.execute(
                    f"SELECT id, source_row, data, revision FROM inventory.editor_rows WHERE {condition} ORDER BY id LIMIT %s OFFSET %s",
                    (*args, limit, offset),
                ).fetchall()
                return rows, total
        except DatabaseUnavailable:
            raise
        except Exception as error:
            raise DatabaseUnavailable("Inventory query failed") from error

    def get(self, table: str, row_id: int):
        try:
            with self.connect() as connection:
                return connection.execute(
                    "SELECT id, source_row, data, revision FROM inventory.editor_rows WHERE module=%s AND id=%s",
                    (table, row_id),
                ).fetchone()
        except DatabaseUnavailable:
            raise
        except Exception as error:
            raise DatabaseUnavailable("Inventory query failed") from error

    def create(self, table: str, data: dict):
        try:
            from psycopg.types.json import Jsonb
            with self.connect() as connection:
                return connection.execute(
                    "INSERT INTO inventory.editor_rows (module, data) VALUES (%s, %s) RETURNING id, source_row, data, revision",
                    (table, Jsonb(data)),
                ).fetchone()
        except DatabaseUnavailable:
            raise
        except Exception as error:
            raise DatabaseUnavailable("Inventory insert failed") from error

    def update(self, table: str, row_id: int, revision: int, data: dict):
        try:
            from psycopg.types.json import Jsonb
            with self.connect() as connection:
                row = connection.execute(
                    "UPDATE inventory.editor_rows SET data=%s, revision=revision+1, updated_at=now() WHERE module=%s AND id=%s AND revision=%s RETURNING id, source_row, data, revision",
                    (Jsonb(data), table, row_id, revision),
                ).fetchone()
                if row is None:
                    raise RowConflict("Row was changed or removed; reload before saving")
                return row
        except (DatabaseUnavailable, RowConflict):
            raise
        except Exception as error:
            raise DatabaseUnavailable("Inventory update failed") from error

    def update_many(self, table: str, updates: list[dict]):
        try:
            from psycopg.types.json import Jsonb
            with self.connect() as connection:
                changed = []
                for update in updates:
                    row = connection.execute(
                        "UPDATE inventory.editor_rows SET data=%s, revision=revision+1, updated_at=now() "
                        "WHERE module=%s AND id=%s AND revision=%s RETURNING id, source_row, data, revision",
                        (Jsonb(update["data"]), table, update["id"], update["revision"]),
                    ).fetchone()
                    if row is None:
                        raise RowConflict("A row was changed or removed; reload before saving")
                    changed.append(row)
                return changed
        except (DatabaseUnavailable, RowConflict):
            raise
        except Exception as error:
            raise DatabaseUnavailable("Inventory batch update failed") from error

    def delete(self, table: str, row_id: int, revision: int) -> bool:
        try:
            with self.connect() as connection:
                deleted = connection.execute(
                    "DELETE FROM inventory.editor_rows WHERE module=%s AND id=%s AND revision=%s RETURNING id",
                    (table, row_id, revision),
                ).fetchone()
                if deleted is None:
                    raise RowConflict("Row was changed or removed; reload before deleting")
                return True
        except (DatabaseUnavailable, RowConflict):
            raise
        except Exception as error:
            raise DatabaseUnavailable("Inventory delete failed") from error

    def export(self, table: str, q: str):
        try:
            with self.connect() as connection:
                return connection.execute(
                    "SELECT id, source_row, data, revision FROM inventory.editor_rows WHERE module=%s AND (%s = '' OR data::text ILIKE '%%' || %s || '%%') ORDER BY id",
                    (table, q, q),
                ).fetchall()
        except DatabaseUnavailable:
            raise
        except Exception as error:
            raise DatabaseUnavailable("Inventory export failed") from error
