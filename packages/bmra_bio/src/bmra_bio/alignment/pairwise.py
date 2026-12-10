"""Align each query to a linear reference in the better-scoring orientation."""

from Bio import Align
from Bio.Seq import reverse_complement

from pydantic import BaseModel

from bmra_bio.sequences.models import SequenceRecord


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


def _aligner() -> Align.PairwiseAligner:
    aligner = Align.PairwiseAligner()
    aligner.mode = "local"
    aligner.match_score = 2
    aligner.mismatch_score = -3
    aligner.open_gap_score = -5
    aligner.extend_gap_score = -1
    return aligner


def _join_flank(reference: str, query: str, leading: bool) -> tuple[str, str]:
    """Pair available terminal bases and pad the excess as an overhang."""
    width = max(len(reference), len(query))
    return (reference.rjust(width, "-") if leading else reference.ljust(width, "-"),
            query.rjust(width, "-") if leading else query.ljust(width, "-"))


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
        coordinates = alignment.coordinates
        ref_start, ref_end = int(coordinates[0, 0]), int(coordinates[0, -1])
        query_start_index, query_end_index = int(coordinates[1, 0]), int(coordinates[1, -1])
        prefix_ref, prefix_query = _join_flank(reference.sequence[:ref_start], oriented[:query_start_index], True)
        suffix_ref, suffix_query = _join_flank(reference.sequence[ref_end:], oriented[query_end_index:], False)
        aligned_reference = prefix_ref + str(alignment[0]) + suffix_ref
        aligned_query = prefix_query + str(alignment[1]) + suffix_query
        paired_positions = []
        ref_at = query_at = 0
        for ref_base, query_base in zip(aligned_reference, aligned_query):
            if ref_base != "-":
                ref_at += 1
            if query_base != "-":
                query_at += 1
            if ref_base != "-" and query_base != "-":
                paired_positions.append((ref_at, query_at))
        if paired_positions:
            reference_start, query_start = paired_positions[0]
            reference_end, query_end = paired_positions[-1]
        else:
            reference_start = reference_end = query_start = query_end = 0
        matches = sum(a == b for a, b in zip(aligned_reference, aligned_query) if a != "-" and b != "-")
        mismatches = sum(a != b for a, b in zip(aligned_reference, aligned_query) if a != "-" and b != "-")
        ref_at = query_at = 0
        internal_insertions = internal_deletions = 0
        for ref_base, query_base in zip(aligned_reference, aligned_query):
            if ref_base != "-":
                ref_at += 1
            if query_base != "-":
                query_at += 1
            if ref_base == "-" and reference_start <= ref_at <= reference_end and query_start <= query_at <= query_end:
                internal_insertions += 1
            if query_base == "-" and reference_start <= ref_at <= reference_end and query_start <= query_at <= query_end:
                internal_deletions += 1
        rows.append(AlignmentRow(
            name=query.name,
            orientation=orientation,
            reference_start=reference_start,
            reference_end=reference_end,
            query_start=query_start,
            query_end=query_end,
            aligned_reference=aligned_reference,
            aligned_query=aligned_query,
            matches=matches,
            mismatches=mismatches,
            insertions=internal_insertions,
            deletions=internal_deletions,
        ))
    return AlignmentResult(reference=reference, rows=rows)
