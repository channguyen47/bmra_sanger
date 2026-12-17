"""ARMS-style allele-end anchoring, independently implemented from the published workflow.

The decision table is based on the algorithm in Huazhang Guo's GPL ARMSprimer3
(https://github.com/PCRPrimerDesign/ARMSprimer3/). No source code is copied.
"""

from __future__ import annotations

from dataclasses import replace

from .models import DesignConfig, DesignResult, Interval, Template
from .sequence import reverse_complement


def _complement(base: str) -> str:
    return reverse_complement(base)


def _arms_choice(allele: str, opposite_complement: str, neighbor: str) -> str:
    """Select an extra mismatch using the ARMSprimer3 base-pair classes."""
    pair = frozenset((allele, opposite_complement))
    if pair in (frozenset("AA"), frozenset("GG")):
        choices = {"A": "A", "G": "G", "C": "A", "T": "G"}
    elif pair in (frozenset("AG"), frozenset("CT"), frozenset("CC")):
        choices = {"A": "C", "G": "T", "C": "A", "T": "G"}
    elif pair == frozenset("AC"):
        choices = {"A": "G", "G": "A", "C": "C", "T": "T"}
    elif pair == frozenset("TT"):
        choices = {"A": "C", "G": "T", "C": "A", "T": "G"}
    elif pair == frozenset("GT"):
        choices = {"A": "G", "G": "A", "C": "T", "T": "C"}
    else:
        # The original table leaves some base combinations unspecified.
        # Use a deterministic alternate; the caller verifies that it really mismatches.
        choices = {base: next(candidate for candidate in "ACGT" if candidate != base)
                   for base in "ACGT"}
    return choices[neighbor]


def mismatch_count(primer: str, template: str, binding: Interval, orientation: str) -> int:
    site = template[binding.start:binding.end]
    if orientation == "reverse":
        site = reverse_complement(site)
    return sum(a != b for a, b in zip(primer, site, strict=True))


