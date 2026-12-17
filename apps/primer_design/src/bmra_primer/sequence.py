"""Input normalization and local indexed FASTA retrieval."""

from __future__ import annotations

from pathlib import Path

from .models import Interval, Template

_COMPLEMENT = str.maketrans("ACGTN", "TGCAN")


def reverse_complement(sequence: str) -> str:
    return sequence.upper().translate(_COMPLEMENT)[::-1]


def from_raw(sequence: str, name: str = "input") -> Template:
    return Template(name=name, sequence=sequence)


def from_fasta(path: str | Path, record_id: str | None = None) -> Template:
    return from_fasta_text(Path(path).read_text(encoding="utf-8-sig"), record_id)


def from_fasta_text(contents: str, record_id: str | None = None) -> Template:
    entries: list[tuple[str, str]] = []
    name: str | None = None
    parts: list[str] = []
    for line in contents.lstrip("\ufeff").splitlines():
        if line.startswith(">"):
            if name is not None:
                entries.append((name, "".join(parts)))
            name = line[1:].split()[0]
            parts = []
        elif line.strip():
            if name is None:
                raise ValueError("FASTA sequence appears before a header")
            parts.append(line.strip())
    if name is not None:
        entries.append((name, "".join(parts)))
    matches = [(n, s) for n, s in entries if record_id is None or n == record_id]
    if len(matches) != 1:
        raise ValueError("FASTA must contain exactly one selected record; use --record-id")
    return Template(name=matches[0][0], sequence=matches[0][1])


def from_indexed_fasta(path: str | Path, chromosome: str, start_1based: int,
                       end_1based: int, build: str, strand: str = "+") -> Template:
    """Fetch an inclusive one-based genomic interval from a same-name .fai index."""
    if start_1based < 1 or end_1based < start_1based or not build:
        raise ValueError("invalid genomic range or missing build")
    path = Path(path)
    fai = Path(str(path) + ".fai")
    if not fai.exists():
        raise ValueError(f"indexed reference requires {fai}")
    rows = {}
    for line in fai.read_text().splitlines():
        fields = line.split("\t")
        if len(fields) < 5:
            raise ValueError("invalid FASTA index")
        rows[fields[0]] = tuple(map(int, fields[1:5]))
    if chromosome not in rows:
        raise ValueError(f"chromosome {chromosome} not in index")
    length, offset, bases_per_line, bytes_per_line = rows[chromosome]
    if end_1based > length or bases_per_line < 1 or bytes_per_line < bases_per_line:
        raise ValueError("genomic range exceeds chromosome or index is invalid")
    start0 = start_1based - 1
    end0 = end_1based
    with path.open("rb") as handle:
        first_byte = offset + (start0 // bases_per_line) * bytes_per_line + start0 % bases_per_line
        last_base = end0 - 1
        last_byte = offset + (last_base // bases_per_line) * bytes_per_line + last_base % bases_per_line
        handle.seek(first_byte)
        raw = handle.read(last_byte - first_byte + 1)
    sequence = b"".join(raw.split()).decode("ascii").upper()
    if len(sequence) != end0 - start0:
        raise ValueError("FASTA index does not match reference file")
    if strand == "-":
        sequence = reverse_complement(sequence)
    return Template(name=f"{chromosome}:{start_1based}-{end_1based}", sequence=sequence,
                    chromosome=chromosome, genome_build=build, genomic_start=start0, strand=strand)


def one_based_interval(start: int, end: int, template: Template) -> Interval:
    if start < 1 or end < start or end > len(template.sequence):
        raise ValueError("target must be within the template")
    return Interval(start - 1, end)
