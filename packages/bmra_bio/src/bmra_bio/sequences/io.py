"""Read sequence files, including ApE's GenBank-compatible reference format."""

from io import BytesIO, StringIO
from pathlib import Path

from Bio import SeqIO

from .models import Feature, SequenceRecord


MAX_UPLOAD_BYTES = 5 * 1024 * 1024
FORMATS = {
    ".ape": "genbank",
    ".gb": "genbank",
    ".gbk": "genbank",
    ".fa": "fasta",
    ".fas": "fasta",
    ".fasta": "fasta",
    ".fna": "fasta",
    ".ab1": "abi",
    ".seq": "plain",
}


def parse_upload(filename: str, contents: bytes) -> list[SequenceRecord]:
    if len(contents) > MAX_UPLOAD_BYTES:
        raise ValueError("File exceeds the 5 MB upload limit")
    extension = Path(filename).suffix.lower()
    format_name = FORMATS.get(extension)
    if format_name is None:
        raise ValueError(f"Unsupported file extension: {extension or '(none)'}")

    if format_name == "plain":
        return [SequenceRecord(name=Path(filename).stem, sequence=contents.decode("utf-8"), source_format="seq")]

    if format_name == "abi":
        handle = BytesIO(contents)
    else:
        decoded = contents.decode("utf-8-sig")
        if extension == ".ape":
            decoded = _normalize_ape_locus(decoded)
        handle = StringIO(decoded)
    parsed = list(SeqIO.parse(handle, format_name))
    if not parsed:
        raise ValueError("File contains no sequence records")
    records = []
    for item in parsed:
        features = []
        for feature in item.features:
            if feature.location is None:
                continue
            start = int(feature.location.start) + 1
            end = int(feature.location.end)
            if end < start:
                continue
            qualifiers = feature.qualifiers
            label = next((qualifiers[key][0] for key in ("label", "ApEinfo_label", "gene", "locus_tag") if qualifiers.get(key)), feature.type)
            color = qualifiers.get("ApEinfo_fwdcolor", [None])[0]
            features.append(Feature(start=start, end=end, label=label, type=feature.type, strand=feature.location.strand, color=color))
        records.append(SequenceRecord(name=item.name or Path(filename).stem, sequence=str(item.seq), features=features, source_format=extension.lstrip(".")))
    return records


def _normalize_ape_locus(contents: str) -> str:
    """Fix ApE's compact LOCUS header for strict GenBank parsers."""
    first, separator, remainder = contents.partition("\n")
    fields = first.split()
    if len(fields) < 7 or fields[0] != "LOCUS" or not fields[2].isdigit():
        return contents
    name, length, topology, date = fields[1], int(fields[2]), fields[5], fields[6]
    if topology not in {"linear", "circular"}:
        return contents
    normalized = f"LOCUS       {name:<17}{length:>11} bp    DNA     {topology:<8} UNK {date}"
    return normalized + separator + remainder
