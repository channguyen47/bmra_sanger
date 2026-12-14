"""Import the four original XLSX sheets without changing the source files.

Use --dry-run to inspect counts and SQL, then --apply with PG* connection
environment variables. An unchanged batch is a no-op; a changed workbook is
rejected so existing cell edits are never silently overwritten.
"""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from bmra_inventory.api.tables import TABLES

NS = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
DEFAULT_SEED_DIR = Path(__file__).resolve().parents[5] / "rss" / "inventory_browser"


def _cell_value(cell, strings):
    if cell.get("t") == "inlineStr":
        return "".join(node.text or "" for node in cell.findall(".//x:t", NS))
    value = cell.find("x:v", NS)
    if value is None or value.text is None:
        return ""
    return strings[int(value.text)] if cell.get("t") == "s" else value.text


def read_sheet(path: Path, sheet_name: str) -> list[tuple[int, dict[str, str]]]:
    with ZipFile(path) as archive:
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            strings = ["".join(text.text or "" for text in item.findall(".//x:t", NS))
                       for item in root.findall("x:si", NS)]
        book = ET.fromstring(archive.read("xl/workbook.xml"))
        relations = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {item.get("Id"): item.get("Target") for item in relations}
        sheet = next((item for item in book.findall(".//x:sheet", NS)
                      if item.get("name") == sheet_name), None)
        if sheet is None:
            raise ValueError(f"Sheet {sheet_name!r} is absent from {path.name}")
        target = targets[sheet.get("{" + NS["r"] + "}id")].lstrip("/")
        if not target.startswith("xl/"):
            target = "xl/" + target
        root = ET.fromstring(archive.read(target))
        rows = []
        for row in root.findall(".//x:sheetData/x:row", NS):
            values = {}
            for cell in row.findall("x:c", NS):
                value = _cell_value(cell, strings)
                if value != "":
                    column = cell.get("r").rstrip("0123456789")
                    values[column] = value
            if values:
                rows.append((int(row.get("r")), values))
    if not rows:
        return []
    headers = {column: value.strip() for column, value in rows[0][1].items()}
    if len(set(headers.values())) != len(headers):
        raise ValueError(f"Duplicate headers in {path.name}/{sheet_name}")
    return [(number, {headers.get(column, f"_extra_{column}"): value
                      for column, value in values.items()})
            for number, values in rows[1:]]


def sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def build_sql(seed_dir: Path) -> tuple[str, list[dict]]:
    statements = ["BEGIN;", "SET LOCAL lock_timeout = '5s';"]
    summary = []
    for module, info in TABLES.items():
        path = seed_dir / info["file"]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        rows = read_sheet(path, info["sheet"])
        summary.append({"module": module, "file": path.name, "rows": len(rows), "sha256": digest})
        # A changed source must be reviewed separately; never overwrite API edits.
        statements.append(
            "DO $$ BEGIN IF EXISTS (SELECT 1 FROM inventory.seed_imports WHERE module = "
            + sql_literal(module) + " AND sha256 <> " + sql_literal(digest)
            + ") THEN RAISE EXCEPTION 'Seed changed for " + module + "'; END IF; END $$;"
        )
        for source_row, data in rows:
            statements.append(
                "INSERT INTO inventory.editor_rows (module, source_row, data) VALUES ("
                + sql_literal(module) + ", " + str(source_row) + ", "
                + sql_literal(json.dumps(data, ensure_ascii=False)) + "::jsonb) "
                + "ON CONFLICT (module, source_row) DO NOTHING;"
            )
        statements.append(
            "INSERT INTO inventory.seed_imports (module, source_file, sha256, row_count) VALUES ("
            + ", ".join([sql_literal(module), sql_literal(path.name), sql_literal(digest), str(len(rows))])
            + ") ON CONFLICT (module) DO NOTHING;"
        )
    statements.append("COMMIT;")
    return "\n".join(statements) + "\n", summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage or import Inventory Browser XLSX seeds")
    parser.add_argument("--seed-dir", type=Path, default=DEFAULT_SEED_DIR)
    parser.add_argument("--apply", action="store_true", help="Execute the import using psql and PG* environment settings")
    parser.add_argument("--sql-output", type=Path, help="Save generated SQL for review")
    args = parser.parse_args()
    sql, summary = build_sql(args.seed_dir)
    print(json.dumps(summary, indent=2))
    if args.sql_output:
        args.sql_output.write_text(sql, encoding="utf-8")
        print(f"SQL written to {args.sql_output}")
    if args.apply:
        if not os.environ.get("PGDATABASE"):
            parser.error("Set PGDATABASE before --apply")
        completed = subprocess.run(["psql", "-X", "-v", "ON_ERROR_STOP=1", "-q"],
                                   input=sql, text=True, check=False)
        if completed.returncode:
            return completed.returncode
        print("Seed import committed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
