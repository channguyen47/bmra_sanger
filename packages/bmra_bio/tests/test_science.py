import unittest
from pathlib import Path

from bmra_bio.alignment import align_to_reference
from bmra_bio.annotations import add_feature
from bmra_bio.sequences import Feature, SequenceRecord, parse_upload


REPO_ROOT = Path(__file__).resolve().parents[3]


class ScientificRegressionTests(unittest.TestCase):
    def test_ape_reference_annotations(self):
        path = REPO_ROOT / "tests/fixtures/synthetic_reference.ape"
        record = parse_upload(path.name, path.read_bytes())[0]
        self.assertEqual(record.sequence, "ACGTACGTACGT")
        self.assertEqual(len(record.features), 1)
        self.assertEqual((record.features[0].start, record.features[0].end, record.features[0].label), (2, 5, "site"))

    def test_existing_fasta_abi_and_seq_imports(self):
        raw = REPO_ROOT / "data/raw"
        for extension in (".fasta", ".ab1", ".seq"):
            with self.subTest(extension=extension):
                path = next(raw.glob(f"*{extension}"))
                record = parse_upload(path.name, path.read_bytes())[0]
                self.assertTrue(record.sequence)

    def test_add_feature_keeps_original_record(self):
        original = SequenceRecord(name="ref", sequence="ACGT")
        edited = add_feature(original, Feature(start=2, end=3, label="site"))
        self.assertEqual(original.features, [])
        self.assertEqual(edited.features[0].start, 2)

    def test_reverse_complement_alignment(self):
        reference = SequenceRecord(name="ref", sequence="AAAACCCGTTAGGGG")
        query = SequenceRecord(name="reverse", sequence="TAACGGG")
        row = align_to_reference(reference, [query]).rows[0]
        self.assertEqual(row.orientation, "reverse_complement")
        self.assertEqual((row.reference_start, row.reference_end), (5, 11))
        self.assertIn("CCCGTTA", row.aligned_reference)
        self.assertEqual(row.aligned_reference.replace("-", ""), reference.sequence)
        self.assertEqual(row.aligned_query.replace("-", ""), "CCCGTTA")

    def test_terminal_overhangs(self):
        reference = SequenceRecord(name="ref", sequence="TTTACGTAAA")
        query = SequenceRecord(name="read", sequence="GGACGTCC")
        row = align_to_reference(reference, [query]).rows[0]
        self.assertEqual(row.orientation, "forward")
        self.assertEqual(row.aligned_reference.replace("-", ""), reference.sequence)
        self.assertEqual(row.aligned_query.replace("-", ""), query.sequence)
        self.assertTrue(row.aligned_query.endswith("CC-"))


if __name__ == "__main__":
    unittest.main()
