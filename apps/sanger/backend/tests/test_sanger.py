import json
import tempfile
import unittest
from pathlib import Path

from Bio.Seq import reverse_complement

from bmra_bio.sequences import Feature
from bmra_sanger.repositories import FileSystemRepository
from bmra_sanger.schemas import SangerRecord
from bmra_sanger.services import SangerService
from bmra_sanger.config import load_settings
from bmra_sanger.main import client_allowed
from bmra_sanger.domain.ab1 import decode_ab1, match_trace


REPO_ROOT = Path(__file__).resolve().parents[4]


class SangerStorageTests(unittest.TestCase):
    def test_intranet_allowlist(self):
        networks = load_settings().allowed_cidrs
        self.assertTrue(client_allowed("127.0.0.1", networks))
        self.assertFalse(client_allowed("198.51.100.42", networks))

    def test_legacy_data_loads_unchanged(self):
        repository = FileSystemRepository(REPO_ROOT / "data/projects")
        records = repository.list_records()
        self.assertTrue(records)
        self.assertTrue(any(record.source_format == "ape" for record in records))

    def test_import_annotation_and_sequence_immutability(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = FileSystemRepository(Path(directory))
            service = SangerService(repository)
            record = service.import_file("study", "sample-1", "read.seq", b"ACGT")[0]
            source = Path(directory) / "study/sample-1/source.seq"
            self.assertEqual(source.read_bytes(), b"ACGT")
            edited = service.add_feature(record, Feature(start=2, end=2, label="variant"))
            edited.sequence = "ATGT"
            with self.assertRaisesRegex(ValueError, "sequence editing is currently disabled"):
                service.save_record(edited)
            edited.sequence = record.sequence
            service.save_record(edited)
            loaded = service.list_records()[0]
            self.assertEqual(loaded.sequence, "ACGT")
            self.assertEqual(loaded.features[0].label, "variant")
            self.assertEqual(source.read_bytes(), b"ACGT")

    def test_alignment_with_app_record(self):
        service = SangerService(FileSystemRepository(Path("/nonexistent")))
        reference = SangerRecord(name="ref", sequence="AAAACCCGTTAGGGG", project="study", entry_id="ref", record_index=0)
        query = SangerRecord(name="read", sequence="TAACGGG")
        result = service.align(reference, [query])
        self.assertEqual(result.rows[0].orientation, "reverse_complement")
        self.assertEqual(result.reference.project, "study")
        with self.assertRaisesRegex(ValueError, "exactly one"):
            service.align(reference, [query, query])

    def test_ab1_pairing_in_both_import_orders_and_window(self):
        stem = "PSG_HNF4A-F_2026-12-03_D02"
        ab1 = (REPO_ROOT / "data/raw" / f"{stem}.ab1").read_bytes()
        with self.assertRaises(ValueError):
            decode_ab1(b"not an AB1 file")
        trace = decode_ab1(ab1)
        self.assertEqual(len(trace.peaks), len(trace.bases))
        self.assertEqual(set(trace.channels), set("ACGT"))
        short = decode_ab1((REPO_ROOT / "data/raw/PSG_HNF1A-F_2026-12-03_H01.ab1").read_bytes())
        self.assertLess(short.window(1, len(short.bases))["sample_end"], short.sample_count)
        trimmed = trace.bases[20:100].encode()
        self.assertEqual(match_trace(trimmed.decode(), trace.bases), (20, "forward"))
        self.assertEqual(match_trace(str(reverse_complement(trimmed.decode())), trace.bases), (len(trace.bases) - 100, "reverse_complement"))
        for ab1_first in (False, True):
            with self.subTest(ab1_first=ab1_first), tempfile.TemporaryDirectory() as directory:
                repository = FileSystemRepository(Path(directory))
                uploads = [(f"{stem}.ab1", ab1), (f"{stem}.seq", trimmed)]
                if not ab1_first:
                    uploads.reverse()
                for index, (filename, contents) in enumerate(uploads):
                    repository.import_file("study", f"entry-{index}", filename, contents)
                records = repository.list_records()
                self.assertEqual(len(records), 2)
                self.assertEqual({record.entry_id for record in records}, {"entry-0"})
                read = next(record for record in records if record.source_format == "seq")
                self.assertEqual(read.trace.status, "matched")
                self.assertEqual(read.trace.offset, 20)
                self.assertEqual(read.trace.base_count, len(trace.bases))
                window = repository.trace_window("study", read.entry_id, read.record_index, 21, 30)
                self.assertEqual(window["bases"], trace.bases[20:30])
                self.assertEqual(len(window["channels"]["A"]), window["sample_end"] - window["sample_start"])
                with self.assertRaises(ValueError):
                    repository.trace_window("study", read.entry_id, read.record_index, 1, 121)
                saved_files = list((Path(directory) / "study/entry-0").glob("*.ab1"))
                self.assertEqual(saved_files[0].read_bytes(), ab1)
                read.sequence = "A" * len(read.sequence)
                with self.assertRaisesRegex(ValueError, "sequence editing is currently disabled"):
                    repository.save_record(read)
                self.assertEqual(repository.list_records()[read.record_index].trace.status, "matched")
                self.assertEqual(saved_files[0].read_bytes(), ab1)

    def test_same_name_mismatch_disables_trace(self):
        stem = "PSG_GCK-F_2026-12-03_F02"
        ab1 = (REPO_ROOT / "data/raw" / f"{stem}.ab1").read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            repository = FileSystemRepository(Path(directory))
            repository.import_file("study", "sample", f"{stem}.seq", b"A" * 1000)
            repository.import_file("study", "other-id", f"{stem}.ab1", ab1)
            read = next(record for record in repository.list_records() if record.source_format == "seq")
            self.assertEqual(read.trace.status, "mismatch")
            with self.assertRaisesRegex(ValueError, "no verified"):
                repository.trace_window("study", read.entry_id, read.record_index, 1, 10)

    def test_ab1_attaches_to_legacy_entry_without_filename_metadata(self):
        stem = "PSG_HNF1A-R_2026-12-03_A02"
        ab1 = (REPO_ROOT / "data/raw" / f"{stem}.ab1").read_bytes()
        original_source = (REPO_ROOT / "data/raw" / f"{stem}.seq").read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            repository = FileSystemRepository(Path(directory))
            repository.import_file("MODY", stem, f"{stem}.seq", original_source)
            entry = Path(directory) / "MODY" / stem
            legacy_records = json.loads((entry / "records.json").read_text())
            del legacy_records[0]["source_filename"]
            (entry / "records.json").write_text(json.dumps(legacy_records))
            repository.import_file("MODY", stem, f"{stem}.ab1", ab1)
            records = repository.list_records()
            self.assertEqual(len(records), 2)
            self.assertEqual(records[0].record_index, 0)
            self.assertEqual(records[0].sequence, legacy_records[0]["sequence"])
            self.assertEqual(records[0].trace.status, "matched")
            self.assertIsNone(records[0].source_filename)
            self.assertEqual((entry / "source.seq").read_bytes(), original_source)
            self.assertEqual((entry / "trace.ab1").read_bytes(), ab1)

    def test_legacy_entry_rejects_unverified_ab1(self):
        stem = "PSG_GCK-F_2026-12-03_F02"
        ab1 = (REPO_ROOT / "data/raw" / f"{stem}.ab1").read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            repository = FileSystemRepository(Path(directory))
            repository.import_file("study", stem, f"{stem}.seq", b"A" * 1000)
            entry = Path(directory) / "study" / stem
            records = json.loads((entry / "records.json").read_text())
            del records[0]["source_filename"]
            (entry / "records.json").write_text(json.dumps(records))
            with self.assertRaisesRegex(FileExistsError, "could not be verified"):
                repository.import_file("study", stem, f"{stem}.ab1", ab1)
            self.assertFalse((entry / "trace.ab1").exists())
            self.assertEqual((entry / "source.seq").read_bytes(), b"A" * 1000)


if __name__ == "__main__":
    unittest.main()
