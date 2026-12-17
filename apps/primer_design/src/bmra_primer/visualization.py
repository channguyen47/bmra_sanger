"""Offline Matplotlib tracks for variants, targets, primers, and amplicons."""

from __future__ import annotations

import csv
from io import StringIO
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .models import DesignResult, Interval, Primer, Template


@dataclass(frozen=True)
class Variant:
    """A zero-based position in the oriented template."""

    position: int
    label: str = ""
    important: bool = False


def _local_position(position_1based: int, template: Template, coordinates: str) -> int:
    if coordinates == "local":
        position = position_1based - 1
    elif coordinates == "genomic":
        if template.genomic_start is None:
            raise ValueError("genomic variants require a reference-backed template")
        position = (position_1based - template.genomic_start - 1 if template.strand == "+"
                    else template.genomic_start + len(template.sequence) - position_1based)
    else:
        raise ValueError("variant coordinates must be local or genomic")
    if not 0 <= position < len(template.sequence):
        raise ValueError(f"variant position {position_1based} is outside the template")
    return position


def read_variants(path: str | Path, template: Template, coordinates: str = "local") -> list[Variant]:
    """Read TSV with position and optional label/important columns."""
    return parse_variants_tsv(Path(path).read_text(encoding="utf-8-sig"), template, coordinates)


