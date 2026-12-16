"""Exercise the OCI downloader locally with truncated and mismatching responses."""
import hashlib
from io import BytesIO
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch


class DownloadTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cache = Path(folder.name)
        source = Path(__file__).resolve().parents[1] / "scripts" / "fetch-webui.py"
        self.fetch = runpy.run_path(str(source))["fetch"]
        self.sha = hashlib.sha256(b"abcdef").hexdigest()
        self.digest = "sha256:" + self.sha
        self.enterContext(patch.dict(self.fetch.__globals__, blobs=self.cache, token="example"))
        self.enterContext(patch("time.sleep"))

    def test_partial(self):
        requests = []

        def local(req, timeout):
            requests.append(req.get_header("Range"))
            response = BytesIO(b"abc" if len(requests) == 1 else b"def")
            response.status = 200 if len(requests) == 1 else 206
            response.headers = {"Content-Range": "bytes 3-5/6"}
            return response

        with patch.dict(self.fetch.__globals__, urlopen=local):
            self.assertEqual(self.fetch(self.digest, size=6).read_bytes(), b"abcdef")
            self.assertEqual(requests, [None, "bytes=3-5"])
            self.fetch(self.digest, size=6)
            self.assertEqual(len(requests), 2)

    def test_wrong_content(self):
        def corrupt(req, timeout):
            response = BytesIO(b"123456")
            response.status = 200
            return response

        with patch.dict(self.fetch.__globals__, urlopen=corrupt):
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                self.fetch(self.digest, size=6)
            self.assertFalse((self.cache / self.sha).exists())
