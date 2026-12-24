"""Tests for dante_release.py (the release tag job). Run: python3 -I -m unittest discover -s scripts -p 'test_*.py'"""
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

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import dante_release as dr  # noqa: E402

R = "o/t"
SHA = "a" * 40
OTHER = "b" * 40
NOTES = """---
version: 0.2.0
---

## Summary

The second release.

### Upgrade notes

- none

### Rollback

- revert the bump
"""
BLOCK = "# p\n\n<!-- dante:begin -->\nartifacts_dir: {d}\n<!-- dante:end -->\n"


def b64(text):
    return {"content": base64.b64encode(text.encode()).decode(), "encoding": "base64"}


class NotFound(RuntimeError):
    pass


class FakeGh:
    """Answers GET paths from `files` (repo path -> text) and `api` (path -> JSON or an Exception)."""

    def __init__(self, files=None, api=None, pr_files=None):
        self.files = files or {}
        self.api = api or {}
        # The PR's changed files; by default the run's notes, as in a release PR.
        self.pr_files = [{"filename": f, "status": "added"} for f in self.files if f.endswith("release-notes.md")] \
            if pr_files is None else pr_files
        self.calls = []

    def __call__(self, args, stdin=None):
        method = args[args.index("-X") + 1] if "-X" in args else "GET"
        path = next(a for a in args if a.startswith("repos/"))
        self.calls.append((method, path, stdin, list(args)))
        if method == "POST" and path == f"repos/{R}/releases":
            body = json.loads(stdin)
            return json.dumps({"html_url": f"https://github.com/{R}/releases/tag/{body['tag_name']}"})
        if path.startswith(f"repos/{R}/pulls/30/files"):
            return json.dumps(self.pr_files)
        prefix = f"repos/{R}/contents/"
        if path.startswith(prefix):
            rel, _, query = path[len(prefix):].partition("?ref=")
            assert query == SHA, path
            if rel in self.files:
                return json.dumps(b64(self.files[rel]))
            raise RuntimeError("gh: Not Found (HTTP 404)")
        if path in self.api:
            ans = self.api[path]
            if isinstance(ans, Exception):
                raise ans
            return json.dumps(ans)
        raise RuntimeError("gh: Not Found (HTTP 404)")

    def posts(self):
        return [c for c in self.calls if c[0] != "GET"]


def notes_gh(notes=NOTES, d="docs/dante"):
    files = {f"{d}/7/release-notes.md": notes}
    if d != "docs/dante":
        files["CLAUDE.md"] = BLOCK.format(d=d)
    return FakeGh(files)


