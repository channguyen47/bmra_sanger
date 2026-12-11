"""Persist imported files and their editable records by project and entry name."""

import json
import re
from functools import lru_cache
from pathlib import Path

from bmra_bio.sequences import FORMATS, MAX_UPLOAD_BYTES, SequenceRecord, parse_upload

from bmra_sanger.domain.ab1 import decode_ab1, match_trace
from bmra_sanger.schemas.records import SangerRecord, TraceLink


@lru_cache(maxsize=8)
def _cached_trace(path: Path, modified_ns: int):
    return decode_ab1(path.read_bytes())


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
    """Store source files together with records and a verified companion trace."""

    def __init__(self, root: Path):
        self.root = root

    def entry_path(self, project: str, entry_id: str) -> Path:
        return self.root / valid_name(project) / valid_name(entry_id)

    @staticmethod
    def _records(path: Path) -> list[SangerRecord]:
        return [SangerRecord.model_validate(item) for item in json.loads((path / "records.json").read_text())]

    @staticmethod
    def _trace_file(path: Path) -> Path | None:
        for filename in ("trace.ab1", "source.ab1"):
            file = path / filename
            if file.is_file():
                return file
        return None

    def _verify(self, records: list[SangerRecord], path: Path) -> None:
        file = self._trace_file(path)
        if file is None:
            for record in records:
                record.trace = None
            return
        trace = _cached_trace(file, file.stat().st_mtime_ns)
        for record in records:
            matched = match_trace(record.sequence, trace.bases)
            if matched:
                offset, orientation = matched
                record.trace = TraceLink(filename=file.name, status="matched", base_count=len(trace.bases), offset=offset, orientation=orientation)
            else:
                record.trace = TraceLink(filename=file.name, status="mismatch", base_count=len(trace.bases), message="Base calls do not uniquely match this AB1 trace; overlay disabled")

    @staticmethod
    def _legacy_source_matches(path: Path, extension: str, parsed: list[SequenceRecord], incoming_trace) -> bool:
        """Verify a pre-metadata entry from its immutable source, not edited records."""
        sources = list(path.glob("source.*"))
        if len(sources) != 1:
            return False
        source = sources[0]
        if source.suffix.lower() == ".ab1" and extension != ".ab1":
            trace_bases = decode_ab1(source.read_bytes()).bases
            candidates = parsed
        elif extension == ".ab1" and source.suffix.lower() != ".ab1":
            trace_bases = incoming_trace.bases
            candidates = parse_upload(f"{path.name}{source.suffix}", source.read_bytes())
        else:
            return False
        return sum(match_trace(item.sequence, trace_bases) is not None for item in candidates) == 1

    def import_file(self, project: str, entry_id: str, filename: str, contents: bytes) -> list[SangerRecord]:
        project = valid_name(project)
        entry_id = valid_name(entry_id)
        filename = Path(filename).name
        extension = Path(filename).suffix.lower()
        if extension not in FORMATS:
            raise ValueError(f"Unsupported file extension: {extension or '(none)'}")
        if len(contents) > MAX_UPLOAD_BYTES:
            raise ValueError("File exceeds the 5 MB upload limit")
        if extension == ".ab1":
            trace = decode_ab1(contents)
            parsed = [SequenceRecord(name=Path(filename).stem, sequence=trace.bases, source_format="ab1")]
        else:
            trace = None
            parsed = parse_upload(filename, contents)
        project_path = self.root / project
        stem = Path(filename).stem.casefold()
        matches = []
        for record_file in project_path.glob("*/records.json"):
            if any(item.source_filename and Path(item.source_filename).stem.casefold() == stem for item in self._records(record_file.parent)):
                matches.append(record_file.parent)
        if len(matches) > 1:
            raise ValueError(f"Multiple entries in {project} have filename stem {Path(filename).stem}; choose a unique sample name")
        path = matches[0] if matches else self.entry_path(project, entry_id)
        existing = self._records(path) if (path / "records.json").is_file() else []
        if path.exists() and not existing:
            raise FileExistsError(f"{project}/{path.name} already exists")
        legacy = any(item.source_filename is None for item in existing)
        if legacy and (path.name.casefold() != stem or not self._legacy_source_matches(path, extension, parsed, trace)):
            raise FileExistsError(f"{project}/{path.name} has a legacy source without filename metadata; its source sequence could not be verified against {filename}")
        if existing and (not matches and not legacy or any(item.source_filename and Path(item.source_filename).stem.casefold() != stem for item in existing)):
            raise FileExistsError(f"{project}/{path.name} already exists with a different source file")
        if existing and any(Path(item.source_filename or "").suffix.lower() == extension for item in existing):
            raise FileExistsError(f"{filename} is already imported in {project}/{path.name}")
        if existing and extension != ".ab1" and any(item.source_format != "ab1" for item in existing):
            raise FileExistsError(f"{project}/{path.name} already has a sequence file")
        target_name = f"source{extension}" if not existing else ("trace.ab1" if extension == ".ab1" else f"companion{extension}")
        if (path / target_name).exists():
            raise FileExistsError(f"{project}/{path.name}/{target_name} already exists")
        additions = [SangerRecord.model_validate({**item.model_dump(), "project": project, "entry_id": path.name, "record_index": len(existing) + index, "source_filename": filename}) for index, item in enumerate(parsed)]
        path.mkdir(parents=True, exist_ok=True)
        target = path / target_name
        try:
            target.write_bytes(contents)
            combined = existing + additions
            self._verify(combined, path)
            _write_records(path, combined)
        except Exception:
            target.unlink(missing_ok=True)
            (path / "records.json.tmp").unlink(missing_ok=True)
            if not existing:
                path.rmdir()
            raise
        return additions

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
        records = self._records(path)
        index = record.record_index
        if index < 0 or index >= len(records):
            raise ValueError("Record index is invalid")
        saved = records[index]
        if (record.sequence, record.name, record.source_format) != (saved.sequence, saved.name, saved.source_format):
            raise ValueError("Only annotations can be changed; sequence editing is currently disabled")
        record.source_filename = records[index].source_filename
        self._verify([record], path)
        records[index] = record
        _write_records(path, records)
        return record

    def trace_window(self, project: str, entry_id: str, record_index: int, start_base: int, end_base: int) -> dict:
        path = self.entry_path(project, entry_id)
        records = self._records(path)
        if record_index < 0 or record_index >= len(records):
            raise FileNotFoundError("Record does not exist")
        link = records[record_index].trace
        if link is None or link.status != "matched":
            raise ValueError("This record has no verified AB1 trace")
        file = self._trace_file(path)
        if file is None:
            raise FileNotFoundError("AB1 source file is missing")
        return _cached_trace(file, file.stat().st_mtime_ns).window(start_base, end_base)
