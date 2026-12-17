"""Reusable primer generation, evaluation, filtering, and ranking."""

from __future__ import annotations

from .models import DesignConfig, DesignResult, Interval, Pair, Primer, Template
from .sequence import reverse_complement
from .thermo import design_primers, heterodimer_tm, primer_metrics


def _gc(sequence: str) -> float:
    return 100 * sum(base in "GC" for base in sequence) / len(sequence)


def _clamp(sequence: str) -> int:
    return sum(base in "GC" for base in sequence[-5:])


def _max_run(sequence: str) -> int:
    longest = current = 0
    previous = ""
    for base in sequence:
        current = current + 1 if base == previous else 1
        longest = max(longest, current)
        previous = base
    return longest


def make_primer(identifier: str, sequence: str, orientation: str, binding: Interval | None,
                config: DesignConfig, penalty: float | None = None) -> Primer:
    sequence = sequence.upper()
    if orientation not in ("forward", "reverse") or not sequence or set(sequence) - set("ACGT"):
        raise ValueError("primer must be A/C/G/T and orientation forward or reverse")
    metrics = primer_metrics(sequence, config)
    gc = _gc(sequence)
    warnings = []
    if not config.min_length <= len(sequence) <= config.max_length:
        warnings.append("primer_length_outside_limits")
    if not config.min_tm <= metrics["tm"] <= config.max_tm:
        warnings.append("tm_outside_limits")
    if not config.min_gc <= gc <= config.max_gc:
        warnings.append("gc_outside_limits")
    if _clamp(sequence) < config.gc_clamp:
        warnings.append("gc_clamp_below_minimum")
    if _max_run(sequence) > config.max_homopolymer:
        warnings.append("homopolymer_exceeds_limit")
    if metrics["hairpin_tm"] > config.max_hairpin_tm:
        warnings.append("hairpin_tm_exceeds_limit")
    if metrics["homodimer_tm"] > config.max_homodimer_tm:
        warnings.append("homodimer_tm_exceeds_limit")
    components = {"tm_deviation": abs(metrics["tm"] - config.opt_tm),
                  "length_deviation": abs(len(sequence) - config.opt_length),
                  "primer3_penalty": penalty or 0.0}
    return Primer(identifier, sequence, orientation, binding, metrics["tm"], gc,
                  _clamp(sequence), metrics["hairpin_tm"], metrics["homodimer_tm"],
                  penalty, warnings=warnings, score_components=components)


def rank_primers(primers: list[Primer], config: DesignConfig) -> list[Primer]:
    ranked = sorted(primers, key=lambda p: (len(p.warnings),
                    p.primer3_penalty if p.primer3_penalty is not None else
                    p.score_components["tm_deviation"] + p.score_components["length_deviation"], p.id))
    for index, primer in enumerate(ranked, 1):
        primer.rank = index
    return ranked


def _binding(position: list[int] | tuple[int, int], orientation: str) -> Interval:
    index, length = position
    return Interval(index, index + length) if orientation == "forward" else Interval(index - length + 1, index + 1)


def _pair(identifier: str, left: Primer, right: Primer, template: Template,
          config: DesignConfig, penalty: float | None = None) -> Pair:
    assert left.binding is not None and right.binding is not None
    if left.binding.end > right.binding.start:
        raise ValueError("primer binding sites overlap or face away")
    span = Interval(left.binding.start, right.binding.end)
    if not config.product_min <= span.length <= config.product_max:
        raise ValueError("amplicon outside product bounds")
    dimer = heterodimer_tm(left.sequence, right.sequence, config)
    warnings = []
    if abs(left.tm - right.tm) > config.max_pair_tm_diff:
        warnings.append("pair_tm_difference_exceeds_limit")
    if dimer > config.max_heterodimer_tm:
        warnings.append("heterodimer_tm_exceeds_limit")
    components = {"tm_difference": abs(left.tm - right.tm), "primer3_penalty": penalty or 0.0}
    return Pair(identifier, left, right, span, template.sequence[span.start:span.end],
                dimer, penalty, warnings, components)


