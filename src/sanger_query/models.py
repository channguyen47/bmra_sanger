"""API models use one-based, inclusive coordinates for annotation features."""

from pydantic import BaseModel, Field, field_validator, model_validator


class Feature(BaseModel):
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    label: str = Field(min_length=1, max_length=200)
    type: str = Field(default="misc_feature", min_length=1, max_length=80)
    strand: int | None = Field(default=None, ge=-1, le=1)
    color: str | None = None

    @model_validator(mode="after")
    def check_span(self) -> "Feature":
        if self.end < self.start:
            raise ValueError("Feature end must be at or after start")
        return self


class SequenceRecord(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    sequence: str = Field(min_length=1)
    features: list[Feature] = Field(default_factory=list)
    source_format: str = "fasta"
    project: str | None = None
    entry_id: str | None = None
    record_index: int | None = None

    @field_validator("sequence")
    @classmethod
    def check_sequence(cls, sequence: str) -> str:
        sequence = "".join(sequence.split()).upper()
        if not sequence or any(base not in "ACGTRYSWKMBDHVN" for base in sequence):
            raise ValueError("Sequence must contain DNA IUPAC bases only")
        return sequence

    @model_validator(mode="after")
    def check_features(self) -> "SequenceRecord":
        if any(feature.end > len(self.sequence) for feature in self.features):
            raise ValueError("Feature exceeds sequence length")
        return self


class AddFeatureRequest(BaseModel):
    record: SequenceRecord
    feature: Feature


class AlignmentRequest(BaseModel):
    reference: SequenceRecord
    queries: list[SequenceRecord] = Field(min_length=1, max_length=3)


class AlignmentRow(BaseModel):
    name: str
    orientation: str
    reference_start: int
    reference_end: int
    query_start: int
    query_end: int
    aligned_reference: str
    aligned_query: str
    matches: int
    mismatches: int
    insertions: int
    deletions: int


class AlignmentResult(BaseModel):
    reference: SequenceRecord
    rows: list[AlignmentRow]
