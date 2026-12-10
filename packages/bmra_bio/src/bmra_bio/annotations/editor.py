"""Annotation editing primitives; sequence edits will need explicit coordinate rules."""

from bmra_bio.sequences.models import Feature, SequenceRecord


def add_feature(record: SequenceRecord, feature: Feature) -> SequenceRecord:
    """Return an updated record without mutating the caller's copy."""
    return SequenceRecord.model_validate({**record.model_dump(), "features": [*record.features, feature]})
