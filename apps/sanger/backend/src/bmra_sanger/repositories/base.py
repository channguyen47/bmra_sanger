"""Persistence boundary for Sanger use cases."""

from typing import Protocol

from bmra_sanger.schemas import SangerRecord


class RecordRepository(Protocol):
    def list_records(self) -> list[SangerRecord]: ...
    def import_file(self, project: str, entry_id: str, filename: str, contents: bytes) -> list[SangerRecord]: ...
    def save_record(self, record: SangerRecord) -> SangerRecord: ...
