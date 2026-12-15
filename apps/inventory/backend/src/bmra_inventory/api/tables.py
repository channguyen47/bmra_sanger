"""The four seed workbook editors and their HTTP contract."""

import csv
import io
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from bmra_inventory.repository import DatabaseUnavailable, RowConflict, RowStore
from bmra_inventory.config import database_dsn, frontend_max_cell_length, visible_columns

router = APIRouter()
store = RowStore(database_dsn)

TABLES = {
    "canonical-items": {"label": "Canonical items", "file": "DSM_VT_TB.xlsx", "sheet": "Canonical_Items", "fields": ["item_abbrev", "type", "canonical_name", "item_id", "item_id_eng"]},
    "consumables": {"label": "Consumables", "file": "DSSP_VT.xlsx", "sheet": "Sheet1", "fields": ["item_unique_id", "item_common_name", "unique_prefix", "catalog", "brand", "brand_item_name", "brand_cat_amount", "reaction_quantity", "brand_unit", "quantity", "unit_price", "total_price", "price_per_item", "purchase_date", "out_date", "use_by_date", "supplier", "order_eta", "comment"]},
    "kits": {"label": "Kits", "file": "DSSP_KIT.xlsx", "sheet": "Sheet1", "fields": ["done", "item_unique_id", "item_common_name", "unique_prefix", "catalog", "brand", "brand_item_name", "brand_cat_amount", "reaction_quantity", "brand_unit", "quantity", "unit_price", "total_price", "price_per_item", "purchase_date", "out_date", "use_by_date", "supplier", "order_eta", "comment", "certification"]},
    "equipment": {"label": "Equipment", "file": "DSSP_TB.xlsx", "sheet": "Unique_Equipment", "fields": ["item_abbrev", "equipment_name", "model", "manufacturer", "origin", "supplier", "quantity", "source_reference", "metadata_note"]},
}


class RowCreate(BaseModel):
    data: dict[str, Any]


class RowUpdate(BaseModel):
    revision: int = Field(ge=1)
    data: dict[str, Any]


class BatchUpdate(BaseModel):
    rows: list[dict[str, Any]] = Field(min_length=1, max_length=500)


class RowDelete(BaseModel):
    revision: int = Field(ge=1)


def table_or_404(table: str) -> dict:
    if table not in TABLES:
        raise HTTPException(404, "Unknown editor module")
    return TABLES[table]


def db_error(error: Exception) -> HTTPException:
    if isinstance(error, DatabaseUnavailable):
        return HTTPException(503, str(error))
    if isinstance(error, RowConflict):
        return HTTPException(409, str(error))
    return HTTPException(500, "Database operation failed")


@router.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
def ready() -> dict[str, str]:
    try:
        store.check()
    except DatabaseUnavailable as error:
        raise db_error(error) from error
    return {"status": "ok"}


@router.get("/tables")
def tables() -> list[dict]:
    max_cell_length = frontend_max_cell_length()
    return [{"id": key, "label": value["label"], "fields": value["fields"],
             "visible_columns": visible_columns(key, value["fields"]), "max_cell_length": max_cell_length}
            for key, value in TABLES.items()]


@router.get("/tables/{table}/rows")
def list_rows(table: str, q: str = "", limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)) -> dict:
    table_or_404(table)
    try:
        rows, total = store.list(table, q, limit, offset)
    except DatabaseUnavailable as error:
        raise db_error(error) from error
    return {"rows": rows, "total": total, "limit": limit, "offset": offset}


@router.get("/tables/{table}/rows/{row_id}")
def get_row(table: str, row_id: int) -> dict:
    table_or_404(table)
    try:
        row = store.get(table, row_id)
    except DatabaseUnavailable as error:
        raise db_error(error) from error
    if row is None:
        raise HTTPException(404, "Row not found")
    return row


@router.post("/tables/{table}/rows", status_code=201)
def create_row(table: str, payload: RowCreate) -> dict:
    table_or_404(table)
    try:
        return store.create(table, payload.data)
    except DatabaseUnavailable as error:
        raise db_error(error) from error


@router.put("/tables/{table}/rows/{row_id}")
def update_row(table: str, row_id: int, payload: RowUpdate) -> dict:
    table_or_404(table)
    try:
        return store.update(table, row_id, payload.revision, payload.data)
    except (DatabaseUnavailable, RowConflict) as error:
        raise db_error(error) from error


@router.put("/tables/{table}/rows")
def update_rows(table: str, payload: BatchUpdate) -> dict:
    table_or_404(table)
    updates = []
    ids = set()
    for item in payload.rows:
        try:
            row_id = item["id"]
            revision = item["revision"]
            data = item["data"]
        except KeyError as error:
            raise HTTPException(422, "Batch rows require id, revision, and data") from error
        if (not isinstance(row_id, int) or isinstance(row_id, bool) or row_id < 1
                or not isinstance(revision, int) or isinstance(revision, bool) or revision < 1
                or not isinstance(data, dict) or row_id in ids):
            raise HTTPException(422, "Invalid or duplicate batch row")
        ids.add(row_id)
        updates.append({"id": row_id, "revision": revision, "data": data})
    try:
        return {"rows": store.update_many(table, updates)}
    except (DatabaseUnavailable, RowConflict) as error:
        raise db_error(error) from error


@router.delete("/tables/{table}/rows/{row_id}")
def delete_row(table: str, row_id: int, payload: RowDelete) -> dict:
    table_or_404(table)
    try:
        store.delete(table, row_id, payload.revision)
    except (DatabaseUnavailable, RowConflict) as error:
        raise db_error(error) from error
    return {"deleted": row_id}


@router.get("/tables/{table}/export")
def export_rows(table: str, format: str = Query("csv", pattern="^(csv|json)$"), q: str = "") -> Response:
    table_or_404(table)
    try:
        rows = store.export(table, q)
    except DatabaseUnavailable as error:
        raise db_error(error) from error
    if format == "json":
        return Response(json.dumps(rows, ensure_ascii=False), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{table}.json"'})
    headers = list(dict.fromkeys(key for row in rows for key in row["data"]))
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=["row_id", "source_row", *headers], extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({"row_id": row["id"], "source_row": row["source_row"], **row["data"]})
    return Response("\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{table}.csv"'})
