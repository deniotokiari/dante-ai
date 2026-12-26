#!/usr/bin/env python3
"""Open dante-audit's one improvement PR (design 5.2, 5.9; step 6). Stdlib only.

  audit_pr.py --repo O/R --case <case> --title <one line> --why <one line> --report <report.md> --run-url <URL>
              [--base main] [--date YYYYMMDD]

Refuses, before any write: a change outside ALLOWED (so never evals/, .github/, scripts/, .claude/), no change,
a case the report does not show as FAIL, an open PR from a dante-audit/ branch (at most one), a current branch
other than --base, and in Actions a --repo other than this repository. Then: branch dante-audit/<date>-<case>,
one commit of the changed paths, push, PR. The PR body's "Before" is the case's row copied from the report, so
the numbers never come from text the audit writes; the "after" is the evals.yml comment on the PR.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ALLOWED = ("skills/", "agents/", "commands/", "templates/")
CASE_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
PREFIX = "dante-audit/"


def _changed(run_git):
    out = run_git(["-c", "core.quotepath=off", "status", "--porcelain=v1", "-z", "--untracked-files=all",
                   "--no-renames"])
    parts = [p for p in out.split("\0") if p]
    paths, i = [], 0
    while i < len(parts):
        entry = parts[i]
        xy, path = entry[:2], entry[3:]
        paths.append(path)
        if "R" in xy or "C" in xy:  # a rename still names its source in the next field
            i += 1
            if i < len(parts):
                paths.append(parts[i])
        i += 1
    return paths


def _allowed(path):
    p = Path(path)
    return (not p.is_absolute() and ".." not in p.parts and path.startswith(ALLOWED))


def _before(report, case):
    for line in Path(report).read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and cells[0] == case:
            if cells[1] != "FAIL":
                raise ValueError(f"case {case} is {cells[1]} in the report, not FAIL: no PR")
            return line.strip()
    raise ValueError(f"case {case} is not in the report")


def open_pr(run_git, run_gh, repo, case, title, why, report, run_url, base="main", date=None):
    own = os.environ.get("GITHUB_REPOSITORY")
    if own and repo != own:
        raise ValueError(f"--repo {repo} is not this repository ({own})")
    if not CASE_RE.match(case):
        raise ValueError(f"bad case name {case!r}")
    for name, v in (("title", title), ("why", why)):
        if not v.strip() or "\n" in v or len(v) > 200:
            raise ValueError(f"--{name} must be one line of at most 200 characters")
    if not re.match(r"^https://[^\s]+$", run_url):
        raise ValueError("--run-url must be an https URL")
    before = _before(report, case)
    paths = _changed(run_git)
    if not paths:
        raise ValueError("nothing changed: no PR")
    bad = [p for p in paths if not _allowed(p)]
    if bad:
        raise ValueError(f"changes outside {', '.join(ALLOWED)}: {', '.join(bad)}")
    open_heads = [p.get("headRefName", "") for p in json.loads(
        run_gh(["pr", "list", "--repo", repo, "--state", "open", "--json", "headRefName", "--limit", "100"]) or "[]")]
    if any(h.startswith(PREFIX) for h in open_heads):
        raise ValueError("an improvement PR is already open: at most one")
    current = run_git(["rev-parse", "--abbrev-ref", "HEAD"]).strip()
    if current != base:
        raise ValueError(f"current branch is {current!r}, not {base}")
    date = date or datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d")
    if not re.match(r"^[0-9]{8}$", date):
        raise ValueError("--date must be YYYYMMDD")
    branch = f"{PREFIX}{date}-{case}"
    run_git(["switch", "-c", branch])
    run_git(["add", "--", *paths])
    run_git(["commit", "-q", "-m", f"fix: {title}\n\nFound by the weekly eval run (case {case}): {why}"])
    run_git(["push", "-u", "origin", f"refs/heads/{branch}:refs/heads/{branch}"])
    body = "\n".join([
        f"Weekly eval run: {run_url}", "",
        f"**Case:** `{case}`", "", f"**Hypothesis:** {why}", "",
        "**Before** (the weekly report's row):", "", "| case | outcome | detail |", "|---|---|---|", before, "",
        "**After:** the `evals.yml` comment on this PR.", "",
        "**Changed:** " + ", ".join(f"`{p}`" for p in paths), "",
        "Opened by `dante-audit`. A human reviews and merges; nothing self-merges.",
    ]) + "\n"
    url = run_gh(["pr", "create", "--repo", repo, "--base", base, "--head", branch, "--title", title,
                  "--body-file", "-"], stdin=body)
    return url.strip().splitlines()[-1] if url.strip() else ""


def _real_git(args):
    p = subprocess.run(["git", *args], capture_output=True, text=True, timeout=300)
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])}: {p.stderr.strip()}")
    return p.stdout


def _real_gh(args, stdin=None):
    p = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:3])}: {p.stderr.strip()}")
    return p.stdout


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for k in ("repo", "case", "title", "why", "report", "run-url"):
        ap.add_argument(f"--{k}", required=True)
    ap.add_argument("--base", default="main")
    ap.add_argument("--date")
    o = ap.parse_args(argv)
    try:
        print(open_pr(_real_git, _real_gh, o.repo, o.case, o.title, o.why, o.report, o.run_url, o.base, o.date))
    except (ValueError, RuntimeError) as e:
        print(f"audit_pr: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
