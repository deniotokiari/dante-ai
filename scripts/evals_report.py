#!/usr/bin/env python3
"""The eval report comment on a dante-ai PR (design 5.9): one advisory comment, updated in place.

  python3 -I evals_report.py post --repo <owner/name> --pr <n> --report <report.md> --changed-file <file> --run-url <url>

The report may be missing (the run failed before writing it); the comment then says so. Bodies reach gh only on
stdin. Needs GH_TOKEN.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

MARKER = "<!-- dante-ai:evals -->"
BOT = "github-actions[bot]"
OWN_EVAL = ("evals/", ".github/", "scripts/evals_report.py")


def body(report_text, changed, run_url):
    lines = [MARKER]
    if any(p.startswith(OWN_EVAL) for p in changed):
        lines.append("**this PR changes its own evaluation** (`evals/` or `.github/`): the cases ran from the base "
                     "branch, but read the result with that in mind.")
    lines.append(f"Advisory eval report (not a required check). Run: {run_url}")
    lines.append("")
    if report_text and report_text.strip():
        lines.append(report_text.strip())
    else:
        lines.append(f"the eval run failed before writing a report: {run_url}")
    return "\n".join(lines) + "\n"


def _gh(args, stdin=None):
    p = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:4])}: {p.stderr.strip()}")
    return p.stdout


def post(run_gh, repo, pr, text):
    """Update the newest comment of ours that starts with the marker, or create one."""
    comments = json.loads(run_gh(["api", f"repos/{repo}/issues/{int(pr)}/comments?per_page=100"]) or "[]")
    own = [c for c in comments if (c.get("user") or {}).get("login") == BOT
           and (c.get("body") or "").startswith(MARKER)]
    payload = json.dumps({"body": text})
    if own:
        cid = max(int(c["id"]) for c in own)
        res = json.loads(run_gh(["api", "-X", "PATCH", f"repos/{repo}/issues/comments/{cid}", "--input", "-"], payload))
        return {"action": "updated", "id": int(res.get("id", cid))}
    res = json.loads(run_gh(["api", "-X", "POST", f"repos/{repo}/issues/{int(pr)}/comments", "--input", "-"], payload))
    return {"action": "created", "id": int(res["id"])}


def main(argv=None, run_gh=_gh):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="op", required=True)
    p = sub.add_parser("post")
    p.add_argument("--repo", required=True)
    p.add_argument("--pr", required=True, type=int)
    p.add_argument("--report", required=True)
    p.add_argument("--changed-file", required=True)
    p.add_argument("--run-url", required=True)
    a = ap.parse_args(argv)
    rep = Path(a.report)
    changed = [l.strip() for l in Path(a.changed_file).read_text().splitlines() if l.strip()] \
        if Path(a.changed_file).is_file() else []
    res = post(run_gh, a.repo, a.pr, body(rep.read_text() if rep.is_file() else None, changed, a.run_url))
    print(res["action"], res["id"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
