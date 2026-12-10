import unittest
from uuid import uuid4

from pydantic import ValidationError

from bmra_contracts import ArtifactReference


class ArtifactContractTests(unittest.TestCase):
    def test_versioned_reference(self):
        reference = ArtifactReference(schema_version="1.0", source_application="sanger", artifact_id=uuid4(), sha256="a" * 64)
        self.assertEqual(reference.source_application, "sanger")
        with self.assertRaises(ValidationError):
            ArtifactReference(schema_version="2.0", source_application="sanger", artifact_id=uuid4(), sha256="a" * 64)


if __name__ == "__main__":
    unittest.main()