def _parse_output(raw: dict, template: Template, config: DesignConfig,
                  paired: bool) -> DesignResult:
    result = DesignResult(mode="", template=template)
    if raw.get("PRIMER_ERROR"):
        raise ValueError(str(raw["PRIMER_ERROR"]))
    if raw.get("PRIMER_WARNING"):
        result.warnings.append(str(raw["PRIMER_WARNING"]))
    for orientation, stem in (("forward", "LEFT"), ("reverse", "RIGHT")):
        for index in range(int(raw.get(f"PRIMER_{stem}_NUM_RETURNED", 0))):
            prefix = f"PRIMER_{stem}_{index}"
            primer = make_primer(f"{stem[0]}{index + 1}", raw[f"{prefix}_SEQUENCE"],
                                 orientation, _binding(raw[prefix], orientation), config,
                                 float(raw.get(f"{prefix}_PENALTY", 0)))
            result.primers.append(primer)
    result.primers = rank_primers(result.primers, config)
    if paired:
        for index in range(int(raw.get("PRIMER_PAIR_NUM_RETURNED", 0))):
            left_prefix, right_prefix = f"PRIMER_LEFT_{index}", f"PRIMER_RIGHT_{index}"
            left = make_primer(f"P{index + 1}F", raw[f"{left_prefix}_SEQUENCE"], "forward",
                               _binding(raw[left_prefix], "forward"), config,
                               float(raw.get(f"{left_prefix}_PENALTY", 0)))
            right = make_primer(f"P{index + 1}R", raw[f"{right_prefix}_SEQUENCE"], "reverse",
                                _binding(raw[right_prefix], "reverse"), config,
                                float(raw.get(f"{right_prefix}_PENALTY", 0)))
            try:
                pair = _pair(f"P{index + 1}", left, right, template, config,
                             float(raw.get(f"PRIMER_PAIR_{index}_PENALTY", 0)))
            except ValueError:
                continue
            result.pairs.append(pair)
        result.pairs.sort(key=lambda pair: (len(pair.warnings) + len(pair.forward.warnings) +
                                            len(pair.reverse.warnings), pair.primer3_penalty or 0, pair.id))
        for index, pair in enumerate(result.pairs, 1):
            pair.rank = index
    return result


def design(template: Template, mode: str, config: DesignConfig | None = None,
           target: Interval | None = None, left_window: Interval | None = None,
           right_window: Interval | None = None, excluded: list[Interval] | None = None,
           anchor: str | None = None, anchor_orientation: str = "forward") -> DesignResult:
    config = config or DesignConfig()
    if mode not in ("scan", "flanking", "internal", "anchored"):
        raise ValueError("mode must be scan, flanking, internal, or anchored")
    if target and not template.span.contains(target):
        raise ValueError("target outside template")
    seq_args: dict = {"SEQUENCE_ID": template.name, "SEQUENCE_TEMPLATE": template.sequence}
    if excluded:
        if any(not template.span.contains(item) for item in excluded):
            raise ValueError("excluded region outside template")
        seq_args["SEQUENCE_EXCLUDED_REGION"] = [[item.start, item.length] for item in excluded]
    extra: dict = {}
    if mode == "scan":
        extra["PRIMER_TASK"] = "pick_primer_list"
    elif mode == "internal":
        if target is None:
            raise ValueError("internal mode requires target")
        seq_args["SEQUENCE_INCLUDED_REGION"] = [target.start, target.length]
    elif mode == "flanking":
        if target is None:
            raise ValueError("flanking mode requires target")
        if target.start == 0 or target.end == len(template.sequence):
            raise ValueError("flanking target must have sequence on both sides")
        left_window = left_window or Interval(0, target.start)
        right_window = right_window or Interval(target.end, len(template.sequence))
        if (not template.span.contains(left_window) or not template.span.contains(right_window)
                or left_window.end > target.start or right_window.start < target.end):
            raise ValueError("binding windows must be outside target and within template")
        seq_args["SEQUENCE_TARGET"] = [target.start, target.length]
        seq_args["SEQUENCE_PRIMER_PAIR_OK_REGION_LIST"] = [[left_window.start, left_window.length,
                                                              right_window.start, right_window.length]]
    elif mode == "anchored":
        if not anchor or set(anchor.upper()) - set("ACGT") or anchor_orientation not in ("forward", "reverse"):
            raise ValueError("anchored mode requires an A/C/G/T primer and orientation")
        seq_args["SEQUENCE_PRIMER" if anchor_orientation == "forward" else "SEQUENCE_PRIMER_REVCOMP"] = anchor.upper()
    raw = design_primers(seq_args, config, extra)
    result = _parse_output(raw, template, config, paired=mode != "scan")
    result.mode = mode
    if not result.primers and not result.pairs:
        result.warnings.append("No candidates returned by Primer3")
    return result