class Run(unittest.TestCase):
    def test_no_notes_is_none(self):
        res = dr.run(FakeGh(), R, 7, SHA, 30)
        self.assertEqual((res["released"], res["error"], res["note"]), ("none", "", ""))

    def test_notes_not_changed_by_this_pr_is_none(self):
        gh = FakeGh({"docs/dante/7/release-notes.md": NOTES}, {f"repos/{R}/commits/v0.2.0": {"sha": OTHER}},
                    pr_files=[{"filename": "src/x.py", "status": "modified"}])
        res = dr.run(gh, R, 7, SHA, 30)
        self.assertEqual((res["released"], res["error"], res["note"]), ("none", "", ""))
        self.assertEqual(gh.posts(), [])

    def test_notes_removed_by_this_pr_is_none(self):
        gh = FakeGh({"docs/dante/7/release-notes.md": NOTES},
                    pr_files=[{"filename": "docs/dante/7/release-notes.md", "status": "removed"}])
        self.assertEqual(dr.run(gh, R, 7, SHA, 30)["released"], "none")

    def test_custom_artifacts_dir(self):
        gh = notes_gh(d="meta/runs")
        self.assertTrue(dr.run(gh, R, 7, SHA, 30)["released"].endswith("/v0.2.0"))

    def test_creates_release_at_sha(self):
        gh = notes_gh()
        res = dr.run(gh, R, 7, SHA, 30)
        self.assertEqual(res["error"], "")
        self.assertEqual(res["released"], f"https://github.com/{R}/releases/tag/v0.2.0")
        [(method, path, stdin, args)] = gh.posts()
        body = json.loads(stdin)
        self.assertEqual((body["tag_name"], body["target_commitish"], body["name"], body["prerelease"]),
                         ("v0.2.0", SHA, "v0.2.0", False))
        self.assertTrue(body["body"].startswith("## Summary"))
        self.assertNotIn("version:", body["body"])
        self.assertNotIn("The second release.", " ".join(args))  # body only on stdin
        self.assertIn("released v0.2.0:", res["note"])

    def test_rerun_existing_release_noop(self):
        gh = FakeGh({"docs/dante/7/release-notes.md": NOTES},
                    {f"repos/{R}/releases/tags/v0.2.0": {"html_url": "https://x/r"},
                     f"repos/{R}/commits/v0.2.0": {"sha": SHA}})
        res = dr.run(gh, R, 7, SHA, 30)
        self.assertEqual((res["released"], res["error"], gh.posts()), ("https://x/r", "", []))

    def test_tag_without_release_at_sha_creates_release(self):
        gh = FakeGh({"docs/dante/7/release-notes.md": NOTES}, {f"repos/{R}/commits/v0.2.0": {"sha": SHA}})
        res = dr.run(gh, R, 7, SHA, 30)
        self.assertEqual(res["error"], "")
        self.assertEqual(len(gh.posts()), 1)

    def test_tag_at_other_commit_errors(self):
        gh = FakeGh({"docs/dante/7/release-notes.md": NOTES}, {f"repos/{R}/commits/v0.2.0": {"sha": OTHER}})
        res = dr.run(gh, R, 7, SHA, 30)
        self.assertEqual(gh.posts(), [])
        self.assertIn("v0.2.0 already exists at bbbbbbb", res["error"])
        self.assertIn("never re-tagged", res["error"])
        self.assertEqual(res["released"], "none")
        self.assertIn(f"gh release create v0.2.0 --target {SHA} --notes-file docs/dante/7/release-notes.md",
                      res["note"])

    def test_release_at_other_commit_errors(self):
        gh = FakeGh({"docs/dante/7/release-notes.md": NOTES},
                    {f"repos/{R}/releases/tags/v0.2.0": {"html_url": "https://x/r"},
                     f"repos/{R}/commits/v0.2.0": {"sha": OTHER}})
        self.assertIn("already exists", dr.run(gh, R, 7, SHA, 30)["error"])
        self.assertEqual(gh.posts(), [])

    def test_prerelease_flag(self):
        gh = notes_gh(NOTES.replace("0.2.0", "0.2.0-rc.1"))
        dr.run(gh, R, 7, SHA, 30)
        body = json.loads(gh.posts()[0][2])
        self.assertEqual((body["tag_name"], body["prerelease"]), ("v0.2.0-rc.1", True))

    def test_bad_version_refused(self):
        for v in ("1.2", "v0.2.0", "0.2.0; rm -rf /", ""):
            gh = notes_gh(NOTES.replace("version: 0.2.0", f"version: {v}"))
            res = dr.run(gh, R, 7, SHA, 30)
            self.assertIn("bad release-notes.md", res["error"], v)
            self.assertEqual(gh.posts(), [])

    def test_no_frontmatter_refused(self):
        gh = notes_gh("## Summary\n")
        self.assertIn("bad release-notes.md", dr.run(gh, R, 7, SHA, 30)["error"])

    def test_bad_publish_workflow_refused(self):
        for wf in ("../x.yml", "a.yml; rm", "x.txt", "dir/x.yml"):
            gh = notes_gh(NOTES.replace("version: 0.2.0", f"version: 0.2.0\npublish_workflow: {wf}"))
            res = dr.run(gh, R, 7, SHA, 30)
            self.assertIn("bad release-notes.md", res["error"], wf)
            self.assertEqual(gh.posts(), [])

    def test_publish_command_in_note(self):
        gh = notes_gh(NOTES.replace("version: 0.2.0", "version: 0.2.0\npublish_workflow: publish.yml"))
        res = dr.run(gh, R, 7, SHA, 30)
        self.assertIn("`gh workflow run publish.yml --ref v0.2.0`", res["note"])
        self.assertFalse(any("dispatches" in c[1] for c in gh.calls))

    def test_create_failure_is_error(self):
        class Fail(FakeGh):
            def __call__(self, args, stdin=None):
                if "POST" in args:
                    raise RuntimeError("gh: Resource not accessible by integration (HTTP 403)")
                return super().__call__(args, stdin)
        res = dr.run(Fail({"docs/dante/7/release-notes.md": NOTES}), R, 7, SHA, 30)
        self.assertIn("HTTP 403", res["error"])
        self.assertIn("gh release create v0.2.0", res["note"])


class Cli(unittest.TestCase):
    def call(self, gh, extra_env=None):
        with tempfile.TemporaryDirectory() as d:
            out, note = Path(d) / "out", Path(d) / "note.md"
            env = {"GITHUB_OUTPUT": str(out), **(extra_env or {})}
            with mock.patch.dict(os.environ, env), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                rc = dr.main(["--repo", R, "--issue", "7", "--pr", "30", "--sha", SHA, "--note-out", str(note)],
                             run_gh=gh)
            return rc, out.read_text(), note.read_text()

    def test_outputs_written(self):
        rc, out, note = self.call(notes_gh())
        self.assertEqual(rc, 0)
        self.assertIn(f"released=https://github.com/{R}/releases/tag/v0.2.0\n", out)
        self.assertIn("error=\n", out)
        self.assertIn("released v0.2.0", note)

    def test_error_exit_1_with_outputs(self):
        rc, out, note = self.call(FakeGh({"docs/dante/7/release-notes.md": NOTES},
                                         {f"repos/{R}/commits/v0.2.0": {"sha": OTHER}}))
        self.assertEqual(rc, 1)
        self.assertIn("released=none\n", out)
        self.assertRegex(out, r"error=v0\.2\.0 already exists")
        self.assertIn("gh release create", note)

    def test_bad_args_refused(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(dr.main(["--repo", "a b", "--issue", "7", "--pr", "30", "--sha", SHA,
                                      "--note-out", "/dev/null"], run_gh=FakeGh()), 2)
            self.assertEqual(dr.main(["--repo", R, "--issue", "7", "--pr", "30", "--sha", "abc",
                                      "--note-out", "/dev/null"], run_gh=FakeGh()), 2)


if __name__ == "__main__":
    unittest.main()
