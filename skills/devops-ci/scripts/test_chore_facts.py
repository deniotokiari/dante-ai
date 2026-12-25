import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import chore_facts as cf  # noqa: E402


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout.strip()


def make_repo(files):
    d = Path(tempfile.mkdtemp())
    git(d, "init", "-q")
    git(d, "config", "user.email", "t@example.invalid")
    git(d, "config", "user.name", "t")
    for rel, text in files.items():
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    git(d, "add", "-A")
    git(d, "commit", "-qm", "init", "--allow-empty")
    return d


def commit(root, files):
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "change")


class Facts(unittest.TestCase):
    def test_no_ci_no_manifests(self):
        f = cf.facts(make_repo({"app.py": "x = 1\n"}))
        self.assertEqual(f["ci"], [])
        self.assertEqual(f["manifests"], [])
        self.assertFalse(f["dante_setup"])
        self.assertNotIn("stale", f)

    def test_github_actions_files(self):
        f = cf.facts(make_repo({".github/workflows/ci.yml": "on: push\n", ".github/workflows/rel.yaml": "on: push\n",
                                ".github/workflows/notes.md": "x\n"}))
        self.assertEqual(f["ci"], [{"system": "github-actions",
                                    "files": [".github/workflows/ci.yml", ".github/workflows/rel.yaml"]}])

    def test_other_ci_systems(self):
        f = cf.facts(make_repo({".gitlab-ci.yml": "x: 1\n", "Jenkinsfile": "pipeline {}\n",
                                ".circleci/config.yml": "version: 2\n", "azure-pipelines.yml": "x: 1\n"}))
        self.assertEqual(sorted(c["system"] for c in f["ci"]), ["azure-pipelines", "circleci", "gitlab-ci", "jenkins"])

    def test_python_manifests_and_lock(self):
        f = cf.facts(make_repo({"pyproject.toml": "[project]\n", "poetry.lock": "x\n", "requirements-dev.txt": "a==1\n"}))
        self.assertIn({"ecosystem": "python", "path": "pyproject.toml", "lockfile": "poetry.lock"}, f["manifests"])
        self.assertIn({"ecosystem": "python", "path": "requirements-dev.txt", "lockfile": None}, f["manifests"])

    def test_node_manifest_in_subfolder(self):
        f = cf.facts(make_repo({"web/package.json": "{}\n", "web/package-lock.json": "{}\n"}))
        self.assertEqual(f["manifests"], [{"ecosystem": "node", "path": "web/package.json",
                                           "lockfile": "web/package-lock.json"}])
        self.assertIn("web/package-lock.json", f["context_paths"])

    def test_skips_vendor_dirs(self):
        f = cf.facts(make_repo({"node_modules/x/package.json": "{}\n", ".venv/lib/pyproject.toml": "x\n",
                                "docs/dante/7/package.json": "{}\n", "package.json": "{}\n"}))
        self.assertEqual([m["path"] for m in f["manifests"]], ["package.json"])

    def test_dante_setup_flag(self):
        f = cf.facts(make_repo({".github/actions/dante-setup/action.yml": "runs:\n  using: composite\n"}))
        self.assertTrue(f["dante_setup"])
        self.assertIn(".github/actions/dante-setup/action.yml", f["context_paths"])

    def test_since_stale_on_manifest_change(self):
        d = make_repo({"requirements.txt": "a==1\n", "app.py": "x\n"})
        base = git(d, "rev-parse", "HEAD")
        commit(d, {"requirements.txt": "a==2\n"})
        f = cf.facts(d, since=base)
        self.assertTrue(f["stale"])
        self.assertEqual(f["changed"], ["requirements.txt"])

    def test_since_stale_on_new_workflow(self):
        d = make_repo({"app.py": "x\n"})
        base = git(d, "rev-parse", "HEAD")
        commit(d, {".github/workflows/ci.yml": "on: push\n"})
        self.assertEqual(cf.facts(d, since=base)["changed"], [".github/workflows/ci.yml"])

    def test_since_stale_on_deleted_manifest_and_ci(self):
        d = make_repo({"web/package.json": "{}\n", ".gitlab-ci.yml": "x: 1\n", "app.py": "x\n"})
        base = git(d, "rev-parse", "HEAD")
        git(d, "rm", "-q", "web/package.json", ".gitlab-ci.yml")
        git(d, "commit", "-qm", "rm")
        f = cf.facts(d, since=base)
        self.assertTrue(f["stale"])
        self.assertEqual(f["changed"], [".gitlab-ci.yml", "web/package.json"])

    def test_since_stale_on_non_ascii_path(self):
        d = make_repo({"app.py": "x\n"})
        base = git(d, "rev-parse", "HEAD")
        commit(d, {"\u00e9/package.json": "{}\n"})
        self.assertEqual(cf.facts(d, since=base)["changed"], ["\u00e9/package.json"])

    def test_since_not_stale_on_source_change(self):
        d = make_repo({"requirements.txt": "a==1\n", "app.py": "x\n"})
        base = git(d, "rev-parse", "HEAD")
        commit(d, {"app.py": "y\n"})
        f = cf.facts(d, since=base)
        self.assertFalse(f["stale"])
        self.assertEqual(f["changed"], [])

    def test_since_bad_sha_exit_2(self):
        d = make_repo({"app.py": "x\n"})
        r = subprocess.run([sys.executable, "-I", str(HERE / "chore_facts.py"), "--root", str(d), "--since", "nope"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("not a commit", r.stderr)

    def test_not_a_repo_exit_2(self):
        r = subprocess.run([sys.executable, "-I", str(HERE / "chore_facts.py"), "--root", tempfile.mkdtemp()],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)

    def test_cli_json(self):
        d = make_repo({"go.mod": "module x\n", "go.sum": "x\n"})
        r = subprocess.run([sys.executable, "-I", str(HERE / "chore_facts.py"), "--root", str(d)],
                           capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(r.stdout)["manifests"], [{"ecosystem": "go", "path": "go.mod", "lockfile": "go.sum"}])


if __name__ == "__main__":
    unittest.main()
