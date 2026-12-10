"""Persist imported files and their editable records by project and entry name."""

import json
import re
from pathlib import Path

from .config import projects_dir
from .models import SequenceRecord
from .sequence_io import FORMATS, parse_upload


def valid_name(value: str) -> str:
    value = value.strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", value) or ".." in value:
        raise ValueError("Use 1–80 letters, numbers, dots, dashes, or underscores; start with a letter or number")
    return value


def entry_path(project: str, entry_id: str) -> Path:
    return projects_dir() / valid_name(project) / valid_name(entry_id)


def _write_records(path: Path, records: list[SequenceRecord]) -> None:
    temporary = path / "records.json.tmp"
    temporary.write_text(json.dumps([record.model_dump() for record in records], indent=2))
    temporary.replace(path / "records.json")


def import_file(project: str, entry_id: str, filename: str, contents: bytes) -> list[SequenceRecord]:
    path = entry_path(project, entry_id)
    extension = Path(filename).suffix.lower()
    if extension not in FORMATS:
        raise ValueError(f"Unsupported file extension: {extension or '(none)'}")
    records = parse_upload(filename, contents)
    if path.exists():
        raise FileExistsError(f"{project}/{entry_id} already exists")
    path.mkdir(parents=True)
    try:
        for index, record in enumerate(records):
            record.project = project
            record.entry_id = entry_id
            record.record_index = index
        (path / f"source{extension}").write_bytes(contents)
        _write_records(path, records)
    except Exception:
        for child in path.iterdir():
            child.unlink()
        path.rmdir()
        raise
    return records


def list_records() -> list[SequenceRecord]:
    root = projects_dir()
    if not root.exists():
        return []
    records = []
    for file in sorted(root.glob("*/*/records.json")):
        records.extend(SequenceRecord.model_validate(item) for item in json.loads(file.read_text()))
    return records


def save_record(record: SequenceRecord) -> SequenceRecord:
    if record.project is None or record.entry_id is None or record.record_index is None:
        raise ValueError("Record has no saved project location")
    path = entry_path(record.project, record.entry_id)
    file = path / "records.json"
    if not file.is_file():
        raise FileNotFoundError("Saved record does not exist")
    records = [SequenceRecord.model_validate(item) for item in json.loads(file.read_text())]
    index = record.record_index
    if index < 0 or index >= len(records):
        raise ValueError("Record index is invalid")
    records[index] = record
    _write_records(path, records)
    return record
