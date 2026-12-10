"""HTTP and legacy-storage shapes for the Sanger application."""

from pydantic import BaseModel, Field

from bmra_bio.alignment import AlignmentRow
from bmra_bio.sequences import Feature, SequenceRecord


class TraceLink(BaseModel):
    filename: str
    status: str
    base_count: int | None = None
    offset: int | None = None
    orientation: str | None = None
    message: str | None = None


class SangerRecord(SequenceRecord):
    project: str | None = None
    entry_id: str | None = None
    record_index: int | None = None
    source_filename: str | None = None
    trace: TraceLink | None = None


class AddFeatureRequest(BaseModel):
    record: SangerRecord
    feature: Feature


class AlignmentRequest(BaseModel):
    reference: SangerRecord
    queries: list[SangerRecord] = Field(min_length=1, max_length=1)


class AlignmentResponse(BaseModel):
    reference: SangerRecord
    rows: list[AlignmentRow]
