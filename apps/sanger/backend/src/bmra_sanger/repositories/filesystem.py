"""Persist imported files and their editable records by project and entry name."""

import json
import re
from pathlib import Path

from bmra_bio.sequences import FORMATS, parse_upload

from bmra_sanger.schemas import SangerRecord


def valid_name(value: str) -> str:
    value = value.strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", value) or ".." in value:
        raise ValueError("Use 1–80 letters, numbers, dots, dashes, or underscores; start with a letter or number")
    return value


def _write_records(path: Path, records: list[SangerRecord]) -> None:
    temporary = path / "records.json.tmp"
    temporary.write_text(json.dumps([record.model_dump() for record in records], indent=2))
    temporary.replace(path / "records.json")


class FileSystemRepository:
    """Adapter for the current project/name/source + records.json storage format."""

    def __init__(self, root: Path):
        self.root = root

    def entry_path(self, project: str, entry_id: str) -> Path:
        return self.root / valid_name(project) / valid_name(entry_id)

    def import_file(self, project: str, entry_id: str, filename: str, contents: bytes) -> list[SangerRecord]:
        path = self.entry_path(project, entry_id)
        extension = Path(filename).suffix.lower()
        if extension not in FORMATS:
            raise ValueError(f"Unsupported file extension: {extension or '(none)'}")
        parsed = parse_upload(filename, contents)
        records = [SangerRecord.model_validate({**item.model_dump(), "project": project, "entry_id": entry_id, "record_index": index}) for index, item in enumerate(parsed)]
        if path.exists():
            raise FileExistsError(f"{project}/{entry_id} already exists")
        path.mkdir(parents=True)
        try:
            (path / f"source{extension}").write_bytes(contents)
            _write_records(path, records)
        except Exception:
            for child in path.iterdir():
                child.unlink()
            path.rmdir()
            raise
        return records

    def list_records(self) -> list[SangerRecord]:
        if not self.root.exists():
            return []
        records = []
        for file in sorted(self.root.glob("*/*/records.json")):
            records.extend(SangerRecord.model_validate(item) for item in json.loads(file.read_text()))
        return records

    def save_record(self, record: SangerRecord) -> SangerRecord:
        if record.project is None or record.entry_id is None or record.record_index is None:
            raise ValueError("Record has no saved project location")
        path = self.entry_path(record.project, record.entry_id)
        file = path / "records.json"
        if not file.is_file():
            raise FileNotFoundError("Saved record does not exist")
        records = [SangerRecord.model_validate(item) for item in json.loads(file.read_text())]
        index = record.record_index
        if index < 0 or index >= len(records):
            raise ValueError("Record index is invalid")
        records[index] = record
        _write_records(path, records)
        return record
