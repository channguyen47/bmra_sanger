"""Primer3 thermodynamic adapter; concentrations use Primer3 units (mM, nM)."""

from __future__ import annotations

from .models import DesignConfig


def _primer3():
    try:
        import primer3
    except ImportError as exc:
        raise RuntimeError("primer3-py is required; install with pip install -e apps/primer_design") from exc
    return primer3


def design_primers(seq_args: dict, config: DesignConfig, extra_args: dict | None = None) -> dict:
    args = config.primer3_args()
    args.update(extra_args or {})
    return _primer3().bindings.design_primers(seq_args, args)


def primer_metrics(sequence: str, config: DesignConfig) -> dict:
    p3 = _primer3()
    conc = {"mv_conc": config.mv_conc, "dv_conc": config.dv_conc,
            "dntp_conc": config.dntp_conc, "dna_conc": config.dna_conc}
    return {"tm": float(p3.calc_tm(sequence, **conc)),
            "hairpin_tm": float(p3.calc_hairpin(sequence, **conc).tm),
            "homodimer_tm": float(p3.calc_homodimer(sequence, **conc).tm)}


def heterodimer_tm(left: str, right: str, config: DesignConfig) -> float:
    p3 = _primer3()
    return float(p3.calc_heterodimer(left, right, mv_conc=config.mv_conc,
                                    dv_conc=config.dv_conc, dntp_conc=config.dntp_conc,
                                    dna_conc=config.dna_conc).tm)
