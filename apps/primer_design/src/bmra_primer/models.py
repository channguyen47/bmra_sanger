"""Coordinates are zero-based, half-open in the oriented template."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Interval:
    start: int
    end: int

    def __post_init__(self) -> None:
        if self.start < 0 or self.end <= self.start:
            raise ValueError("interval must have 0 <= start < end")

    @property
    def length(self) -> int:
        return self.end - self.start

    def contains(self, other: Interval) -> bool:
        return self.start <= other.start and other.end <= self.end


@dataclass(frozen=True)
class Template:
    name: str
    sequence: str
    chromosome: str | None = None
    genome_build: str | None = None
    genomic_start: int | None = None  # zero-based start of fetched forward-reference span
    strand: str = "+"

    def __post_init__(self) -> None:
        seq = "".join(self.sequence.split()).upper()
        if not seq or set(seq) - set("ACGTN"):
            raise ValueError("template must contain only A, C, G, T, or N")
        if self.strand not in ("+", "-"):
            raise ValueError("strand must be + or -")
        if self.chromosome and (not self.genome_build or self.genomic_start is None):
            raise ValueError("genomic templates require genome build and start")
        object.__setattr__(self, "sequence", seq)

    @property
    def span(self) -> Interval:
        return Interval(0, len(self.sequence))

    def genomic_interval(self, local: Interval) -> dict | None:
        if not self.chromosome or self.genomic_start is None:
            return None
        if self.strand == "+":
            start = self.genomic_start + local.start
            end = self.genomic_start + local.end
        else:
            start = self.genomic_start + len(self.sequence) - local.end
            end = self.genomic_start + len(self.sequence) - local.start
        return {"chromosome": self.chromosome, "build": self.genome_build,
                "start_1based": start + 1, "end_1based": end, "strand": self.strand}


@dataclass(frozen=True)
class DesignConfig:
    min_length: int = 18
    opt_length: int = 20
    max_length: int = 25
    min_tm: float = 57.0
    opt_tm: float = 60.0
    max_tm: float = 63.0
    min_gc: float = 20.0
    max_gc: float = 80.0
    gc_clamp: int = 0
    product_min: int = 80
    product_max: int = 500
    max_homopolymer: int = 4
    max_hairpin_tm: float = 45.0
    max_homodimer_tm: float = 45.0
    max_heterodimer_tm: float = 45.0
    max_pair_tm_diff: float = 3.0
    mv_conc: float = 50.0
    dv_conc: float = 1.5
    dntp_conc: float = 0.6
    dna_conc: float = 50.0
    num_return: int = 10

    def __post_init__(self) -> None:
        if not (1 <= self.min_length <= self.opt_length <= self.max_length):
            raise ValueError("primer lengths must satisfy min <= opt <= max")
        if not (0 < self.min_tm <= self.opt_tm <= self.max_tm):
            raise ValueError("Tm values must satisfy min <= opt <= max")
        if not (0 <= self.min_gc <= self.max_gc <= 100):
            raise ValueError("GC bounds must be between 0 and 100")
        if not (0 <= self.gc_clamp <= self.min_length):
            raise ValueError("GC clamp must be between 0 and minimum primer length")
        if not (1 <= self.product_min <= self.product_max):
            raise ValueError("product bounds must satisfy 1 <= min <= max")
        if self.max_homopolymer < 1 or self.num_return < 1:
            raise ValueError("homopolymer limit and return count must be positive")
        for key in ("mv_conc", "dv_conc", "dntp_conc", "dna_conc"):
            if getattr(self, key) < 0:
                raise ValueError(f"{key} must not be negative")

    def primer3_args(self) -> dict:
        return {
            "PRIMER_MIN_SIZE": self.min_length, "PRIMER_OPT_SIZE": self.opt_length,
            "PRIMER_MAX_SIZE": self.max_length, "PRIMER_MIN_TM": self.min_tm,
            "PRIMER_OPT_TM": self.opt_tm, "PRIMER_MAX_TM": self.max_tm,
            "PRIMER_MIN_GC": self.min_gc, "PRIMER_MAX_GC": self.max_gc,
            "PRIMER_GC_CLAMP": self.gc_clamp, "PRIMER_PRODUCT_SIZE_RANGE": [[self.product_min, self.product_max]],
            "PRIMER_MAX_POLY_X": self.max_homopolymer, "PRIMER_MAX_DIFF_TM": self.max_pair_tm_diff,
            "PRIMER_SALT_MONOVALENT": self.mv_conc, "PRIMER_SALT_DIVALENT": self.dv_conc,
            "PRIMER_DNTP_CONC": self.dntp_conc, "PRIMER_DNA_CONC": self.dna_conc,
            "PRIMER_NUM_RETURN": self.num_return,
            "PRIMER_THERMODYNAMIC_OLIGO_ALIGNMENT": 1,
            "PRIMER_THERMODYNAMIC_TEMPLATE_ALIGNMENT": 1,
        }


@dataclass
class Primer:
    id: str
    sequence: str
    orientation: str
    binding: Interval | None
    tm: float
    gc_percent: float
    gc_clamp: int
    hairpin_tm: float | None
    homodimer_tm: float | None
    primer3_penalty: float | None = None
    mismatch_from_3prime: int | None = None
    mismatch_base: str | None = None
    allele: str | None = None
    target_mismatches: int | None = None
    non_target_mismatches: int | None = None
    warnings: list[str] = field(default_factory=list)
    score_components: dict[str, float] = field(default_factory=dict)
    rank: int | None = None


@dataclass
class Pair:
    id: str
    forward: Primer
    reverse: Primer
    amplicon: Interval
    amplicon_sequence: str
    heterodimer_tm: float | None
    primer3_penalty: float | None = None
    warnings: list[str] = field(default_factory=list)
    score_components: dict[str, float] = field(default_factory=dict)
    rank: int | None = None


@dataclass
class DesignResult:
    mode: str
    template: Template | None
    primers: list[Primer] = field(default_factory=list)
    pairs: list[Pair] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    specificity_status: str = "not_screened"
    pair_compatibility: dict | None = None

    def to_dict(self) -> dict:
        result = asdict(self)
        if self.template:
            for primer in result["primers"]:
                binding = primer["binding"]
                primer["genomic_binding"] = self.template.genomic_interval(Interval(**binding)) if binding else None
                if primer["genomic_binding"]:
                    primer["genomic_binding"]["primer_sequence_strand"] = (
                        self.template.strand if primer["orientation"] == "forward"
                        else ("-" if self.template.strand == "+" else "+"))
            for pair in result["pairs"]:
                for key in ("forward", "reverse"):
                    binding = pair[key]["binding"]
                    pair[key]["genomic_binding"] = self.template.genomic_interval(Interval(**binding)) if binding else None
                    if pair[key]["genomic_binding"]:
                        pair[key]["genomic_binding"]["primer_sequence_strand"] = (
                            self.template.strand if key == "forward"
                            else ("-" if self.template.strand == "+" else "+"))
                pair["genomic_amplicon"] = self.template.genomic_interval(Interval(**pair["amplicon"]))
        return result
