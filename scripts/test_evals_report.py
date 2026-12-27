"""Tests for evals_report.py. Run: python3 -I -m unittest discover -s scripts -p 'test_*.py'"""
import json
import re
import subprocess
import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evals_report as er  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
REPORT = "# dante eval report 1\n\n| case | outcome | detail |\n|---|---|---|\n| init | PASS | id `init` |\n"
URL = "https://github.com/o/r/actions/runs/1"
R = "o/r"


class FakeGh:
    """Answers `gh api [-X M] <path> [--input -]` from {(method, path): data}; records calls and stdin."""
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def __call__(self, args, stdin=None):
        self.calls.append((list(args), stdin))
        method = args[args.index("-X") + 1] if "-X" in args else "GET"
        path = next(a for a in args[1:] if a.startswith("repos/"))
        return json.dumps(self.answers.get((method, path), {}))


def comment(id, login, body):
    return {"id": id, "user": {"login": login}, "body": body}


class Body(unittest.TestCase):
    def test_body_marker_first(self):
        self.assertTrue(er.body(REPORT, ["skills/x/SKILL.md"], URL).startswith(er.MARKER + "\n"))

    def test_body_changes_own_evaluation(self):
        for path in ("evals/run.sh", ".github/workflows/x.yml", "evals/cases/init.md"):
            b = er.body(REPORT, ["skills/a.md", path], URL)
            self.assertIn("this PR changes its own evaluation", b.split("\n")[1], path)

    def test_body_report_script_change_is_own_evaluation(self):
        self.assertIn("changes its own evaluation", er.body(REPORT, ["scripts/evals_report.py"], URL))

    def test_body_plain_change(self):
        b = er.body(REPORT, ["skills/a.md", "scripts/x.py"], URL)
        self.assertNotIn("changes its own evaluation", b)
        self.assertIn("Advisory eval report (not a required check)", b)
        self.assertIn("| init | PASS |", b)
        self.assertIn(URL, b)

    def test_body_no_report_says_failed(self):
        for rep in (None, "", "   \n"):
            b = er.body(rep, ["skills/a.md"], URL)
            self.assertIn(f"the eval run failed before writing a report: {URL}", b)


class Post(unittest.TestCase):
    PATH = f"repos/{R}/issues/7/comments?per_page=100"

    def test_post_creates(self):
        gh = FakeGh({("GET", self.PATH): [comment(1, "bob", "hi")], ("POST", f"repos/{R}/issues/7/comments"): {"id": 9}})
        self.assertEqual(er.post(gh, R, 7, er.MARKER + "\nX"), {"action": "created", "id": 9})

    def test_post_updates_own_marker_comment(self):
        old = [comment(3, "github-actions[bot]", er.MARKER + "\nold"), comment(5, "github-actions[bot]", er.MARKER + "\nolder?"),
               comment(6, "github-actions[bot]", "other bot text")]
        gh = FakeGh({("GET", self.PATH): old, ("PATCH", f"repos/{R}/issues/comments/5"): {"id": 5}})
        self.assertEqual(er.post(gh, R, 7, er.MARKER + "\nnew"), {"action": "updated", "id": 5})
        self.assertEqual([c[0][2] for c in gh.calls if "-X" in c[0]], ["PATCH"])

    def test_post_ignores_human_marker_comment(self):
        gh = FakeGh({("GET", self.PATH): [comment(3, "bob", er.MARKER + "\nfake")],
                     ("POST", f"repos/{R}/issues/7/comments"): {"id": 9}})
        self.assertEqual(er.post(gh, R, 7, er.MARKER + "\nX")["action"], "created")

    def test_post_body_never_on_command_line(self):
        gh = FakeGh({("GET", self.PATH): [], ("POST", f"repos/{R}/issues/7/comments"): {"id": 9}})
        er.post(gh, R, 7, er.MARKER + "\nSECRET-BODY")
        for args, stdin in gh.calls:
            self.assertFalse(any("SECRET" in a for a in args))
        self.assertIn("SECRET-BODY", json.loads(gh.calls[-1][1])["body"])


