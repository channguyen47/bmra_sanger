"""HTTP and legacy-storage shapes for the Sanger application."""

from pydantic import BaseModel, Field

from bmra_bio.alignment import AlignmentRow
from bmra_bio.sequences import Feature, SequenceRecord


class SangerRecord(SequenceRecord):
    project: str | None = None
    entry_id: str | None = None
    record_index: int | None = None


class AddFeatureRequest(BaseModel):
    record: SangerRecord
    feature: Feature


class AlignmentRequest(BaseModel):
    reference: SangerRecord
    queries: list[SangerRecord] = Field(min_length=1, max_length=3)


class AlignmentResponse(BaseModel):
    reference: SangerRecord
    rows: list[AlignmentRow]
