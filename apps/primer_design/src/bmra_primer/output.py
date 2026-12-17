"""JSON, TSV, and a compact human-readable binding map."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .models import DesignResult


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
