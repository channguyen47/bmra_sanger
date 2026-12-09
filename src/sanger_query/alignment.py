"""Align each query to a linear reference in the better-scoring orientation."""

from Bio import Align
from Bio.Seq import reverse_complement

from .models import AlignmentResult, AlignmentRow, SequenceRecord


def _aligner() -> Align.PairwiseAligner:
    aligner = Align.PairwiseAligner()
    aligner.mode = "local"
    aligner.match_score = 2
    aligner.mismatch_score = -3
    aligner.open_gap_score = -5
    aligner.extend_gap_score = -1
    return aligner


def align_to_reference(reference: SequenceRecord, queries: list[SequenceRecord]) -> AlignmentResult:
    if not 1 <= len(queries) <= 3:
        raise ValueError("Upload one to three comparison sequences")
    aligner = _aligner()
    rows = []
    for query in queries:
        forward = query.sequence
        reverse = str(reverse_complement(forward))
        forward_score = aligner.score(reference.sequence, forward)
        reverse_score = aligner.score(reference.sequence, reverse)
        orientation = "reverse_complement" if reverse_score > forward_score else "forward"
        oriented = reverse if orientation == "reverse_complement" else forward
        alignment = aligner.align(reference.sequence, oriented)[0]
        aligned_reference, aligned_query = str(alignment[0]), str(alignment[1])
        coordinates = alignment.coordinates
        matches = sum(a == b for a, b in zip(aligned_reference, aligned_query) if a != "-" and b != "-")
        mismatches = sum(a != b for a, b in zip(aligned_reference, aligned_query) if a != "-" and b != "-")
        rows.append(AlignmentRow(
            name=query.name,
            orientation=orientation,
            reference_start=int(coordinates[0, 0]) + 1,
            reference_end=int(coordinates[0, -1]),
            aligned_reference=aligned_reference,
            aligned_query=aligned_query,
            matches=matches,
            mismatches=mismatches,
            insertions=aligned_reference.count("-"),
            deletions=aligned_query.count("-"),
        ))
    return AlignmentResult(reference=reference, rows=rows)
