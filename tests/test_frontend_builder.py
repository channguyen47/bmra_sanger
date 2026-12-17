"""A second app can join the Hub through the central manifest."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("bmra_frontend_configure", ROOT / "deploy/linux/configure.py")
configure = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(configure)


class FrontendBuilderTests(unittest.TestCase):
    def test_inventory_vendor_module_is_published(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            configure.build(output)
            module = output / "apps/inventory/vendor/tabulator/tabulator_esm.min.js"
            self.assertTrue(module.is_file())
            self.assertIn("tabulator_esm.min.js", (output / "apps/inventory/src/app.js").read_text())
            self.assertTrue((output / "apps/primer_design/module.html").is_file())
            self.assertTrue((output / "apps/primer_design/src/app.js").is_file())
            self.assertTrue((output / "apps/primer_design/logo.png").is_file())
            self.assertIn('"primer_design"', (output / "config.js").read_text())
            self.assertIn('"logo": "/apps/primer_design/logo.png?v=', (output / "config.js").read_text())

    def test_two_app_manifest_and_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "configs/apps").mkdir(parents=True)
            config = root / "configs/framework.yaml"
            config.write_text((ROOT / "configs/framework.yaml").read_text().replace("modules: sanger,inventory,student_portal,primer_design", "modules: sanger,sequence"))
            (root / "configs/apps/sanger.yaml").write_text((ROOT / "configs/apps/sanger.yaml").read_text())
            sequence_config = (ROOT / "configs/apps/inventory.yaml").read_text().replace("inventory", "sequence").replace("Inventory", "Sequence")
            (root / "configs/apps/sequence.yaml").write_text("\n".join(line for line in sequence_config.splitlines() if not line.startswith(("postgres_", "visible_columns_", "frontend_max_cell_length"))) + "\n")
            for path in ("apps/hub/frontend", "packages/bmra_ui/frontend/assets"):
                target = root / path
                target.mkdir(parents=True)
                (target / "index.html").write_text('<title>BMRA Workspace</title><script type="module" src="/hub.js"></script>')
            for id in ("sanger", "sequence"):
                frontend = root / f"apps/{id}/frontend"
                frontend.mkdir(parents=True)
                (frontend / "module.html").write_text(f'<section id="{id}-page"></section>')
            (root / "apps/sanger/logo.png").write_bytes(b"logo fixture")
            with patch.object(configure, "ROOT", root):
                output = root / "output"
                configure.build(output)
                manifest = (output / "config.js").read_text()
                self.assertIn('"sequence"', manifest)
                self.assertIn('"sanger"', manifest)
                self.assertIn('"logo": "/apps/sanger/logo.png?v=', manifest)
                self.assertNotIn('"logo": "/apps/sequence/logo.png"', manifest)
                self.assertTrue((output / "apps/sequence/module.html").is_file())
                self.assertIn("BMRA Workspace", (output / "index.html").read_text())


if __name__ == "__main__":
    unittest.main()
