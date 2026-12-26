import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_pr as a  # noqa: E402

REPORT = """# dante eval report 20261228T040000Z

| case | outcome | detail |
|---|---|---|
| feature | FAIL | qa pass;review verdict |
| quick-fix | PASS | id `local-x` |
"""


class Fake:
    def __init__(self, status="", branch="main", prs="[]"):
        self.status, self.branch, self.prs = status, branch, prs
        self.git_calls, self.gh_calls = [], []

    def git(self, args):
        self.git_calls.append(args)
        if args[:1] == ["status"] or "status" in args:
            return self.status
        if args[:2] == ["rev-parse", "--abbrev-ref"]:
            return self.branch + "\n"
        return ""

    def gh(self, args, stdin=None):
        self.gh_calls.append((args, stdin))
        if args[:2] == ["pr", "list"]:
            return self.prs
        if args[:2] == ["pr", "create"]:
            return "https://github.com/o/r/pull/9\n"
        return ""


def opts(**kw):
    d = dict(repo="o/r", case="feature", title="QA cites the command it ran", why="QA verdicts lacked evidence",
             report=None, run_url="https://github.com/o/r/actions/runs/1", base="main", date="20261228")
    d.update(kw)
    return d


class Open(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ)  # CI sets GITHUB_REPOSITORY; only test_pins_repo_in_actions wants it
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("GITHUB_REPOSITORY", None)
        t = tempfile.mkdtemp()
        self.report = Path(t) / "report.md"
        self.report.write_text(REPORT)

    def run_open(self, fake, **kw):
        return a.open_pr(fake.git, fake.gh, **opts(report=str(self.report), **kw))

    def test_opens_branch_commit_push_pr_with_before_from_report(self):
        f = Fake(status=" M skills/qa-verify/SKILL.md\0")
        url = self.run_open(f)
        self.assertEqual(url, "https://github.com/o/r/pull/9")
        self.assertIn(["switch", "-c", "dante-audit/20261228-feature"], f.git_calls)
        self.assertIn(["add", "--", "skills/qa-verify/SKILL.md"], f.git_calls)
        self.assertIn(["push", "-u", "origin", "refs/heads/dante-audit/20261228-feature:refs/heads/dante-audit/20261228-feature"],
                      f.git_calls)
        create = [c for c in f.gh_calls if c[0][:2] == ["pr", "create"]][0]
        self.assertIn("--head", create[0])
        body = create[1]
        self.assertIn("| feature | FAIL | qa pass;review verdict |", body)
        self.assertIn("https://github.com/o/r/actions/runs/1", body)
        self.assertIn("QA verdicts lacked evidence", body)

    def test_refuses_paths_outside_prompt_dirs(self):
        for bad in ("evals/cases/feature.md", "scripts/check_repo.py", ".github/workflows/ci.yml",
                    ".claude/skills/dante-audit/SKILL.md", "skills/../evals/x.md", "README.md"):
            f = Fake(status=f" M {bad}\0")
            with self.assertRaises(ValueError, msg=bad):
                self.run_open(f)
            self.assertFalse(any(c[:1] == ["push"] for c in f.git_calls))

    def test_refuses_a_rename_from_evals(self):
        f = Fake(status="R  skills/x.md\0evals/cases/feature.md\0")
        with self.assertRaises(ValueError):
            self.run_open(f)

    def test_refuses_when_an_audit_pr_is_open(self):
        f = Fake(status=" M skills/a/SKILL.md\0", prs='[{"headRefName": "dante-audit/20261221-review-fix"}]')
        with self.assertRaises(ValueError):
            self.run_open(f)
        self.assertFalse(any(c[:1] == ["switch"] for c in f.git_calls))

    def test_refuses_no_change(self):
        with self.assertRaises(ValueError):
            self.run_open(Fake(status=""))

    def test_refuses_a_case_that_did_not_fail(self):
        with self.assertRaises(ValueError):
            self.run_open(Fake(status=" M skills/a/SKILL.md\0"), case="quick-fix")
        with self.assertRaises(ValueError):
            self.run_open(Fake(status=" M skills/a/SKILL.md\0"), case="nope")

    def test_refuses_bad_names_and_branch(self):
        with self.assertRaises(ValueError):
            self.run_open(Fake(status=" M skills/a/SKILL.md\0"), case="Feature; rm")
        with self.assertRaises(ValueError):
            self.run_open(Fake(status=" M skills/a/SKILL.md\0"), title="two\nlines")
        with self.assertRaises(ValueError):
            self.run_open(Fake(status=" M skills/a/SKILL.md\0", branch="dante/3"))

    def test_pins_repo_in_actions(self):
        with mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "o/other"}):
            with self.assertRaises(ValueError):
                self.run_open(Fake(status=" M skills/a/SKILL.md\0"))


if __name__ == "__main__":
    unittest.main()
