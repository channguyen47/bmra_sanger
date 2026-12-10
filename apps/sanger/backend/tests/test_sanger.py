import tempfile
import unittest
from pathlib import Path

from bmra_bio.sequences import Feature
from bmra_sanger.repositories import FileSystemRepository
from bmra_sanger.schemas import SangerRecord
from bmra_sanger.services import SangerService
from bmra_sanger.config import load_settings
from bmra_sanger.main import client_allowed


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

    def test_import_edit_and_source_immutability(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = FileSystemRepository(Path(directory))
            service = SangerService(repository)
            record = service.import_file("study", "sample-1", "read.seq", b"ACGT")[0]
            source = Path(directory) / "study/sample-1/source.seq"
            self.assertEqual(source.read_bytes(), b"ACGT")
            edited = service.add_feature(record, Feature(start=2, end=2, label="variant"))
            edited.sequence = "ATGT"
            service.save_record(edited)
            loaded = service.list_records()[0]
            self.assertEqual(loaded.sequence, "ATGT")
            self.assertEqual(loaded.features[0].label, "variant")
            self.assertEqual(source.read_bytes(), b"ACGT")

    def test_alignment_with_app_record(self):
        service = SangerService(FileSystemRepository(Path("/nonexistent")))
        reference = SangerRecord(name="ref", sequence="AAAACCCGTTAGGGG", project="study", entry_id="ref", record_index=0)
        query = SangerRecord(name="read", sequence="TAACGGG")
        result = service.align(reference, [query])
        self.assertEqual(result.rows[0].orientation, "reverse_complement")
        self.assertEqual(result.reference.project, "study")


if __name__ == "__main__":
    unittest.main()
