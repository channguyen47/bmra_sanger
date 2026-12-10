from pathlib import Path
import asyncio

from starlette.requests import Request
from starlette.responses import PlainTextResponse

from sanger_query.api import intranet_only
from sanger_query.alignment import align_to_reference
from sanger_query.editor import add_feature
from sanger_query.models import Feature, SequenceRecord
from sanger_query.sequence_io import parse_upload
from sanger_query.storage import import_file, list_records, save_record


def test_ape_reference_annotations():
    path = Path(__file__).resolve().parents[1] / "data/reference/HNF1A_CDS2.ape"
    record = parse_upload(path.name, path.read_bytes())[0]
    assert len(record.sequence) == 1896
    assert len(record.features) == 5
    assert any(feature.start == 79 and "rs1169288" in feature.label for feature in record.features)


def test_add_feature_keeps_original_record():
    original = SequenceRecord(name="ref", sequence="ACGT")
    edited = add_feature(original, Feature(start=2, end=3, label="site"))
    assert original.features == []
    assert edited.features[0].start == 2


def test_reverse_complement_alignment():
    reference = SequenceRecord(name="ref", sequence="AAAACCCGTTAGGGG")
    query = SequenceRecord(name="reverse", sequence="TAACGGG")
    result = align_to_reference(reference, [query])
    row = result.rows[0]
    assert row.orientation == "reverse_complement"
    assert row.reference_start == 5
    assert row.reference_end == 11
    assert "CCCGTTA" in row.aligned_reference
    assert row.aligned_reference.replace("-", "") == reference.sequence
    assert row.aligned_query.replace("-", "") == "CCCGTTA"


def test_alignment_retains_both_overhangs_and_partial_ends():
    reference = SequenceRecord(name="ref", sequence="TTTACGTAAA")
    query = SequenceRecord(name="read", sequence="GGACGTCC")
    row = align_to_reference(reference, [query]).rows[0]
    assert row.orientation == "forward"
    assert row.aligned_reference.replace("-", "") == reference.sequence
    assert row.aligned_query.replace("-", "") == query.sequence
    assert "ACGT" in row.aligned_reference and "ACGT" in row.aligned_query
    assert row.aligned_query.endswith("CC-")


def test_project_import_and_edits_survive_reload(tmp_path, monkeypatch):
    monkeypatch.setenv("SANGER_PROJECTS_DIR", str(tmp_path))
    records = import_file("study", "sample-1", "read.seq", b"ACGT")
    assert (tmp_path / "study" / "sample-1" / "source.seq").read_bytes() == b"ACGT"
    record = records[0]
    record.sequence = "ATGT"
    record.features.append(Feature(start=2, end=2, label="variant"))
    save_record(record)
    loaded = list_records()
    assert loaded[0].sequence == "ATGT"
    assert loaded[0].features[0].label == "variant"


def test_intranet_allowlist(monkeypatch):
    monkeypatch.setenv("SANGER_ALLOWED_CIDRS", "127.0.0.0/8,10.10.20.0/24")

    async def next_response(_request):
        return PlainTextResponse("ok")

    def request_from(address):
        return Request({"type": "http", "client": (address, 12345), "headers": []})

    allowed = asyncio.run(intranet_only(request_from("10.10.20.42"), next_response))
    denied = asyncio.run(intranet_only(request_from("198.51.100.42"), next_response))
    assert allowed.status_code == 200
    assert denied.status_code == 403
