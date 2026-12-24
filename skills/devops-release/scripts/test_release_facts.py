"""Tests for release_facts.py. Run: python3 -I -m unittest discover -s skills/devops-release/scripts -p 'test_*.py'"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import release_facts as rf  # noqa: E402

SCRIPT = HERE / "release_facts.py"
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}


class Repo:
    def __init__(self):
        self.root = Path(tempfile.mkdtemp())
        self.git("init", "-q", "-b", "main")
        self.n = 0

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, env=ENV, check=True, capture_output=True,
                              text=True).stdout

    def commit(self, message):
        self.n += 1
        (self.root / f"f{self.n}.txt").write_text(str(self.n))
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self

    def tag(self, name):
        self.git("tag", name)
        return self


def facts(repo, version=None):
    argv = ["--root", str(repo.root)] + (["--version", version] if version else [])
    p = subprocess.run([sys.executable, "-I", str(SCRIPT), *argv], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


class ReleaseFacts(unittest.TestCase):
    def test_feat_after_tag_is_minor(self):
        r = Repo().commit("chore: init").tag("v0.1.0").commit("feat: add farewell")
        f = facts(r)
        self.assertEqual((f["last_tag"], f["level"], f["proposed"], f["first"]), ("v0.1.0", "minor", "0.2.0", False))
        self.assertEqual([c["subject"] for c in f["commits"]], ["feat: add farewell"])
        self.assertFalse(f["nothing_to_release"])

    def test_fix_is_patch(self):
        r = Repo().commit("chore: init").tag("v0.1.0").commit("fix(cli): typo").commit("docs: readme")
        self.assertEqual((facts(r)["level"], facts(r)["proposed"]), ("patch", "0.1.1"))

    def test_breaking_on_0x_is_minor(self):
        r = Repo().commit("chore: init").tag("v0.3.1").commit("feat!: drop the old flag")
        self.assertEqual((facts(r)["level"], facts(r)["proposed"]), ("minor", "0.4.0"))

    def test_breaking_on_1x_is_major(self):
        r = Repo().commit("chore: init").tag("v1.4.2").commit("fix!: y")
        self.assertEqual((facts(r)["level"], facts(r)["proposed"]), ("major", "2.0.0"))

    def test_breaking_footer_is_major(self):
        r = Repo().commit("chore: init").tag("v1.0.0").commit("refactor: x\n\nBREAKING CHANGE: the API moved")
        self.assertEqual(facts(r)["level"], "major")

    def test_non_cc_is_unknown(self):
        r = Repo().commit("init").tag("v0.1.0").commit("Add farewell").commit("Merge stuff")
        f = facts(r)
        self.assertEqual((f["level"], f["proposed"]), ("unknown", None))

    def test_first_release(self):
        f = facts(Repo().commit("feat: everything"))
        self.assertEqual((f["last_tag"], f["first"], f["proposed"]), (None, True, None))
        self.assertEqual(len(f["commits"]), 1)

    def test_nothing_to_release(self):
        f = facts(Repo().commit("feat: x").tag("v0.1.0"))
        self.assertTrue(f["nothing_to_release"])
        self.assertEqual(f["commits"], [])

    def test_prerelease_tag_not_last(self):
        r = Repo().commit("chore: a").tag("v0.1.0").commit("feat: b").tag("v0.2.0-rc.1").commit("fix: c")
        f = facts(r)
        self.assertEqual(f["last_tag"], "v0.1.0")
        self.assertEqual(f["proposed"], "0.2.0")

    def test_unreachable_tag_ignored(self):
        r = Repo().commit("chore: a").tag("v0.1.0")
        r.git("switch", "-q", "-c", "side")
        r.commit("feat: side").tag("v9.0.0")
        r.git("switch", "-q", "main")
        r.commit("fix: main")
        self.assertEqual(facts(r)["last_tag"], "v0.1.0")

    def test_named_valid(self):
        r = Repo().commit("chore: a").tag("v0.1.0").commit("fix: b")
        f = facts(r, "v1.2.0")
        self.assertEqual((f["named"], f["named_error"]), ("1.2.0", None))

    def test_named_not_greater(self):
        r = Repo().commit("chore: a").tag("v0.1.0").commit("fix: b")
        f = facts(r, "0.1.0")
        self.assertEqual((f["named"], f["named_error"]), (None, "not greater than v0.1.0"))

    def test_named_not_semver(self):
        r = Repo().commit("chore: a").tag("v0.1.0").commit("fix: b")
        self.assertEqual(facts(r, "1.2")["named_error"], "not SemVer")

    def test_tag_exists(self):
        r = Repo().commit("chore: a").tag("v0.1.0")
        r.git("switch", "-q", "-c", "side")
        r.commit("fix: side").tag("v0.1.1")
        r.git("switch", "-q", "main")
        r.commit("fix: b")
        self.assertEqual(facts(r)["proposed"], "0.1.1")
        self.assertTrue(facts(r)["tag_exists"])
        self.assertFalse(facts(r, "0.2.0")["tag_exists"])

    def test_dante_run_commits_ignored(self):
        r = Repo().commit("init").tag("v0.1.0").commit("Add farewell")
        r.commit("dante(11): qa round 1\n\nDante-Run: 11")
        r.commit("dante(local-x): plan\n\nDante-Run: local-x")
        f = facts(r)
        self.assertEqual([c["subject"] for c in f["commits"]], ["Add farewell"])
        self.assertEqual(f["level"], "unknown")

    def test_only_dante_commits_is_nothing_to_release(self):
        r = Repo().commit("feat: a").tag("v0.1.0").commit("dante(12): plan\n\nDante-Run: 12")
        self.assertTrue(facts(r)["nothing_to_release"])

    def test_not_a_repo_exit_2(self):
        p = subprocess.run([sys.executable, "-I", str(SCRIPT), "--root", tempfile.mkdtemp()],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)

    def test_bump_and_semver_tags(self):
        self.assertEqual(rf.bump("0.9.3", "minor"), "0.10.0")
        self.assertEqual(rf.bump("1.2.3", "patch"), "1.2.4")
        self.assertEqual(rf.semver_tags(["v0.10.0", "v0.9.0", "x", "v1.0.0-rc.1", "v0.2"]), ["v0.9.0", "v0.10.0"])


if __name__ == "__main__":
    unittest.main()