class Workflow(unittest.TestCase):
    TEXT = (ROOT / ".github/workflows/evals.yml").read_text()

    def test_workflow_skips_forks_and_dependabot(self):
        self.assertRegex(self.TEXT, r"(?m)^\s+if: github\.event\.pull_request\.head\.repo\.full_name == github\.repository"
                                    r" && github\.actor != 'dependabot\[bot\]' && ")

    def test_workflow_runs_once_per_pr_or_on_the_evals_label(self):
        # Every case spends the token owner's usage limit: no re-run on each push (design 5.9, rev 19).
        self.assertIn("types: [opened, reopened, ready_for_review, labeled]", self.TEXT)
        self.assertNotIn("synchronize", self.TEXT)
        self.assertIn("!github.event.pull_request.draft", self.TEXT)
        self.assertIn("(github.event.action != 'labeled' || github.event.label.name == 'evals')", self.TEXT)
        self.assertIn('issues/$PR_NUMBER/labels/evals', self.TEXT)

    def test_workflow_event_fields_only_via_env(self):
        # Event fields appear only in `if:`, `group:` or `NAME: ${{ … }}` env lines, never inside a script.
        for line in self.TEXT.split("\n"):
            if "github.event." in line:
                self.assertRegex(line, r"^\s+(if|group|[A-Z_]+): ", line)
        self.assertIn('git checkout "$BASE_SHA" -- evals/', self.TEXT)

    def test_workflow_base_evals_drops_pr_added_files(self):
        line = next(l.strip() for l in self.TEXT.split("\n") if "-- evals/" in l)
        d = Path(tempfile.mkdtemp())
        sh = lambda c: subprocess.run(c, shell=True, cwd=d, check=True, capture_output=True, text=True).stdout
        sh("git init -q -b main . && git config user.email t@t && git config user.name t && mkdir -p evals/cases"
           " && echo a > evals/cases/a.md && git add -A && git commit -qm base")
        base = sh("git rev-parse HEAD").strip()
        sh("echo b > evals/cases/b.md && echo changed > evals/cases/a.md && git add -A && git commit -qm head")
        subprocess.run(line, shell=True, cwd=d, check=True, env={"BASE_SHA": base, "PATH": "/usr/bin:/bin"})
        self.assertEqual(sorted(p.name for p in (d / "evals/cases").iterdir()), ["a.md"])
        self.assertEqual((d / "evals/cases/a.md").read_text(), "a\n")

    def test_workflow_changed_files_from_merge_base(self):
        self.assertIn('git diff --name-only "$BASE_SHA...$HEAD_SHA"', self.TEXT)

    def test_workflow_partial_report_fallback(self):
        self.assertIn("find evals/reports -mindepth 2 -maxdepth 2 -name report.md", self.TEXT)

    def test_workflow_runs_evals_in_local_mode(self):
        # The orchestrator and gh_ops pick Actions mode on GITHUB_ACTIONS=true; the evals test local mode.
        self.assertIn("env -u GITHUB_ACTIONS bash evals/run.sh", self.TEXT)  # also with --keep below

    def test_run_sh_unsets_github_actions(self):
        self.assertRegex((ROOT / "evals/run.sh").read_text(), r"(?m)^unset GITHUB_ACTIONS")

    def test_workflow_keeps_case_repos(self):
        self.assertIn('TMPDIR="$RUNNER_TEMP/eval-repos" env -u GITHUB_ACTIONS bash evals/run.sh --keep', self.TEXT)
        self.assertIn("include-hidden-files: true", self.TEXT)

    def test_workflow_paths_and_concurrency(self):
        for p in ("skills/**", "!skills/*/scripts/test_*.py", "agents/**", "commands/**", "templates/**",
                  "scripts/dante_init.py", ".github/workflows/evals.yml"):
            self.assertIn(f"- '{p}'", self.TEXT)
        for p in ("scripts/**", ".github/workflows/dante-run.yml"):  # not exercised by local-mode evals
            self.assertNotIn(f"- '{p}'", self.TEXT)
        self.assertIn("cancel-in-progress: true", self.TEXT)
        self.assertRegex(self.TEXT, r"timeout-minutes: [0-9]+")


if __name__ == "__main__":
    unittest.main()