def allele_primers(template: Template, position: int, ref: str, alt: str,
                   config: DesignConfig, offsets: tuple[int, ...] = (0, 1, 2)) -> DesignResult:
    """Generate REF/ALT primers with SNP at the 3' end, optionally -2/-3 mismatch.

    position is a zero-based position in the oriented template; offset 0 means no
    deliberate mismatch, 1 means penultimate (-2), 2 means antepenultimate (-3).
    """
    from .engine import _pair, design, make_primer, rank_primers

    if not 0 <= position < len(template.sequence):
        raise ValueError("SNP position outside template")
    ref, alt = ref.upper(), alt.upper()
    if ref not in "ACGT" or alt not in "ACGT" or ref == alt or template.sequence[position] != ref:
        raise ValueError("REF/ALT must be distinct A/C/G/T bases and REF must match template")
    result = DesignResult(mode="allele-specific", template=template)
    reference = template.sequence
    alternative = reference[:position] + alt + reference[position + 1:]
    for allele, target, other in ((ref, reference, alternative), (alt, alternative, reference)):
        for orientation in ("forward", "reverse"):
            for length in range(config.min_length, config.max_length + 1):
                binding = (Interval(position - length + 1, position + 1) if orientation == "forward"
                           and position - length + 1 >= 0 else
                           Interval(position, position + length) if orientation == "reverse"
                           and position + length <= len(reference) else None)
                if binding is None or "N" in target[binding.start:binding.end]:
                    continue
                native = target[binding.start:binding.end]
                primer_sequence = native if orientation == "forward" else reverse_complement(native)
                for distance in offsets:
                    if distance not in (0, 1, 2):
                        raise ValueError("mismatch offset must be 0, 1, or 2")
                    sequence = primer_sequence
                    mismatch_base = None
                    if distance:
                        neighbor_index = position - distance if orientation == "forward" else position + distance
                        neighbor = target[neighbor_index]
                        if orientation == "forward":
                            mismatch_base = _arms_choice(allele, _complement(alt if allele == ref else ref),
                                                         _complement(neighbor))
                        else:
                            mismatch_base = _arms_choice(_complement(allele), alt if allele == ref else ref,
                                                         neighbor)
                        if mismatch_base == primer_sequence[-1 - distance]:
                            continue  # the original table does not always introduce a real mismatch
                        sequence = sequence[: -1 - distance] + mismatch_base + sequence[-distance:]
                    try:
                        primer = make_primer(f"{allele}-{orientation}-{length}-m{distance}", sequence,
                                             orientation, binding, config)
                    except ValueError:
                        continue
                    primer.allele = allele
                    primer.mismatch_from_3prime = distance + 1 if distance else None
                    primer.mismatch_base = mismatch_base
                    primer.target_mismatches = mismatch_count(sequence, target, binding, orientation)
                    primer.non_target_mismatches = mismatch_count(sequence, other, binding, orientation)
                    primer.warnings.append("Mismatched primer-template Tm is not calculated; sequence Tm is primer-only")
                    result.primers.append(primer)
    ordered = rank_primers(result.primers, config)
    groups = {(allele, orientation): [p for p in ordered if p.allele == allele and p.orientation == orientation]
              for allele in (ref, alt) for orientation in ("forward", "reverse")}
    chosen = []
    while len(chosen) < config.num_return and any(groups.values()):
        for group in groups.values():
            if group and len(chosen) < config.num_return:
                chosen.append(group.pop(0))
    result.primers = rank_primers(chosen, config)
    # Discover ordinary opposing primers on each biological allele template,
    # then pair them with the ARMS candidates. This avoids asking Primer3 to
    # evaluate a deliberately mismatched primer against a fabricated genome.
    for allele, allele_sequence in ((ref, reference), (alt, alternative)):
        allele_template = replace(template, sequence=allele_sequence)
        scan = design(allele_template, "scan", replace(config, num_return=max(50, config.num_return * 5)))
        for specific in (p for p in result.primers if p.allele == allele):
            opposite_orientation = "reverse" if specific.orientation == "forward" else "forward"
            opponents = [p for p in scan.primers if p.orientation == opposite_orientation
                         and p.binding is not None and specific.binding is not None
                         and (p.binding.start >= specific.binding.end if specific.orientation == "forward"
                              else p.binding.end <= specific.binding.start)]
            for opponent in opponents[:10]:
                left, right = (specific, opponent) if specific.orientation == "forward" else (opponent, specific)
                try:
                    pair = _pair(f"A{len(result.pairs) + 1}", left, right, allele_template, config)
                except ValueError:
                    continue
                pair.warnings.append("Allele discrimination and mismatch thermodynamics require experimental validation")
                result.pairs.append(pair)
    result.pairs.sort(key=lambda pair: (len(pair.forward.warnings) + len(pair.reverse.warnings),
                                        len(pair.warnings),
                                        pair.forward.score_components["tm_deviation"] +
                                        pair.reverse.score_components["tm_deviation"] +
                                        pair.score_components["tm_difference"], pair.id))
    pair_groups = {(allele, orientation): [] for allele in (ref, alt)
                   for orientation in ("forward", "reverse")}
    for pair in result.pairs:
        specific = pair.forward if pair.forward.allele else pair.reverse
        pair_groups[(specific.allele, specific.orientation)].append(pair)
    selected_pairs = []
    while len(selected_pairs) < config.num_return and any(pair_groups.values()):
        for group in pair_groups.values():
            if group and len(selected_pairs) < config.num_return:
                selected_pairs.append(group.pop(0))
    result.pairs = selected_pairs
    for index, pair in enumerate(result.pairs, 1):
        pair.rank = index
    if not result.primers:
        result.warnings.append("No allele-specific primers passed the filters")
    elif not result.pairs:
        result.warnings.append("No compatible opposing primers found")
    return result
