#!/usr/bin/env python3
"""The advisory eval judge (design 5.9, step 6): build its prompt, parse its answer. Stdlib, no model.

  evals_judge.py prompt --case <case.md> --repo <repo> --dir <run folder, relative> [--base main] [--rubric F]
                        [--steps-dir <folder with step-<n>.json>]
  evals_judge.py parse --in <answer file> --case <name>      (prints JSON with the report row)

The prompt is the rubric (evals/judge.md), the case's steps, each step's final message (--steps-dir), every file of the run folder (each cut at
FILE_CAP characters, all at TOTAL_CAP) and the diff stat of the run branch against the base. The answer is
read only from lines `J-n: yes|no|n/a <evidence>`; nothing else in it counts.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

FILE_CAP = 6000
TOTAL_CAP = 60000
# Read first, so the size cap never drops them: what the rubric grades.
KEY = ("status.md", "plan.md", "requirements.md", "tasks.md", "qa-report.md", "qa.md", "review.md")
ITEM_RE = re.compile(r"^\s*(J-[0-9]+)\s*:\s*(yes|no|n/a)\b", re.I | re.M)
RUBRIC = Path(__file__).resolve().parent.parent / "evals" / "judge.md"


def _steps(case):
    text = Path(case).read_text(encoding="utf-8")
    m = re.search(r"^```steps\n(.*?)^```", text, re.S | re.M)
    return m.group(1).strip() if m else ""


REPLY_CAP = 3000


def _replies(steps_dir):
    """Each step's final message (the `result` of `claude -p --output-format json`), in step order."""
    files = sorted(Path(steps_dir).glob("step-*.json"), key=lambda p: int(re.sub(r"\D", "", p.stem) or 0))
    parts = ["## What dante told the human (each step's final message)", ""]
    for f in files:
        try:
            text = json.loads(f.read_text(encoding="utf-8", errors="replace")).get("result") or ""
        except (ValueError, AttributeError):
            text = ""
        text = text.strip() or "(no reply)"
        if len(text) > REPLY_CAP:
            text = text[:REPLY_CAP] + f"\n[cut at {REPLY_CAP} characters]"
        parts += [f"### Step {f.stem.split('-', 1)[1]}", "", text, ""]
    return parts


def prompt(case, repo, run_dir, base="main", rubric=None, steps_dir=None):
    rubric = rubric if rubric is not None else RUBRIC.read_text(encoding="utf-8")
    parts = [rubric.rstrip(), "", "## Steps (what the human asked, in order)", "", _steps(case), ""]
    if steps_dir:
        parts += _replies(steps_dir)
    parts += ["## Run folder (what dante wrote)", ""]
    used = 0
    root = Path(repo) / run_dir
    files = sorted(p for p in root.rglob("*") if p.is_file()) if root.is_dir() else []
    files.sort(key=lambda p: (KEY.index(p.name) if p.parent == root and p.name in KEY else len(KEY), str(p)))
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        if len(text) > FILE_CAP:
            text = text[:FILE_CAP] + f"\n[cut at {FILE_CAP} characters]"
        if used + len(text) > TOTAL_CAP:
            parts.append(f"[{f.relative_to(repo).as_posix()} left out: run folder cap {TOTAL_CAP}]")
            continue
        used += len(text)
        parts += [f"### {f.relative_to(repo).as_posix()}", "", text.rstrip(), ""]
    stat = subprocess.run(["git", "-C", str(repo), "diff", "--stat", f"{base}...HEAD"],
                          capture_output=True, text=True).stdout.strip()
    parts += ["## Diff stat (the run branch against the default branch)", "", stat or "(no changes)", ""]
    return "\n".join(parts)


def parse(answer):
    items = {}
    for k, v in ITEM_RE.findall(answer or ""):
        items.setdefault(k.upper(), v.lower())
    if not items:
        return {"answered": False}
    applicable = [k for k, v in items.items() if v != "n/a"]
    return {"answered": True, "yes": sum(1 for k in applicable if items[k] == "yes"), "applicable": len(applicable),
            "no": [k for k in applicable if items[k] == "no"], "items": items}


def row(case, p):
    if not p.get("answered"):
        return f"| {case} | no answer | - |"
    return f"| {case} | {p['yes']}/{p['applicable']} | {', '.join(p['no']) or '-'} |"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    pp = sub.add_parser("prompt")
    pp.add_argument("--case", required=True)
    pp.add_argument("--repo", required=True)
    pp.add_argument("--dir", required=True)
    pp.add_argument("--base", default="main")
    pp.add_argument("--rubric")
    pp.add_argument("--steps-dir", help="folder with step-<n>.json: adds each step's final message")
    pa = sub.add_parser("parse")
    pa.add_argument("--in", dest="inp", required=True)
    pa.add_argument("--case", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "prompt":
        rubric = Path(a.rubric).read_text(encoding="utf-8") if a.rubric else None
        sys.stdout.write(prompt(a.case, a.repo, a.dir, a.base, rubric, a.steps_dir))
    else:
        p = parse(Path(a.inp).read_text(encoding="utf-8", errors="replace"))
        p["row"] = row(a.case, p)
        print(json.dumps(p))
    return 0


if __name__ == "__main__":
    sys.exit(main())
