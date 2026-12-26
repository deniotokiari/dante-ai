import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evals_judge as j  # noqa: E402


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout


def repo_with_run():
    d = Path(tempfile.mkdtemp())
    git(d, "init", "-q", "-b", "main")
    git(d, "config", "user.email", "t@example.invalid")
    git(d, "config", "user.name", "t")
    (d / "app.py").write_text("x = 1\n")
    git(d, "add", "-A")
    git(d, "commit", "-qm", "init")
    git(d, "switch", "-qc", "dante/local-x")
    run = d / "docs/dante/local-x"
    run.mkdir(parents=True)
    (run / "plan.md").write_text("# Plan\n- AC-1: works\n")
    (run / "big.md").write_text("y" * 50000)
    (d / "app.py").write_text("x = 2\n")
    git(d, "add", "-A")
    git(d, "commit", "-qm", "run")
    case = d.parent / f"{d.name}-case.md"
    case.write_text("---\nfixture: f\n---\n\n```steps\n/dante:run \"do it\"\n/dante:approve {id}\n```\n")
    return d, case


class Prompt(unittest.TestCase):
    def test_prompt_has_rubric_steps_files_and_diffstat(self):
        d, case = repo_with_run()
        p = j.prompt(case, d, "docs/dante/local-x", "main", rubric="RUBRIC J-1")
        self.assertTrue(p.startswith("RUBRIC J-1"))
        self.assertIn('/dante:run "do it"', p)
        self.assertIn("### docs/dante/local-x/plan.md", p)
        self.assertIn("- AC-1: works", p)
        self.assertIn("app.py", p.split("## Diff stat", 1)[1])

    def test_big_files_are_cut(self):
        d, case = repo_with_run()
        p = j.prompt(case, d, "docs/dante/local-x", "main", rubric="R")
        self.assertLess(len(p), 40000)
        self.assertIn("[cut at", p)


class Order(unittest.TestCase):
    def test_key_files_come_first_and_survive_the_cap(self):
        d, case = repo_with_run()
        run = d / "docs/dante/local-x"
        for n in ("arch-a.md", "arch-b.md", "arch-c.md", "arch-d.md", "arch-e.md", "arch-f.md"):
            (run / n).write_text("z" * 9000)
        (run / "status.md").write_text("stage: in-review\n")
        (run / "tasks.md").write_text("- T-1 x\n")
        p = j.prompt(case, d, "docs/dante/local-x", "main", rubric="R")
        self.assertIn("### docs/dante/local-x/status.md", p)
        self.assertIn("### docs/dante/local-x/tasks.md", p)
        self.assertLess(p.index("status.md"), p.index("arch-a.md"))


class Replies(unittest.TestCase):
    def test_each_step_result_is_shown_capped_and_in_order(self):
        d, case = repo_with_run()
        out = Path(tempfile.mkdtemp())
        (out / "step-1.json").write_text(json.dumps({"result": "Plan ready. Comment /dante:approve to build."}))
        (out / "step-2.json").write_text(json.dumps({"result": "r" * 9000}))
        (out / "step-3.json").write_text("not json")
        p = j.prompt(case, d, "docs/dante/local-x", "main", rubric="R", steps_dir=out)
        replies = p.split("## What dante told the human", 1)[1].split("## Run folder", 1)[0]
        self.assertIn("### Step 1", replies)
        self.assertIn("Comment /dante:approve to build.", replies)
        self.assertLess(replies.index("### Step 1"), replies.index("### Step 2"))
        self.assertIn("[cut at", replies)
        self.assertIn("(no reply)", replies)

    def test_no_steps_dir_has_no_section(self):
        d, case = repo_with_run()
        self.assertNotIn("What dante told", j.prompt(case, d, "docs/dante/local-x", "main", rubric="R"))


class Parse(unittest.TestCase):
    def test_counts_yes_over_applicable_and_lists_no(self):
        out = j.parse("J-1: yes — every AC cites G-1\nJ-2: no — T-3 covers nothing\nJ-3: n/a — no UI\n"
                      "noise\nJ-4: YES - fine\n")
        self.assertEqual(out, {"answered": True, "yes": 2, "applicable": 3, "no": ["J-2"],
                               "items": {"J-1": "yes", "J-2": "no", "J-3": "n/a", "J-4": "yes"}})

    def test_no_items_is_no_answer(self):
        self.assertEqual(j.parse("I cannot judge this.")["answered"], False)

    def test_row(self):
        self.assertEqual(j.row("feature", j.parse("J-1: yes — a\nJ-2: no — b\n")), "| feature | 1/2 | J-2 |")
        self.assertEqual(j.row("feature", j.parse("")), "| feature | no answer | - |")

    def test_cli_parse(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "a.txt"
            f.write_text("J-1: yes — a\n")
            r = subprocess.run([sys.executable, "-I", str(Path(j.__file__)), "parse", "--in", str(f), "--case", "c"],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0)
            self.assertEqual(json.loads(r.stdout)["row"], "| c | 1/1 | - |")


if __name__ == "__main__":
    unittest.main()
