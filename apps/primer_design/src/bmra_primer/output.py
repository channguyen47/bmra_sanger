"""JSON, TSV, and a compact human-readable binding map."""

from __future__ import annotations

import csv
import json
from io import StringIO
from pathlib import Path

from .models import DesignResult


PAIR_CSV_COLUMNS = [
    "rank", "candidate_id", "forward_5to3", "reverse_5to3",
    "forward_start_1based", "forward_end_1based", "reverse_start_1based",
    "reverse_end_1based", "forward_tm_c", "reverse_tm_c", "forward_gc_percent",
    "reverse_gc_percent", "amplicon_start_1based", "amplicon_end_1based",
    "amplicon_bp", "genome_build", "chromosome", "genomic_amplicon_start_1based",
    "genomic_amplicon_end_1based", "pair_penalty", "heterodimer_tm_c", "allele",
    "specificity_status", "warnings",
]


def pairs_csv(result: DesignResult) -> str:
    """One export row per primer pair, with both 5′→3′ sequences side by side."""
    handle = StringIO(newline="")
    writer = csv.DictWriter(handle, fieldnames=PAIR_CSV_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for pair in result.pairs:
        left, right = pair.forward, pair.reverse
        if left.binding is None or right.binding is None:
            continue
        warnings = [*left.warnings, *right.warnings, *pair.warnings]
        genomic = result.template.genomic_interval(pair.amplicon) if result.template else None
        writer.writerow({
            "rank": pair.rank, "candidate_id": pair.id,
            "forward_5to3": left.sequence, "reverse_5to3": right.sequence,
            "forward_start_1based": left.binding.start + 1, "forward_end_1based": left.binding.end,
            "reverse_start_1based": right.binding.start + 1, "reverse_end_1based": right.binding.end,
            "forward_tm_c": f"{left.tm:.2f}", "reverse_tm_c": f"{right.tm:.2f}",
            "forward_gc_percent": f"{left.gc_percent:.2f}",
            "reverse_gc_percent": f"{right.gc_percent:.2f}",
            "amplicon_start_1based": pair.amplicon.start + 1,
            "amplicon_end_1based": pair.amplicon.end,
            "amplicon_bp": pair.amplicon.length,
            "genome_build": genomic["build"] if genomic else "",
            "chromosome": genomic["chromosome"] if genomic else "",
            "genomic_amplicon_start_1based": genomic["start_1based"] if genomic else "",
            "genomic_amplicon_end_1based": genomic["end_1based"] if genomic else "",
            "pair_penalty": pair.primer3_penalty,
            "heterodimer_tm_c": pair.heterodimer_tm,
            "allele": left.allele or right.allele or "",
            "specificity_status": result.specificity_status,
            "warnings": "; ".join(warnings),
        })
    return handle.getvalue()


def write_result(result: DesignResult, path: str | Path, format_name: str = "json") -> None:
    path = Path(path)
    data = result.to_dict()
    if format_name == "json":
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    elif format_name in ("tsv", "csv"):
        delimiter = "\t" if format_name == "tsv" else ","
        columns = ["kind", "id", "rank", "forward", "reverse", "orientation", "start_1based",
                   "end_1based", "tm", "gc_percent", "hairpin_tm", "homodimer_tm",
                   "heterodimer_tm", "amplicon_length", "primer3_penalty", "allele",
                   "mismatch_from_3prime", "target_mismatches", "non_target_mismatches",
                   "warnings", "specificity_status"]
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns, delimiter=delimiter)
            writer.writeheader()
            for primer in data["primers"]:
                binding = primer["binding"] or {}
                writer.writerow({"kind": "primer", "id": primer["id"], "rank": primer["rank"],
                                 "forward": primer["sequence"] if primer["orientation"] == "forward" else "",
                                 "reverse": primer["sequence"] if primer["orientation"] == "reverse" else "",
                                 "orientation": primer["orientation"],
                                 "start_1based": binding.get("start", -1) + 1 if binding else "",
                                 "end_1based": binding.get("end", ""), "tm": primer["tm"],
                                 "gc_percent": primer["gc_percent"], "hairpin_tm": primer["hairpin_tm"],
                                 "homodimer_tm": primer["homodimer_tm"],
                                 "primer3_penalty": primer["primer3_penalty"], "allele": primer["allele"],
                                 "mismatch_from_3prime": primer["mismatch_from_3prime"],
                                 "target_mismatches": primer["target_mismatches"],
                                 "non_target_mismatches": primer["non_target_mismatches"],
                                 "warnings": ";".join(primer["warnings"]),
                                 "specificity_status": result.specificity_status})
            for pair in data["pairs"]:
                writer.writerow({"kind": "pair", "id": pair["id"], "rank": pair["rank"],
                                 "forward": pair["forward"]["sequence"], "reverse": pair["reverse"]["sequence"],
                                 "start_1based": pair["amplicon"]["start"] + 1,
                                 "end_1based": pair["amplicon"]["end"],
                                 "heterodimer_tm": pair["heterodimer_tm"],
                                 "amplicon_length": pair["amplicon"]["end"] - pair["amplicon"]["start"],
                                 "primer3_penalty": pair["primer3_penalty"],
                                 "warnings": ";".join(pair["warnings"]),
                                 "specificity_status": result.specificity_status})
    else:
        raise ValueError("format must be json, tsv, or csv")


def binding_map(result: DesignResult, width: int = 80) -> str:
    if result.template is None:
        return "No template supplied."
    sequence = result.template.sequence
    lines = []
    for start in range(0, len(sequence), width):
        end = min(start + width, len(sequence))
        lines.append(f"{start + 1:>8} {sequence[start:end]}")
        for pair in result.pairs[:5]:
            marker = [" "] * (end - start)
            for primer, symbol in ((pair.forward, ">"), (pair.reverse, "<")):
                if primer.binding:
                    for position in range(max(start, primer.binding.start), min(end, primer.binding.end)):
                        marker[position - start] = symbol
            if any(char != " " for char in marker):
                lines.append(f"{pair.id:>8} {''.join(marker)}")
    return "\n".join(lines)
