import base64
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stitch_fetch as s  # noqa: E402

PNG = s.PNG + b"rest"
NAME = "projects/123/files/abc_9"


def wrapper(data):
    return json.dumps({"imageMetadata": {"mimeType": "png"}, "dataString": base64.b64encode(data).decode()}).encode()


class StitchFetch(unittest.TestCase):
    def run_main(self, out, fetch, key="KEY123"):
        env = {"STITCH_API_KEY": key} if key else {}
        err, std = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, env, clear=True), redirect_stderr(err), redirect_stdout(std):
            code = s.main(["--file", NAME, "--out", out], fetch=fetch)
        return code, std.getvalue(), err.getvalue()

    def test_saves_png_with_key_header_url(self):
        seen = []
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "design", "S-home.png")
            code, std, _ = self.run_main(out, lambda u, k: seen.append((u, k)) or wrapper(PNG))
            self.assertEqual((code, Path(out).read_bytes()), (0, PNG))
        self.assertEqual(seen, [(f"https://stitch.googleapis.com/v1/{NAME}:download", "KEY123")])
        self.assertIn("saved", std)

    def test_over_one_mb_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "design", "S-big.png")
            code, _, err = self.run_main(out, lambda u, k: wrapper(PNG + b"x" * s.MAX_BYTES))
            self.assertEqual((code, os.path.exists(out)), (3, False))
        self.assertIn("link only", err)

    def test_refuses_bad_paths_names_and_no_key(self):
        for out in ("x/S-a.png", "design/../S-a.png", "d/design/home.png", "d/design/S-a.html"):
            self.assertEqual(self.run_main(out, lambda u, k: wrapper(PNG))[0], 1, out)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "design", "S-a.png")
            self.assertEqual(self.run_main(out, lambda u, k: wrapper(PNG), key="")[0], 1)
            self.assertRaises(ValueError, s.fetch_png, "projects/1/files/../x", "k", lambda u, k: b"")
            code, _, err = self.run_main(out, lambda u, k: wrapper(b"<html>"))
            self.assertEqual(code, 1)

    def test_error_never_prints_key(self):
        def boom(u, k):
            raise OSError("401 for key KEY123")
        with tempfile.TemporaryDirectory() as d:
            code, std, err = self.run_main(os.path.join(d, "design", "S-a.png"), boom)
        self.assertEqual(code, 1)
        self.assertNotIn("KEY123", std + err)


if __name__ == "__main__":
    unittest.main()
