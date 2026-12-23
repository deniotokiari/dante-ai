"""Tests for dante_init.py. Run: python3 -I -m unittest discover -s scripts -p 'test_*.py'"""
import difflib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dante_init as di  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CALLER = (ROOT / "templates/workflows/dante.yml").read_text()
DEPENDABOT = (ROOT / "templates/dependabot.yml").read_text()
BLOCK = (ROOT / "templates/claude-md-block.md").read_text()
SHA1 = "0123456789abcdef0123456789abcdef01234567"
SHA2 = "89abcdef0123456789abcdef0123456789abcdef"


class Caller(unittest.TestCase):
    def test_render_fills_pin(self):
        out = di.render_caller(CALLER, SHA1, "v0.1.0", None)
        self.assertNotIn("__DANTE", out)
        self.assertRegex(out, r"(?m)^\s+uses: \S+/dante-run\.yml@" + SHA1 + r" # v0\.1\.0$")

    def test_render_rejects_bad_sha(self):
        for bad in ("abc", SHA1.upper(), SHA1 + "0", "main"):
            with self.assertRaises(ValueError):
                di.render_caller(CALLER, bad, "v0.1.0", None)

    def test_render_rejects_bad_label(self):
        with self.assertRaises(ValueError):
            di.render_caller(CALLER, SHA1, "v1\n    evil: x", None)

    def test_render_keeps_inputs(self):
        old = di.render_caller(CALLER, SHA1, "v0.1.0", None).replace(
            "      caller_version: 1\n",
            "      caller_version: 0\n      timeout_minutes: 40\n      max_turns: 80\n      foo: bar\n")
        out = di.render_caller(CALLER, SHA2, "v0.2.0", old)
        for line in ("      timeout_minutes: 40\n", "      max_turns: 80\n", "      foo: bar\n",
                     "      caller_version: 1\n"):
            self.assertIn(line, out)
        self.assertNotIn("caller_version: 0", out)

    def test_render_keeps_extra_secret(self):
        old = di.render_caller(CALLER, SHA1, "v0.1.0", None) + "      STITCH_API_KEY: ${{ secrets.STITCH_API_KEY }}\n"
        out = di.render_caller(CALLER, SHA1, "v0.1.0", old)
        self.assertIn("      STITCH_API_KEY: ${{ secrets.STITCH_API_KEY }}\n", out)
        self.assertEqual(out.count("CLAUDE_CODE_OAUTH_TOKEN:"), 1)

    def test_render_same_twice(self):
        once = di.render_caller(CALLER, SHA1, "v0.1.0", None)
        self.assertEqual(di.render_caller(CALLER, SHA1, "v0.1.0", once), once)

    def test_render_new_pin_one_line(self):
        once = di.render_caller(CALLER, SHA1, "v0.1.0", None)
        twice = di.render_caller(CALLER, SHA2, "v0.1.1", once)
        d = [l for l in difflib.unified_diff(once.splitlines(), twice.splitlines(), lineterm="", n=0)
             if l[:1] in "+-" and not l.startswith(("+++", "---"))]
        self.assertEqual(len(d), 2)
        self.assertTrue(d[0].startswith("-") and d[1].startswith("+") and SHA2 in d[1])


class Dependabot(unittest.TestCase):
    def test_dependabot_created(self):
        self.assertEqual(di.merge_dependabot(None, DEPENDABOT, False), (DEPENDABOT, "created"))

    def test_dependabot_present(self):
        text = DEPENDABOT.replace("weekly", "daily")
        self.assertEqual(di.merge_dependabot(text, DEPENDABOT, False), (None, "present"))

    def test_dependabot_existing_actions_entry(self):
        text = 'version: 2\nupdates:\n  - package-ecosystem: "github-actions"\n    directory: "/"\n'
        self.assertEqual(di.merge_dependabot(text, DEPENDABOT, False), (None, "existing-github-actions"))

    def test_dependabot_renovate(self):
        self.assertEqual(di.merge_dependabot(None, DEPENDABOT, True), (None, "renovate"))

    def test_dependabot_no_updates_key(self):
        self.assertEqual(di.merge_dependabot("version: 2\n", DEPENDABOT, False), (None, "no-updates-key"))

    def test_dependabot_added_keeps_bytes(self):
        head = ("# keep me\nversion: 2\nupdates:\n    # pip first\n    - package-ecosystem: pip\n"
                "      directory: /\n      schedule:\n        interval: daily\n\n")
        tail = "registries:\n  npm:\n    type: npm-registry  # trailing\n"
        new, outcome = di.merge_dependabot(head + tail, DEPENDABOT, False)
        self.assertEqual(outcome, "added")
        self.assertTrue(new.startswith(head.rstrip("\n") + "\n"))
        self.assertTrue(new.endswith("\n" + tail))
        self.assertIn("\n    - package-ecosystem: github-actions\n      directory: /\n", new)
        self.assertIn("\n        - dependency-name: deniotokiari/dante-ai\n", new)

    def test_dependabot_added_at_eof_without_newline(self):
        text = "version: 2\nupdates:\n  - package-ecosystem: pip\n    directory: /"
        new, outcome = di.merge_dependabot(text, DEPENDABOT, False)
        self.assertEqual(outcome, "added")
        self.assertTrue(new.startswith(text + "\n  - package-ecosystem: github-actions\n"))


