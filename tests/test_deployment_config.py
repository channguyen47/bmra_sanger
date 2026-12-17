"""App configuration drives each backend and the shared gateway."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bmra_sanger.config import load_settings

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("bmra_deployment_configure", ROOT / "deploy/linux/configure.py")
configure = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(configure)


def copy_configs(root: Path):
    (root / "configs/apps").mkdir(parents=True)
    for name in ("framework.yaml", "apps/sanger.yaml", "apps/inventory.yaml",
                 "apps/student_portal.yaml", "apps/primer_design.yaml"):
        (root / "configs" / name).write_text((ROOT / "configs" / name).read_text())
    return root / "configs/framework.yaml"


class DeploymentConfigTests(unittest.TestCase):
    def test_app_config_drives_gateway_and_sanger(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = copy_configs(root)
            sanger = root / "configs/apps/sanger.yaml"
            sanger.write_text(sanger.read_text().replace("port: 18102", "port: 18123"))
            suite, apps, _, frontend = configure.suite_values(config)
            unit = configure.render_unit(apps["sanger"], "/opt/bmra/apps/sanger/current/backend/config/sanger.yaml")
            gateway = configure.render_nginx(suite, apps, frontend)
            self.assertIn("BMRA_SANGER_CONFIG=/opt/bmra/apps/sanger/current/backend/config/sanger.yaml", unit)
            self.assertIn("--host 127.0.0.1 --port 18123", unit)
            self.assertIn("proxy_pass http://127.0.0.1:18123;", gateway)
            self.assertIn("proxy_pass http://127.0.0.1:8103;", gateway)
            self.assertIn("client_max_body_size 6m;", gateway)
            self.assertIn("location ^~ /api/primer_design/v1/", gateway)
            self.assertIn("proxy_pass http://127.0.0.1:18105;", gateway)
            with patch.dict(os.environ, {"BMRA_SANGER_CONFIG": str(sanger)}, clear=True):
                self.assertEqual(load_settings().port, 18123)
            inventory = root / "configs/apps/inventory.yaml"
            inventory.write_text(inventory.read_text().replace("port: 8103", "port: 18123"))
            with self.assertRaisesRegex(ValueError, "Duplicate backend listeners"):
                configure.suite_values(config)

    def test_password_requires_tls_and_intranet_access(self):
        with tempfile.TemporaryDirectory() as directory:
            config = copy_configs(Path(directory))
            protected = config.read_text().replace('gateway_password_file: ""', 'gateway_password_file: /etc/bmra/nginx/htpasswd')
            config.write_text(protected)
            with self.assertRaisesRegex(ValueError, "requires HTTPS"):
                configure.suite_values(config)
            protected = protected.replace('gateway_tls_certificate: ""', 'gateway_tls_certificate: /etc/bmra/tls/hub.crt')
            protected = protected.replace('gateway_tls_key: ""', 'gateway_tls_key: /etc/bmra/tls/hub.key')
            config.write_text(protected)
            suite, apps, _, frontend = configure.suite_values(config)
            gateway = configure.render_nginx(suite, apps, frontend)
            self.assertIn("listen 10.10.20.11:8102 ssl;", gateway)
            self.assertIn("auth_basic_user_file /etc/bmra/nginx/htpasswd;", gateway)
            config.write_text(protected.replace("gateway_allowed_cidrs: 10.10.20.0/24", "gateway_allowed_cidrs: 0.0.0.0/0"))
            with self.assertRaisesRegex(ValueError, "only intranet IPv4 networks"):
                configure.suite_values(config)

    def test_gateway_rejects_public_or_mismatched_network_settings(self):
        source = (ROOT / "configs/framework.yaml").read_text()
        invalid = (
            ("gateway_host: 10.10.20.11", "gateway_host: 8.8.8.8", "intranet IPv4 address"),
            ("gateway_host: 10.10.20.11", "gateway_host: 0.0.0.0", "intranet IPv4 address"),
            ("gateway_allowed_cidrs: 10.10.20.0/24", "gateway_allowed_cidrs: 8.8.8.0/24", "only intranet IPv4 networks"),
            ("gateway_allowed_cidrs: 10.10.20.0/24", "gateway_allowed_cidrs: 10.0.0.0/7", "only intranet IPv4 networks"),
            ("gateway_allowed_cidrs: 10.10.20.0/24", "gateway_allowed_cidrs: 192.168.1.0/24", "must belong"),
        )
        with tempfile.TemporaryDirectory() as directory:
            config = copy_configs(Path(directory))
            for old, new, error in invalid:
                with self.subTest(new=new):
                    config.write_text(source.replace(old, new))
                    with self.assertRaisesRegex(ValueError, error):
                        configure.suite_values(config)

    def test_inventory_database_identity_comes_from_app_config(self):
        spec = importlib.util.spec_from_file_location("bmra_inventory_config", ROOT / "apps/inventory/backend/src/bmra_inventory/config.py")
        inventory_config = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(inventory_config)
        with tempfile.TemporaryDirectory() as directory:
            config = copy_configs(Path(directory))
            inventory = config.parent / "apps/inventory.yaml"
            inventory.write_text(inventory.read_text().replace("postgres_database: bmra_ws", "postgres_database: bmra_test"))
            with patch.dict(os.environ, {"BMRA_INVENTORY_CONFIG": str(inventory)}, clear=True):
                self.assertIn("dbname=bmra_test", inventory_config.database_dsn())


if __name__ == "__main__":
    unittest.main()
