import csv
from io import StringIO

import pytest
from fastapi import HTTPException

from bmra_primer.api import DesignRequest, RangeInput, _run, app, design_endpoint, ready
from bmra_primer.engine import design
from bmra_primer.models import DesignConfig, Interval, Template
from bmra_primer.output import pairs_csv
from bmra_primer.sequence import from_fasta_text


def test_api_returns_paired_csv_and_svg():
    from pathlib import Path

    sequence = from_fasta_text((Path(__file__).parents[1] / "examples/example.fa").read_text()).sequence
    response = _run(DesignRequest(mode="flanking", source_type="sequence", sequence=sequence,
                                  target=RangeInput(start=220, end=240)))
    pairs = response["result"]["pairs"]
    rows = list(csv.DictReader(StringIO(response["pairs_csv"])))
    assert len(rows) == len(pairs) > 0
    assert rows[0]["forward_5to3"] == pairs[0]["forward"]["sequence"]
    assert rows[0]["reverse_5to3"] == pairs[0]["reverse"]["sequence"]
    assert int(rows[0]["amplicon_bp"]) == pairs[0]["amplicon"]["end"] - pairs[0]["amplicon"]["start"]
    assert "<svg" in response["plot_svg"]


def test_pair_csv_includes_genomic_amplicon_coordinates():
    from pathlib import Path

    sequence = from_fasta_text((Path(__file__).parents[1] / "examples/example.fa").read_text()).sequence
    template = Template("example", sequence, chromosome="chr20", genome_build="GRCh38",
                        genomic_start=44_427_908, strand="-")
    result = design(template, "flanking", DesignConfig(), Interval(219, 240))
    row = next(csv.DictReader(StringIO(pairs_csv(result))))
    genomic = template.genomic_interval(result.pairs[0].amplicon)
    assert row["chromosome"] == "chr20"
    assert row["genome_build"] == "GRCh38"
    assert int(row["genomic_amplicon_start_1based"]) == genomic["start_1based"]
    assert int(row["genomic_amplicon_end_1based"]) == genomic["end_1based"]


def test_api_rejects_invalid_target_and_large_interval():
    with pytest.raises(HTTPException) as error:
        design_endpoint(DesignRequest(mode="flanking", source_type="sequence", sequence="ACGT" * 30,
                                      target=RangeInput(start=200, end=210)))
    assert error.value.status_code == 422
    with pytest.raises(HTTPException) as error:
        design_endpoint(DesignRequest(mode="scan", source_type="genomic", chromosome="chr1",
                                      genomic_range=RangeInput(start=1, end=10001)))
    assert error.value.status_code == 422


def test_ready_checks_configured_reference(tmp_path, monkeypatch):
    fasta = tmp_path / "ref.fa"
    fasta.write_text(">chr1\nACGT\n")
    index = tmp_path / "ref.fa.fai"
    index.write_text("chr1\t4\t6\t4\t5\n")
    monkeypatch.setenv("BMRA_PRIMER_REFERENCE", str(fasta))
    assert ready()["status"] == "ready"
    index.unlink()
    with pytest.raises(HTTPException) as error:
        ready()
    assert error.value.status_code == 503


def test_http_route_is_registered():
    assert any(route.path == "/api/primer_design/v1/design" and "POST" in route.methods
               for route in app.routes)
