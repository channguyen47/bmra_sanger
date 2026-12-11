"""End-to-end API and native-frontend smoke tests using local loopback only."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_PATHS = ["packages/bmra_bio/src", "packages/bmra_core/src", "packages/bmra_contracts/src", "apps/sanger/backend/src"]


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


class HTTPIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.port = free_port()
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(str(REPO_ROOT / path) for path in SOURCE_PATHS)
        env["SANGER_PROJECTS_DIR"] = self.temporary.name
        env["SANGER_SERVE_FRONTEND"] = "true"
        env["SANGER_CORS_ORIGINS"] = "http://127.0.0.1:8108"
        self.process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "bmra_sanger.main:app", "--host", "127.0.0.1", "--port", str(self.port), "--no-access-log"],
            cwd=REPO_ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        for _ in range(100):
            try:
                self.request("/api/sanger/v1/health/live")
                break
            except URLError:
                if self.process.poll() is not None:
                    self.fail("Sanger backend exited during startup")
                time.sleep(0.05)
        else:
            self.fail("Sanger backend did not start")

    def tearDown(self):
        self.process.terminate()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5)
        self.temporary.cleanup()

    def request(self, path, method="GET", data=None, headers=None):
        return urlopen(Request(f"http://127.0.0.1:{self.port}{path}", method=method, data=data, headers=headers or {}), timeout=5)

    def test_versioned_and_legacy_api_with_frontend(self):
        self.assertEqual(json.load(self.request("/api/sanger/v1/health/ready"))["status"], "ok")
        self.assertEqual(json.load(self.request("/api/health"))["status"], "ok")
        self.assertEqual(json.load(self.request("/api/sanger/v1/records")), [])
        self.assertIn(b"BMRA Workspace", self.request("/").read())
        self.assertIn(b"sanger", self.request("/config.js").read())
        self.assertIn(b"sanger-page", self.request("/apps/sanger/module.html").read())
        self.assertIn(b"apiRequest", self.request("/apps/sanger/src/app.js").read())
        self.assertIn(b"module-card", self.request("/shared/style.css").read())
        self.assertIn(b"sequence-view", self.request("/apps/sanger/style.css").read())
        self.assertEqual(self.request("/shared/pctu-logo.png").headers.get_content_type(), "image/png")
        self.assertIn(b"BMRA Sanger API", self.request("/api/sanger/v1/openapi.json").read())

        preflight = self.request("/api/sanger/v1/records", "OPTIONS", headers={"Origin": "http://127.0.0.1:8108", "Access-Control-Request-Method": "PUT"})
        self.assertEqual(preflight.status, 200)
        self.assertEqual(preflight.headers["Access-Control-Allow-Origin"], "http://127.0.0.1:8108")

        boundary = "bmra-test-boundary"
        upload = (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"project\"\r\n\r\nstudy\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"name\"\r\n\r\nread-1\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"read.seq\"\r\nContent-Type: text/plain\r\n\r\nACGT\r\n"
            f"--{boundary}--\r\n"
        ).encode()
        response = self.request("/api/sanger/v1/records/import", "POST", upload, {"Content-Type": f"multipart/form-data; boundary={boundary}", "Origin": "http://127.0.0.1:8108"})
        self.assertEqual(response.headers["Access-Control-Allow-Origin"], "http://127.0.0.1:8108")
        record = json.load(response)[0]
        self.assertEqual(record["project"], "study")
        source = Path(self.temporary.name) / "study/read-1/source.seq"
        self.assertEqual(source.read_bytes(), b"ACGT")

        feature_body = json.dumps({"record": record, "feature": {"start": 2, "end": 2, "label": "variant"}}).encode()
        edited = json.load(self.request("/api/sanger/v1/records/features", "POST", feature_body, {"Content-Type": "application/json"}))
        edited["sequence"] = "ATGT"
        with self.assertRaises(HTTPError) as context:
            self.request("/api/sanger/v1/records", "PUT", json.dumps(edited).encode(), {"Content-Type": "application/json"})
        self.assertEqual(context.exception.code, 400)
        edited["sequence"] = record["sequence"]
        saved = json.load(self.request("/api/sanger/v1/records", "PUT", json.dumps(edited).encode(), {"Content-Type": "application/json"}))
        self.assertEqual(saved["features"][0]["label"], "variant")
        self.assertEqual(json.load(self.request("/api/records"))[0]["sequence"], "ACGT")
        self.assertEqual(source.read_bytes(), b"ACGT")

        align_body = json.dumps({"reference": {"name": "ref", "sequence": "AAAACCCGTTAGGGG"}, "queries": [{"name": "read", "sequence": "TAACGGG"}]}).encode()
        alignment = json.load(self.request("/api/sanger/v1/align", "POST", align_body, {"Content-Type": "application/json"}))
        self.assertEqual(alignment["rows"][0]["orientation"], "reverse_complement")

        with self.assertRaises(HTTPError) as context:
            self.request("/api/sanger/v1/records", "PUT", b"{}", {"Content-Type": "application/json"})
        self.assertEqual(context.exception.code, 422)
        self.assertEqual(json.load(context.exception)["error"]["code"], "validation_error")

    def test_headless_backend_starts(self):
        port = free_port()
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(str(REPO_ROOT / path) for path in SOURCE_PATHS)
        env["SANGER_PROJECTS_DIR"] = self.temporary.name
        env["SANGER_SERVE_FRONTEND"] = "false"
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "bmra_sanger.main:app", "--host", "127.0.0.1", "--port", str(port), "--no-access-log"],
            cwd=REPO_ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            for _ in range(100):
                try:
                    response = urlopen(f"http://127.0.0.1:{port}/api/sanger/v1/health/live", timeout=1)
                    break
                except URLError:
                    if process.poll() is not None:
                        self.fail("Headless backend exited during startup")
                    time.sleep(0.05)
            else:
                self.fail("Headless backend did not start")
            self.assertEqual(response.status, 200)
            with self.assertRaises(HTTPError) as context:
                urlopen(f"http://127.0.0.1:{port}/apps/sanger/", timeout=5)
            self.assertEqual(context.exception.code, 404)
        finally:
            process.terminate()
            process.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
