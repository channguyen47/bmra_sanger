import tempfile
import unittest
from pathlib import Path

from bmra_core.config import read_flat_config


class ConfigTests(unittest.TestCase):
    def test_flat_config(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text("# comment\nport: 8102\n")
            self.assertEqual(read_flat_config(path, {"port"}), {"port": "8102"})

    def test_reject_unknown_key(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text("unknown: value\n")
            with self.assertRaises(ValueError):
                read_flat_config(path, {"port"})


if __name__ == "__main__":
    unittest.main()