def parse_variants_tsv(contents: str, template: Template, coordinates: str = "local") -> list[Variant]:
    """Parse a variant track without requiring a temporary file."""
    variants = []
    with StringIO(contents.lstrip("\ufeff"), newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if not reader.fieldnames or "position" not in reader.fieldnames:
            raise ValueError("variants TSV requires a position column")
        for number, row in enumerate(reader, 2):
            try:
                position = int(row["position"])
            except (ValueError, TypeError) as exc:
                raise ValueError(f"invalid variant position on line {number}") from exc
            important = (row.get("important") or "").strip().lower()
            if important not in ("", "0", "1", "false", "true", "no", "yes"):
                raise ValueError(f"invalid important value on line {number}")
            variants.append(Variant(_local_position(position, template, coordinates),
                                    (row.get("label") or "").strip(),
                                    important in ("1", "true", "yes")))
    return variants


def _base_x(template: Template, position: int) -> int:
    if template.genomic_start is None:
        return position + 1
    if template.strand == "+":
        return template.genomic_start + position + 1
    return template.genomic_start + len(template.sequence) - position


def _interval_x(template: Template, interval: Interval) -> tuple[int, int]:
    return tuple(sorted((_base_x(template, interval.start),
                         _base_x(template, interval.end - 1))))


def _primer_endpoints(template: Template, primer: Primer) -> tuple[int, int]:
    assert primer.binding is not None
    five_prime = primer.binding.start if primer.orientation == "forward" else primer.binding.end - 1
    three_prime = primer.binding.end - 1 if primer.orientation == "forward" else primer.binding.start
    return _base_x(template, five_prime), _base_x(template, three_prime)


def plot_result(result: DesignResult, path: str | Path, variants: list[Variant] | None = None,
                target: Interval | None = None, title: str | None = None,
                max_lanes: int = 12, dpi: int = 160) -> Path:
    """Write a PNG, SVG, or PDF track figure. Returns its path."""
    if "MPLCONFIGDIR" not in os.environ:
        config_parent = Path.home() / ".config"
        if not os.access(config_parent, os.W_OK):
            cache = Path(tempfile.gettempdir()) / f"bmra-primer-mpl-{os.getuid()}"
            cache.mkdir(exist_ok=True)
            os.environ["MPLCONFIGDIR"] = str(cache)
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D
    from matplotlib.patches import FancyArrowPatch
    from matplotlib.ticker import FuncFormatter, MaxNLocator

    path = Path(path)
    if path.suffix.lower() not in (".png", ".svg", ".pdf"):
        raise ValueError("plot path must end in .png, .svg, or .pdf")
    if max_lanes < 1:
        raise ValueError("max_lanes must be positive")
    variants = list(variants or [])
    template = result.template
    if template is None:
        figure = Figure(figsize=(12, 5), layout="constrained", facecolor="white")
        axis = figure.subplots()
        axis.axis("off")
        axis.set_title(title or "Primer evaluation", fontsize=17, pad=20)
        axis.text(0.5, 0.85, "No template supplied: binding and variant tracks unavailable",
                  ha="center", transform=axis.transAxes, color="#555555")
        rows = [[p.id, p.sequence, f"{p.tm:.1f} °C", f"{p.gc_percent:.1f}%"]
                for p in result.primers[:max_lanes]]
        if rows:
            table = axis.table(cellText=rows, colLabels=["Candidate", "Sequence (5′→3′)", "Tm", "GC"],
                               loc="center", cellLoc="center", colWidths=[0.15, 0.45, 0.2, 0.2])
            table.auto_set_font_size(False)
            table.set_fontsize(10)
            table.scale(1, 1.6)
        else:
            axis.text(0.5, 0.5, "No primer candidates", ha="center", transform=axis.transAxes)
    else:
        if any(not 0 <= variant.position < len(template.sequence) for variant in variants):
            raise ValueError("variant outside template")
        if target and not template.span.contains(target):
            raise ValueError("target outside template")
        # A SNP is itself a highlighted variant even if no TSV is supplied.
        if result.mode == "allele-specific":
            snp_positions = {p.binding.end - 1 if p.orientation == "forward" else p.binding.start
                             for p in result.primers if p.allele and p.binding}
            for position in snp_positions:
                if not any(v.position == position for v in variants):
                    variants.append(Variant(position, "Target SNP", True))
        lanes = result.pairs[:max_lanes] if result.pairs else [
            p for p in result.primers if p.binding][:max_lanes]
        figure = Figure(figsize=(14, max(6.5, 5.3 + 0.32 * len(lanes))),
                        facecolor="#f8fbfa", layout="constrained")
        FigureCanvasAgg(figure)
        grid = figure.add_gridspec(4, 1, height_ratios=[1.4, 0.7, 0.7, max(2.5, 0.34 * len(lanes))],
                                   hspace=0.08)
        axes = [figure.add_subplot(grid[0])]
        axes.extend(figure.add_subplot(grid[index], sharex=axes[0]) for index in range(1, 4))
        density_axis, variants_axis, important_axis, primer_axis = axes
        if title is None:
            span = (f"{template.chromosome}:{template.genomic_start + 1:,}-"
                    f"{template.genomic_start + len(template.sequence):,} ({template.genome_build})"
                    if template.chromosome else f"{template.name} · {len(template.sequence):,} bp")
            title = f"{result.mode.replace('-', ' ').title()} primer track\n{span}"
        figure.suptitle(title, x=0.07, ha="left", fontsize=16, fontweight="bold", color="#17384a")
        figure.legend(handles=[
            Line2D([0], [0], color="#098e93", lw=3, marker=">", markersize=8, label="Forward 5′→3′"),
            Line2D([0], [0], color="#df6d50", lw=3, marker="<", markersize=8, label="Reverse 5′→3′"),
        ], loc="upper right", bbox_to_anchor=(0.97, 0.99), ncol=2, frameon=False,
            fontsize=9, labelcolor="#315767")
        x_min, x_max = sorted((_base_x(template, 0), _base_x(template, len(template.sequence) - 1)))
        padding = max(3, (x_max - x_min) * 0.025)
        for axis in axes:
            axis.set_facecolor("#ffffff")
            axis.set_xlim(x_min - padding, x_max + padding)
            axis.grid(axis="x", color="#e3eceb", linewidth=0.8)
            axis.set_axisbelow(True)
            axis.spines[["top", "right", "left", "bottom"]].set_visible(False)
            axis.tick_params(axis="y", left=False, labelleft=False)
            axis.tick_params(axis="x", colors="#56717c", length=0)
        xs = [_base_x(template, variant.position) for variant in variants]
        if xs:
            density_axis.hist(xs, bins=min(60, max(12, len(template.sequence) // 15)),
                              range=(x_min - 0.5, x_max + 0.5), color="#76b5b3", edgecolor="white")
        else:
            density_axis.text(0.5, 0.5, "No variants supplied", ha="center", va="center",
                              transform=density_axis.transAxes, color="#7a8490")
        density_axis.set_ylabel("DENSITY", rotation=0, ha="right", va="center", labelpad=28,
                                color="#58747e", fontsize=9, fontweight="bold")
        density_axis.set_ylim(bottom=0)
        variants_axis.axhline(0.5, color="#a5c7d5", lw=1.2)
        if xs:
            variants_axis.vlines(xs, 0.25, 0.75, color="#3186a0", linewidth=1.5)
        variants_axis.set_ylim(0, 1)
        variants_axis.set_ylabel("ALL VARIANTS", rotation=0, ha="right", va="center", labelpad=28,
                                  color="#58747e", fontsize=9, fontweight="bold")
        important_axis.axhline(0.5, color="#a5c7d5", lw=1.2)
        highlighted = [v for v in variants if v.important]
        for variant in highlighted:
            x = _base_x(template, variant.position)
            important_axis.plot(x, 0.5, "o", color="#df6d50", markersize=7,
                                markeredgecolor="white", markeredgewidth=1, zorder=3)
            if variant.label:
                important_axis.annotate(variant.label, (x, 0.5), (0, 9),
                                        textcoords="offset points", ha="center", fontsize=8,
                                        color="#a74a38", fontweight="bold")
        if target:
            first, last = _interval_x(template, target)
            important_axis.axvspan(first, last, color="#f5c875", alpha=0.4)
            primer_axis.axvspan(first, last, color="#f5c875", alpha=0.12, zorder=1)
            if not highlighted:
                important_axis.text((first + last) / 2, 0.52, "Target", ha="center", va="bottom", fontsize=9)
        important_axis.set_ylim(0, 1)
        important_axis.set_ylabel("IMPORTANT", rotation=0, ha="right", va="center", labelpad=28,
                                   color="#58747e", fontsize=9, fontweight="bold")
        primer_axis.set_ylabel("PRIMERS", rotation=0, ha="right", va="center", labelpad=28,
                                color="#58747e", fontsize=9, fontweight="bold")
        for lane_number, item in enumerate(lanes):
            y = len(lanes) - lane_number
            primer_axis.axhline(y, color="#e7efef", lw=0.9)
            primers = (item.forward, item.reverse) if hasattr(item, "forward") else (item,)
            if hasattr(item, "amplicon"):
                first, last = _interval_x(template, item.amplicon)
                primer_axis.plot([first, last], [y, y], color="#9db3bd", lw=1.4, zorder=2)
            for primer in primers:
                if primer.binding is None:
                    continue
                five, three = _primer_endpoints(template, primer)
                color = "#098e93" if primer.orientation == "forward" else "#df6d50"
                primer_axis.add_patch(FancyArrowPatch((five, y), (three, y),
                                      arrowstyle="-|>", mutation_scale=12,
                                      linewidth=2.4, color=color, zorder=4))
            primer_axis.text(0.005, y, item.id, transform=primer_axis.get_yaxis_transform(),
                             ha="left", va="bottom", fontsize=8, color="#476573", fontweight="bold")
        if not lanes:
            primer_axis.text(0.5, 0.5, "No binding locations", transform=primer_axis.transAxes,
                             ha="center", va="center", color="#7a8490")
        primer_axis.set_ylim(0.4, max(1.6, len(lanes) + 0.8))
        primer_axis.set_xlabel("Genomic position (1-based)" if template.chromosome else
                               "Template position (1-based)", fontsize=11, color="#315767")
        primer_axis.xaxis.set_major_locator(MaxNLocator(nbins=6, integer=True))
        primer_axis.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:,.0f}"))
        for axis in axes[:-1]:
            axis.tick_params(axis="x", labelbottom=False)
        figure.text(0.99, 0.01, f"{len(result.pairs)} pairs · {len(result.primers)} primers · "
                    f"specificity: {result.specificity_status}", ha="right", fontsize=8,
                    color="#667181")
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=dpi, facecolor="white")
    return path
