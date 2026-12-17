"""App-owned HTTP adapter for the standalone primer engine."""

from __future__ import annotations

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .arms import allele_primers
from .cli import DEFAULT_REFERENCE_FASTA
from .engine import design, evaluate
from .models import DesignConfig, Interval, Template
from .output import pairs_csv
from .sequence import from_fasta_text, from_indexed_fasta, from_raw, one_based_interval
from .visualization import parse_variants_tsv, plot_result

PREFIX = "/api/primer_design/v1"
app = FastAPI(title="BMRA Primer Design", version="0.2.0",
              docs_url=f"{PREFIX}/docs", openapi_url=f"{PREFIX}/openapi.json")


class RangeInput(BaseModel):
    start: int = Field(ge=1)
    end: int = Field(ge=1)


class DesignRequest(BaseModel):
    mode: Literal["scan", "flanking", "internal", "anchored", "allele-specific", "evaluate"] = "flanking"
    source_type: Literal["genomic", "sequence", "fasta", "none"] = "genomic"
    sequence: str | None = None
    fasta: str | None = None
    chromosome: str | None = None
    genomic_range: RangeInput | None = None
    strand: Literal["+", "-"] = "+"
    target: RangeInput | None = None
    left_window: RangeInput | None = None
    right_window: RangeInput | None = None
    excluded: list[RangeInput] = Field(default_factory=list, max_length=20)
    anchor: str | None = None
    anchor_orientation: Literal["forward", "reverse"] = "forward"
    primers: list[str] = Field(default_factory=list, max_length=20)
    snp_position: int | None = Field(default=None, ge=1)
    ref: str | None = None
    alt: str | None = None
    variants_tsv: str | None = None
    variant_coordinates: Literal["local", "genomic"] | None = None
    plot_title: str | None = Field(default=None, max_length=150)
    settings: dict[str, Any] = Field(default_factory=dict)


def _reference_path() -> Path:
    return Path(os.environ.get("BMRA_PRIMER_REFERENCE", DEFAULT_REFERENCE_FASTA))


def _build() -> str:
    return os.environ.get("BMRA_PRIMER_BUILD", "GRCh38")


def _max_template_bases() -> int:
    return int(os.environ.get("BMRA_PRIMER_MAX_TEMPLATE_BASES", "10000"))


def _source(payload: DesignRequest) -> Template | None:
    if payload.source_type == "none":
        if payload.mode != "evaluate":
            raise ValueError("a template is required for design")
        return None
    if payload.source_type == "sequence":
        if not payload.sequence:
            raise ValueError("enter a DNA sequence")
        template = from_raw(payload.sequence)
    elif payload.source_type == "fasta":
        if not payload.fasta:
            raise ValueError("paste or upload a FASTA record")
        template = from_fasta_text(payload.fasta)
    else:
        if not payload.chromosome or payload.genomic_range is None:
            raise ValueError("chromosome and genomic range are required")
        if payload.genomic_range.end < payload.genomic_range.start:
            raise ValueError("genomic range end must follow start")
        if payload.genomic_range.end - payload.genomic_range.start + 1 > _max_template_bases():
            raise ValueError(f"genomic range exceeds {_max_template_bases():,} bases")
        template = from_indexed_fasta(_reference_path(), payload.chromosome,
                                      payload.genomic_range.start, payload.genomic_range.end,
                                      _build(), payload.strand)
    if len(template.sequence) > _max_template_bases():
        raise ValueError(f"template exceeds {_max_template_bases():,} bases")
    return template


def _interval(value: RangeInput | None, template: Template | None) -> Interval | None:
    if value is None:
        return None
    if template is None:
        raise ValueError("a template is required for coordinates")
    return one_based_interval(value.start, value.end, template)


def _run(payload: DesignRequest) -> dict:
    if len(payload.settings) > 30:
        raise ValueError("too many design settings")
    config = DesignConfig(**payload.settings)
    if config.num_return > 50 or config.max_length > 60:
        raise ValueError("API limit: num_return <= 50 and max_length <= 60")
    template = _source(payload)
    target = _interval(payload.target, template)
    if payload.mode == "evaluate":
        if not payload.primers:
            raise ValueError("enter at least one primer")
        result = evaluate(payload.primers, template, config)
    elif payload.mode == "allele-specific":
        if payload.snp_position is None or not payload.ref or not payload.alt:
            raise ValueError("allele-specific design needs SNP position, REF, and ALT")
        result = allele_primers(template, payload.snp_position - 1,
                                payload.ref, payload.alt, config)
    else:
        result = design(template, payload.mode, config, target,
                        _interval(payload.left_window, template),
                        _interval(payload.right_window, template),
                        [_interval(region, template) for region in payload.excluded],
                        payload.anchor, payload.anchor_orientation)
    if payload.variants_tsv and template is None:
        raise ValueError("variants require a template")
    if payload.variants_tsv and len(payload.variants_tsv) > 100_000:
        raise ValueError("variant track exceeds 100,000 characters")
    variants = parse_variants_tsv(payload.variants_tsv, template,
                                  payload.variant_coordinates or
                                  ("genomic" if template.chromosome else "local")) if payload.variants_tsv else []
    with TemporaryDirectory(prefix="bmra-primer-plot-") as directory:
        figure = Path(directory) / "plot.svg"
        plot_result(result, figure, variants, target, payload.plot_title, max_lanes=15)
        svg = figure.read_text(encoding="utf-8")
    return {"result": result.to_dict(), "pairs_csv": pairs_csv(result), "plot_svg": svg}


@app.get(f"{PREFIX}/health/live")
def live() -> dict:
    return {"status": "live"}


@app.get(f"{PREFIX}/health/ready")
def ready() -> dict:
    reference = _reference_path()
    index = Path(str(reference) + ".fai")
    if not reference.is_file() or not index.is_file() or not os.access(reference, os.R_OK) or not os.access(index, os.R_OK):
        raise HTTPException(status_code=503, detail="configured reference FASTA or index is unavailable")
    return {"status": "ready", "genome_build": _build()}


@app.get(f"{PREFIX}/config")
def config() -> dict:
    return {"genome_build": _build(), "max_template_bases": _max_template_bases(),
            "reference_available": _reference_path().is_file() and Path(str(_reference_path()) + ".fai").is_file()}


@app.post(f"{PREFIX}/design")
def design_endpoint(payload: DesignRequest) -> dict:
    try:
        return _run(payload)
    except (ValueError, TypeError, RuntimeError, OSError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
