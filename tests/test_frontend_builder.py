"""A second app can join the Hub without changing its shell."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('bmra_frontend_configure', ROOT / 'deploy/linux/configure.py')
configure = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(configure)


class FrontendBuilderTests(unittest.TestCase):
    def test_two_app_manifest_and_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'configs').mkdir()
            (root / 'configs/framework.yaml').write_text('site_title: BMRA Lab\nmodules: sanger,sequence\n')
            for path in ('apps/hub/frontend', 'packages/bmra_ui/frontend/assets'):
                target = root / path
                target.mkdir(parents=True)
                (target / 'index.html').write_text('<title>BMRA Workspace</title><script type="module" src="/hub.js"></script>')
            for id, port in (('sanger', 8102), ('sequence', 8101)):
                config = root / f'apps/{id}/backend/config/framework.yaml'
                config.parent.mkdir(parents=True)
                config.write_text(f'app_id: {id}\nname: {id.title()}\nport: {port}\n')
                frontend = root / f'apps/{id}/frontend'
                frontend.mkdir(parents=True)
                (frontend / 'module.html').write_text(f'<section id="{id}-page"></section>')
            (root / 'apps/sanger/logo.png').write_bytes(b'logo fixture')
            with patch.object(configure, 'ROOT', root):
                output = root / 'output'
                configure.build(output)
                manifest = (output / 'config.js').read_text()
                self.assertIn('"sequence"', manifest)
                self.assertIn('"sanger"', manifest)
                self.assertIn('"logo": "/apps/sanger/logo.png"', manifest)
                self.assertNotIn('"logo": "/apps/sequence/logo.png"', manifest)
                self.assertEqual((output / 'apps/sanger/logo.png').read_bytes(), b'logo fixture')
                self.assertTrue((output / 'apps/sequence/module.html').is_file())
                self.assertIn('BMRA Lab', (output / 'index.html').read_text())
                (root / 'apps/sequence/backend/config/framework.yaml').write_text('app_id: sequence\nport: 8102\n')
                with self.assertRaisesRegex(ValueError, 'Duplicate backend ports'):
                    configure.suite_values()


if __name__ == '__main__':
    unittest.main()
