"""Command line interface. Public intervals are one-based and inclusive."""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import fields
from pathlib import Path

from .arms import allele_primers
from .engine import design, evaluate
from .models import DesignConfig, Interval, Template
from .output import binding_map, pairs_csv, write_result
from .sequence import from_fasta, from_indexed_fasta, from_raw, one_based_interval
from .visualization import plot_result, read_variants

DEFAULT_REFERENCE_FASTA = Path("/media/chnguyen47/BMRA_SSD/ref/hg38/hg38.fa")


def _interval(value: str, template: Template) -> Interval:
    try:
        first, last = map(int, value.split(":"))
    except (ValueError, TypeError) as exc:
        raise ValueError("interval must be START:END (one-based inclusive)") from exc
    return one_based_interval(first, last, template)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="bmra-primer", description="Offline Primer3 PCR primer design")
    parser.add_argument("mode", choices=("scan", "flanking", "internal", "anchored", "allele-specific", "evaluate"))
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--sequence", help="raw DNA sequence")
    source.add_argument("--fasta", help="FASTA file")
    source.add_argument("--reference", help="override the default indexed GRCh38 FASTA")
    parser.add_argument("--record-id", help="record ID in a multi-record FASTA")
    parser.add_argument("--chromosome")
    parser.add_argument("--range", dest="genomic_range", help="genomic START:END, one-based inclusive")
    parser.add_argument("--build", help="genome build label; defaults to GRCh38 for the default reference")
    parser.add_argument("--strand", choices=("+", "-"), default="+")
    parser.add_argument("--target", help="template START:END, one-based inclusive")
    parser.add_argument("--left-window", help="allowed forward primer binding START:END")
    parser.add_argument("--right-window", help="allowed reverse primer binding START:END")
    parser.add_argument("--exclude", action="append", default=[], help="excluded START:END; repeatable")
    parser.add_argument("--anchor", help="existing primer for anchored mode")
    parser.add_argument("--anchor-orientation", choices=("forward", "reverse"), default="forward")
    parser.add_argument("--primer", action="append", default=[], help="existing primer for evaluate; repeatable")
    parser.add_argument("--snp", type=int, help="SNP position in template, one-based")
    parser.add_argument("--ref", help="reference allele")
    parser.add_argument("--alt", help="alternate allele")
    parser.add_argument("--config", help="JSON config with DesignConfig field names")
    for setting in fields(DesignConfig):
        parser.add_argument("--" + setting.name.replace("_", "-"),
                            dest="config_" + setting.name,
                            type=int if isinstance(setting.default, int) else float,
                            default=None, help=f"override {setting.name} from config")
    parser.add_argument("--out", required=True, help="output JSON, TSV, or CSV path")
    parser.add_argument("--format", choices=("json", "tsv", "csv"), default="json")
    parser.add_argument("--pairs-csv", help="optional one-row-per-pair CSV with forward and reverse sequences")
    parser.add_argument("--map", dest="map_path", help="optional text binding map output")
    parser.add_argument("--variants", help="local TSV with position, label, important columns")
    parser.add_argument("--variant-coordinates", choices=("local", "genomic"),
                        help="position column system; defaults to genomic for reference input, local otherwise")
    parser.add_argument("--plot", help="figure path (.png, .svg, or .pdf); defaults to output stem + .png")
    parser.add_argument("--plot-title", help="custom figure title")
    parser.add_argument("--plot-max-lanes", type=int, default=12)
    return parser


def _template(args: argparse.Namespace) -> Template | None:
    if args.sequence:
        return from_raw(args.sequence)
    if args.fasta:
        return from_fasta(args.fasta, args.record_id)
    if args.reference or args.chromosome or args.genomic_range:
        if not (args.chromosome and args.genomic_range):
            raise ValueError("reference input requires --chromosome and --range")
        reference = Path(args.reference or os.environ.get("BMRA_PRIMER_REFERENCE", DEFAULT_REFERENCE_FASTA))
        build = args.build or ("GRCh38" if reference == DEFAULT_REFERENCE_FASTA
                               else os.environ.get("BMRA_PRIMER_BUILD"))
        if not build:
            raise ValueError("custom reference requires --build or BMRA_PRIMER_BUILD")
        if not reference.is_file():
            raise ValueError(f"reference FASTA not found: {reference}")
        try:
            start, end = map(int, args.genomic_range.split(":"))
        except ValueError as exc:
            raise ValueError("--range must be START:END") from exc
        return from_indexed_fasta(reference, args.chromosome, start, end, build, args.strand)
    return None


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = json.loads(Path(args.config).read_text()) if args.config else {}
        if not isinstance(settings, dict):
            raise ValueError("config must be a JSON object")
        settings.update({setting.name: value for setting in fields(DesignConfig)
                         if (value := getattr(args, "config_" + setting.name)) is not None})
        config = DesignConfig(**settings)
        template = _template(args)
        if args.mode != "evaluate" and template is None:
            raise ValueError("design requires --sequence, --fasta, or --reference")
        target = _interval(args.target, template) if args.target and template else None
        if args.mode == "evaluate":
            if not args.primer:
                raise ValueError("evaluate requires at least one --primer")
            result = evaluate(args.primer, template, config)
        elif args.mode == "allele-specific":
            if args.snp is None or not args.ref or not args.alt:
                raise ValueError("allele-specific requires --snp, --ref, and --alt")
            result = allele_primers(template, args.snp - 1, args.ref, args.alt, config)
        else:
            result = design(template, args.mode, config, target,
                            _interval(args.left_window, template) if args.left_window else None,
                            _interval(args.right_window, template) if args.right_window else None,
                            [_interval(value, template) for value in args.exclude],
                            args.anchor, args.anchor_orientation)
        if args.variants and template is None:
            raise ValueError("variant tracks require a template")
        variants = read_variants(args.variants, template, args.variant_coordinates or
                                 ("genomic" if template and template.chromosome else "local")) if args.variants else []
        plot_path = Path(args.plot) if args.plot else Path(args.out).with_suffix(".png")
        if plot_path.resolve() == Path(args.out).resolve():
            raise ValueError("plot and data output paths must differ")
        plot_result(result, plot_path, variants, target, args.plot_title, args.plot_max_lanes)
        write_result(result, args.out, args.format)
        if args.pairs_csv:
            Path(args.pairs_csv).write_text(pairs_csv(result), encoding="utf-8")
        if args.map_path:
            Path(args.map_path).write_text(binding_map(result) + "\n")
        print(f"{result.mode}: {len(result.primers)} primers, {len(result.pairs)} pairs -> {args.out}; plot -> {plot_path}")
        return 0
    except (ValueError, TypeError, RuntimeError, OSError, KeyError) as exc:
        print(f"bmra-primer: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
