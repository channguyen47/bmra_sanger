"""The Sanger service and local runner use the app-owned repository config."""
import importlib.util
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('bmra_deployment_configure', ROOT / 'deploy/linux/configure.py')
configure = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(configure)


class DeploymentConfigTests(unittest.TestCase):
    def test_repo_config_drives_service_and_storage(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / 'framework.yaml'
            config.write_text('app_id: sanger\nhost: 127.0.0.1\nport: 8123\n'
                              'projects_dir: data/projects\n'
                              'deploy_projects_dir: /srv/bmra/data/sanger/projects\n')
            app = configure.app_values(config)
            self.assertEqual(app['port'], '8123')
            self.assertEqual(app['deploy_projects_dir'], '/srv/bmra/data/sanger/projects')
            output = StringIO()
            with patch('sys.argv', ['configure.py', 'render-unit',
                                    '/opt/bmra/apps/sanger/current/backend/config/framework.yaml',
                                    '--config', str(config)]), redirect_stdout(output):
                configure.main()
            unit = output.getvalue()
            self.assertIn('BMRA_SANGER_CONFIG=/opt/bmra/apps/sanger/current/backend/config/framework.yaml', unit)
            self.assertIn('SANGER_PROJECTS_DIR=/srv/bmra/data/sanger/projects', unit)
            self.assertIn('--port 8123', unit)
            self.assertNotIn('/etc/bmra/sanger', unit)
            config.write_text(config.read_text() + 'serve_frontend: true\n')
            with patch('sys.argv', ['configure.py', 'render-unit',
                                    '/opt/bmra/apps/sanger/current/backend/config/framework.yaml',
                                    '--config', str(config)]), redirect_stdout(output):
                configure.main()
            self.assertIn('Environment=SANGER_FRONTEND_DIR=/opt/bmra/frontend/current', output.getvalue())


if __name__ == '__main__':
    unittest.main()