def _sites(sequence: str, template: Template, orientation: str, max_mismatches: int = 2) -> list[tuple[Interval, int]]:
    result = []
    for start in range(len(template.sequence) - len(sequence) + 1):
        site = template.sequence[start:start + len(sequence)]
        if "N" in site:
            continue
        expected = site if orientation == "forward" else reverse_complement(site)
        mismatches = sum(a != b for a, b in zip(sequence, expected, strict=True))
        if mismatches <= max_mismatches:
            result.append((Interval(start, start + len(sequence)), mismatches))
    return result


def evaluate(primers: list[str], template: Template | None = None,
             config: DesignConfig | None = None) -> DesignResult:
    config = config or DesignConfig()
    result = DesignResult(mode="evaluate", template=template)
    if len(primers) == 2:
        left_metrics = primer_metrics(primers[0].upper(), config)
        right_metrics = primer_metrics(primers[1].upper(), config)
        difference = abs(left_metrics["tm"] - right_metrics["tm"])
        dimer = heterodimer_tm(primers[0].upper(), primers[1].upper(), config)
        result.pair_compatibility = {"tm_difference": difference, "heterodimer_tm": dimer,
                                     "warnings": (["pair_tm_difference_exceeds_limit"] if difference > config.max_pair_tm_diff else [])
                                     + (["heterodimer_tm_exceeds_limit"] if dimer > config.max_heterodimer_tm else [])}
    for index, sequence in enumerate(primers, 1):
        sequence = sequence.upper()
        for orientation in ("forward", "reverse") if template else ("forward",):
            sites = _sites(sequence, template, orientation) if template else [(None, None)]
            if not sites:
                continue
            for site_index, (binding, mismatch_count) in enumerate(sites, 1):
                primer = make_primer(f"E{index}-{orientation[0]}-{site_index}", sequence,
                                     orientation, binding, config)
                primer.target_mismatches = mismatch_count
                if mismatch_count:
                    primer.warnings.append("template_binding_mismatch; reported Tm is primer-only")
                result.primers.append(primer)
    result.primers = rank_primers(result.primers, config)
    if template and len(primers) == 2:
        forward = [p for p in result.primers if p.sequence == primers[0].upper() and p.orientation == "forward"]
        reverse = [p for p in result.primers if p.sequence == primers[1].upper() and p.orientation == "reverse"]
        for left in forward:
            for right in reverse:
                try:
                    result.pairs.append(_pair(f"E{len(result.pairs) + 1}", left, right, template, config))
                except ValueError:
                    pass
        result.pairs.sort(key=lambda p: (len(p.warnings), p.amplicon.length))
        for index, pair in enumerate(result.pairs, 1):
            pair.rank = index
    if template and not result.primers:
        result.warnings.append("No binding sites within two mismatches")
    return result
