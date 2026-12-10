"""Sanger use cases, independent of FastAPI and frontend assets."""

from bmra_bio.alignment import align_to_reference
from bmra_bio.annotations import add_feature
from bmra_bio.sequences import Feature

from bmra_sanger.repositories.base import RecordRepository
from bmra_sanger.schemas import AlignmentResponse, SangerRecord


class SangerService:
    def __init__(self, repository: RecordRepository):
        self.repository = repository

    def list_records(self) -> list[SangerRecord]:
        return self.repository.list_records()

    def import_file(self, project: str, name: str, filename: str, contents: bytes) -> list[SangerRecord]:
        return self.repository.import_file(project, name, filename, contents)

    def save_record(self, record: SangerRecord) -> SangerRecord:
        return self.repository.save_record(record)

    def add_feature(self, record: SangerRecord, feature: Feature) -> SangerRecord:
        edited = add_feature(record, feature)
        return SangerRecord.model_validate({**edited.model_dump(), "project": record.project, "entry_id": record.entry_id, "record_index": record.record_index})

    def align(self, reference: SangerRecord, queries: list[SangerRecord]) -> AlignmentResponse:
        if len(queries) != 1:
            raise ValueError("Choose exactly one comparison read")
        result = align_to_reference(reference, queries)
        return AlignmentResponse(reference=reference, rows=result.rows)

    def trace_window(self, project: str, entry_id: str, record_index: int, start_base: int, end_base: int) -> dict:
        return self.repository.trace_window(project, entry_id, record_index, start_base, end_base)