class ClaudeMd(unittest.TestCase):
    def test_claude_md_created(self):
        out = di.merge_claude_md(None, BLOCK, "docs/dante", "")
        self.assertIn("\nartifacts_dir: docs/dante\n", out)
        self.assertIn("\nprompt_paths:\n", out)
        self.assertNotIn("{", out.replace("{artifacts_dir}", ""))

    def test_claude_md_appended_no_trailing_newline(self):
        out = di.merge_claude_md("# Project\n\nsome text", BLOCK, "docs/dante", "prompts/")
        self.assertTrue(out.startswith("# Project\n\nsome text\n\n<!-- dante:begin -->\n"))
        self.assertIn("\nprompt_paths: prompts/\n", out)

    def test_claude_md_block_replaced_keeps_values(self):
        old = di.merge_claude_md("# P\n", BLOCK, ".dante", "a/ b/").replace(
            "<!-- dante:end -->", "stitch: on\n<!-- dante:end -->").replace("## dante", "## old heading")
        out = di.merge_claude_md(old, BLOCK, "docs/dante", "")
        self.assertIn("\nartifacts_dir: .dante\n", out)
        self.assertIn("\nprompt_paths: a/ b/\n", out)
        self.assertIn("\nstitch: on\n<!-- dante:end -->", out)
        self.assertNotIn("old heading", out)
        self.assertEqual(out.count("<!-- dante:begin -->"), 1)

    def test_claude_md_outside_text_identical(self):
        before, after = "# P\r\n\r\nintro\n\n", "\n## After\ntrailing text"
        old = before + di.merge_claude_md(None, BLOCK, "docs/dante", "").rstrip("\n") + after
        out = di.merge_claude_md(old, BLOCK, "docs/dante", "x/")
        self.assertTrue(out.startswith(before + "<!-- dante:begin -->"))
        self.assertTrue(out.endswith("<!-- dante:end -->" + after))

    def test_claude_md_rejects_bad_dir(self):
        for bad in ("/abs", "../up", "a b", "docs/../x", ""):
            with self.assertRaises(ValueError):
                di.merge_claude_md(None, BLOCK, bad, "")


def fake_git(answers):
    """answers: {"symbolic-ref": (rc, out), ...} keyed by the git subcommand."""
    def run_git(args):
        return answers.get(args[0], (1, ""))
    return run_git


class Detect(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())

    def test_detect_default_branch_master(self):
        d = di.detect(self.root, fake_git({"symbolic-ref": (0, "origin/master\n"), "branch": (0, "feature\n")}))
        self.assertEqual(d["default_branch"], "master")

    def test_detect_default_branch_falls_back_to_current(self):
        d = di.detect(self.root, fake_git({"branch": (0, "trunk\n")}))
        self.assertEqual(d["default_branch"], "trunk")

    def test_detect_offline(self):
        d = di.detect(self.root, fake_git({"branch": (0, "main\n")}))
        self.assertIsNone(d["github_repo"])

    def test_detect_github_repo_ssh_and_https(self):
        for url in ("git@github.com:o/n.git", "https://github.com/o/n", "https://github.com/o/n.git",
                    "ssh://git@github.com/o/n.git"):
            d = di.detect(self.root, fake_git({"remote": (0, url + "\n"), "branch": (0, "main\n")}))
            self.assertEqual(d["github_repo"], "o/n", url)
        d = di.detect(self.root, fake_git({"remote": (0, "https://gitlab.com/o/n.git\n"), "branch": (0, "main\n")}))
        self.assertIsNone(d["github_repo"])

    def test_detect_suggests_dot_dante(self):
        self.assertEqual(di.detect(self.root, fake_git({}))["suggest_artifacts_dir"], "docs/dante")
        (self.root / "mkdocs.yml").write_text("site_name: x\n")
        self.assertEqual(di.detect(self.root, fake_git({}))["suggest_artifacts_dir"], ".dante")

    def test_detect_files(self):
        wf = self.root / ".github/workflows"
        wf.mkdir(parents=True)
        for n in ("ci.yml", "dante.yml", "lint.yaml"):
            (wf / n).write_text("x\n")
        (self.root / "renovate.json").write_text("{}\n")
        d = di.detect(self.root, fake_git({"rev-parse": (0, "abc\n"), "cat-file": (0, "")}))
        self.assertEqual(d["ci_workflows"], [".github/workflows/ci.yml", ".github/workflows/lint.yaml"])
        self.assertTrue(d["renovate"])
        self.assertTrue(d["installed"])
        self.assertFalse(d["setup_exists"])
        self.assertFalse(d["empty"])

    def test_detect_empty_repo(self):
        self.assertTrue(di.detect(self.root, fake_git({"branch": (0, "main\n")}))["empty"])


class Write(unittest.TestCase):
    def test_write_idempotent(self):
        root = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
        first = di.write(root, SHA1, "pre-v0.1.0", None, None)
        self.assertEqual(sorted(first["changed"]), sorted(
            [".github/workflows/dante.yml", ".github/actions/dante-setup/action.yml", ".github/dependabot.yml",
             "CLAUDE.md"]))
        self.assertEqual(first["dependabot"], "created")
        self.assertTrue(first["setup_created"])
        again = di.write(root, SHA1, "pre-v0.1.0", None, None)
        self.assertEqual(again["changed"], [])
        self.assertFalse(again["setup_created"])
        self.assertEqual(again["dependabot"], "present")
        self.assertEqual(di.write(root, SHA2, "pre-v0.1.0", None, None)["changed"], [".github/workflows/dante.yml"])

    def test_write_cli_prints_json(self):
        root = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
        p = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/dante_init.py"), "write", "--sha", SHA1,
                            "--label", "pre-v0.1.0", "--artifacts-dir", ".dante"],
                           cwd=root, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["dependabot"], "created")
        self.assertIn("artifacts_dir: .dante\n", (root / "CLAUDE.md").read_text())


if __name__ == "__main__":
    unittest.main()
