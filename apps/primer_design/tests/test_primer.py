import json
import random

import pytest

from bmra_primer.arms import allele_primers, mismatch_count
from bmra_primer.cli import _template, build_parser, main
from bmra_primer.engine import design, evaluate
from bmra_primer.models import DesignConfig, Interval, Template
from bmra_primer.sequence import from_fasta, from_indexed_fasta, reverse_complement
from bmra_primer.visualization import _primer_endpoints, read_variants


@pytest.fixture
def template():
    rng = random.Random(42)
    return Template("example", "".join(rng.choice("ACGT") for _ in range(500)))


def test_reverse_complement_and_genomic_mapping():
    assert reverse_complement("ACGTT") == "AACGT"
    positive = Template("x", "ACGTT", "chr1", "GRCh38", 100, "+")
    negative = Template("x", "AACGT", "chr1", "GRCh38", 100, "-")
    assert positive.genomic_interval(Interval(0, 2))["start_1based"] == 101
    assert negative.genomic_interval(Interval(0, 2))["start_1based"] == 104
    assert negative.genomic_interval(Interval(0, 2))["end_1based"] == 105


def test_indexed_fasta_negative_strand(tmp_path):
    fasta = tmp_path / "ref.fa"
    fasta.write_bytes(b">chr1\nACGTT\nGCAAA\n")
    (tmp_path / "ref.fa.fai").write_text("chr1\t10\t6\t5\t6\n")
    record = from_indexed_fasta(fasta, "chr1", 2, 8, "GRCh38", "-")
    assert record.sequence == reverse_complement("CGTTGCA")
    assert record.genomic_interval(Interval(0, 2))["start_1based"] == 7


def test_default_reference_for_genomic_request(tmp_path, monkeypatch):
    import bmra_primer.cli as cli

    fasta = tmp_path / "hg38.fa"
    fasta.write_bytes(b">chr1\nACGTT\nGCAAA\n")
    (tmp_path / "hg38.fa.fai").write_text("chr1\t10\t6\t5\t6\n")
    monkeypatch.setattr(cli, "DEFAULT_REFERENCE_FASTA", fasta)
    monkeypatch.delenv("BMRA_PRIMER_REFERENCE", raising=False)
    monkeypatch.delenv("BMRA_PRIMER_BUILD", raising=False)
    args = build_parser().parse_args(["scan", "--chromosome", "chr1", "--range", "2:8",
                                      "--out", str(tmp_path / "result.json")])
    record = _template(args)
    assert record.sequence == "CGTTGCA"
    assert record.genome_build == "GRCh38"
    assert record.genomic_start == 1
    assert _template(build_parser().parse_args(["evaluate", "--out", str(tmp_path / "x.json")])) is None


def test_fasta_record_selection_and_invalid_inputs(tmp_path):
    fasta = tmp_path / "two.fa"
    fasta.write_text(">one\nACGT\n>two\nGGCC\n")
    with pytest.raises(ValueError, match="exactly one"):
        from_fasta(fasta)
    assert from_fasta(fasta, "two").sequence == "GGCC"
    with pytest.raises(ValueError, match="REF"):
        allele_primers(Template("x", "ACGT" * 30), 10, "A", "T", DesignConfig())


def test_scan_and_pair_modes(template):
    scan = design(template, "scan")
    assert scan.primers and not scan.pairs
    flanking = design(template, "flanking", target=Interval(219, 240))
    assert flanking.pairs
    for pair in flanking.pairs:
        assert pair.forward.binding.end <= 219
        assert pair.reverse.binding.start >= 240
        assert pair.amplicon_sequence == template.sequence[pair.amplicon.start:pair.amplicon.end]
        assert pair.forward.sequence == template.sequence[pair.forward.binding.start:pair.forward.binding.end]
        assert pair.reverse.sequence == reverse_complement(
            template.sequence[pair.reverse.binding.start:pair.reverse.binding.end])
    internal = design(template, "internal", target=Interval(99, 400))
    assert internal.pairs
    assert all(99 <= p.amplicon.start and p.amplicon.end <= 400 for p in internal.pairs)


def test_allele_specific_orientation_and_mismatch(template):
    pos = 229
    ref = template.sequence[pos]
    alt = next(base for base in "ACGT" if base != ref)
    result = allele_primers(template, pos, ref, alt, DesignConfig(num_return=16))
    assert {(p.allele, p.orientation) for p in result.primers} == {
        (ref, "forward"), (ref, "reverse"), (alt, "forward"), (alt, "reverse")}
    for primer in result.primers:
        assert primer.target_mismatches == (1 if primer.mismatch_from_3prime else 0)
        assert primer.non_target_mismatches == primer.target_mismatches + 1
        assert primer.binding.end == pos + 1 if primer.orientation == "forward" else primer.binding.start == pos
    assert result.pairs
    assert {(p.forward.allele or p.reverse.allele) for p in result.pairs} == {ref, alt}
    for pair in result.pairs:
        assert pair.forward.binding.end <= pair.reverse.binding.start
        assert pair.amplicon.start <= pos < pair.amplicon.end
        expected = (template.sequence if pair.forward.allele == ref or pair.reverse.allele == ref
                    else template.sequence[:pos] + alt + template.sequence[pos + 1:])
        assert pair.amplicon_sequence == expected[pair.amplicon.start:pair.amplicon.end]


def test_evaluate_and_cli_json(tmp_path, template):
    scan = design(template, "scan")
    primer = next(p for p in scan.primers if p.orientation == "forward")
    result = evaluate([primer.sequence], template)
    assert any(p.binding == primer.binding and p.target_mismatches == 0 for p in result.primers)
    pair_metrics = evaluate(["ACGTACGTACGTACGTACGT", "TGCAAGCTTGCAAGCTTGCA"])
    assert pair_metrics.pair_compatibility is not None
    output = tmp_path / "output.json"
    assert main(["scan", "--sequence", template.sequence, "--out", str(output)]) == 0
    data = json.loads(output.read_text())
    assert data["mode"] == "scan" and data["specificity_status"] == "not_screened"
    assert output.with_suffix(".png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert main(["scan", "--sequence", template.sequence, "--num-return", "3",
                 "--out", str(output)]) == 0
    assert len(json.loads(output.read_text())["primers"]) == 6


def test_variant_coordinates_and_reverse_direction(tmp_path):
    template = Template("chr1:101-110", "TTTGC AACGT".replace(" ", ""),
                        "chr1", "GRCh38", 100, "-")
    variants = tmp_path / "variants.tsv"
    variants.write_text("position\tlabel\timportant\n110\tSNP\t1\n103\t\t0\n")
    loaded = read_variants(variants, template, "genomic")
    assert [(variant.position, variant.important) for variant in loaded] == [(0, True), (7, False)]
    primer = evaluate(["TTTGCAACGT"], template).primers[0]
    assert primer.orientation == "forward"
    assert _primer_endpoints(template, primer) == (110, 101)
    variants.write_text("position\n111\n")
    with pytest.raises(ValueError, match="outside"):
        read_variants(variants, template, "genomic")
