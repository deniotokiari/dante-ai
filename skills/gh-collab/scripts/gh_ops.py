#!/usr/bin/env python3
"""gh-collab writes in Actions mode (design 5.5, 5.6): marker comments and stage labels.

Deterministic, so the model never builds `gh api` calls by hand. Bodies are read from files and sent on stdin,
never on a command line. Only runs when GITHUB_ACTIONS=true.

  gh_ops.py post --repo R --issue N --kind K --id ID --body-file F [--update]
  gh_ops.py label --repo R --issue N --stage none|needs-input|awaiting-approval|building|in-review
  gh_ops.py ensure-dante --repo R --issue N
  gh_ops.py cleanup --repo R --issue N
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "scripts"))
from dante_events import SELF_LOGINS, _values  # noqa: E402

LABELS = {
    "dante": "5319e7",
    "dante:needs-input": "d93f0b",
    "dante:awaiting-approval": "fbca04",
    "dante:building": "1d76db",
    "dante:in-review": "0e8a16",
}
STAGES = ("needs-input", "awaiting-approval", "building", "in-review")
KINDS = ("plan", "questions", "status", "stopped", "cleanup")
ID_RE = re.compile(r"^([0-9]+|local-[a-z0-9]+(-[a-z0-9]+)*)$")
CLEANUP_TEXT = "dante stopped: the `dante` label was removed. The branch and any PR stay for a human; add the label again to resume."


def marker(kind, id):
    if kind not in KINDS or not ID_RE.match(str(id)):
        raise ValueError(f"bad marker kind or id: {kind!r} {id!r}")
    return f"<!-- dante:{kind}:{id} -->"


def _get_list(run_gh, path):
    return _values(run_gh(["api", "--paginate", path]))


def _send(run_gh, method, path, payload=None):
    args = ["api", "-X", method, path]
    if payload is None:
        return run_gh(args)
    return run_gh(args + ["--input", "-"], json.dumps(payload))


def post(run_gh, repo, issue, kind, id, text, update=False):
    mark = marker(kind, id)
    body = text.rstrip("\n") + "\n\n" + mark
    if update:
        own = [c for c in _get_list(run_gh, f"repos/{repo}/issues/{int(issue)}/comments?per_page=100")
               if (c.get("user") or {}).get("login") in SELF_LOGINS
               and (c.get("body") or "").rstrip().endswith(mark)]
        if own:
            newest = max(own, key=lambda c: int(c["id"]))
            return json.loads(_send(run_gh, "PATCH", f"repos/{repo}/issues/comments/{int(newest['id'])}",
                                    {"body": body}))
    return json.loads(_send(run_gh, "POST", f"repos/{repo}/issues/{int(issue)}/comments", {"body": body}))


def _ensure_labels(run_gh, repo, names):
    have = {lb.get("name") for lb in _get_list(run_gh, f"repos/{repo}/labels?per_page=100")}
    for n in names:
        if n not in have:
            _send(run_gh, "POST", f"repos/{repo}/labels", {"name": n, "color": LABELS[n]})


def _issue_labels(run_gh, repo, issue):
    return [lb.get("name") for lb in _get_list(run_gh, f"repos/{repo}/issues/{int(issue)}/labels?per_page=100")]


def label(run_gh, repo, issue, stage):
    if stage != "none" and stage not in STAGES:
        raise ValueError(f"bad stage: {stage!r}")
    want = None if stage == "none" else f"dante:{stage}"
    _ensure_labels(run_gh, repo, list(LABELS))
    current = _issue_labels(run_gh, repo, issue)
    for n in current:
        if n in LABELS and n != "dante" and n != want:
            _send(run_gh, "DELETE", f"repos/{repo}/issues/{int(issue)}/labels/{urllib.parse.quote(n, safe='')}")
    if want and want not in current:
        _send(run_gh, "POST", f"repos/{repo}/issues/{int(issue)}/labels", {"labels": [want]})


def ensure_dante(run_gh, repo, issue):
    _ensure_labels(run_gh, repo, ["dante"])
    if "dante" not in _issue_labels(run_gh, repo, issue):
        _send(run_gh, "POST", f"repos/{repo}/issues/{int(issue)}/labels", {"labels": ["dante"]})


def cleanup(run_gh, repo, issue):
    for n in _issue_labels(run_gh, repo, issue):
        if n in LABELS and n != "dante":
            _send(run_gh, "DELETE", f"repos/{repo}/issues/{int(issue)}/labels/{urllib.parse.quote(n, safe='')}")
    return post(run_gh, repo, issue, "cleanup", str(int(issue)), CLEANUP_TEXT)


def _real_gh(args, stdin=None):
    p = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:4])}: {p.stderr.strip()}")
    return p.stdout


def main(argv=None, run_gh=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("post", "label", "ensure-dante", "cleanup"):
        s = sub.add_parser(name)
        s.add_argument("--repo", required=True)
        s.add_argument("--issue", required=True, type=int)
        if name == "post":
            s.add_argument("--kind", required=True, choices=KINDS)
            s.add_argument("--id", required=True)
            s.add_argument("--body-file", required=True)
            s.add_argument("--update", action="store_true")
        if name == "label":
            s.add_argument("--stage", required=True, choices=("none",) + STAGES)
    a = ap.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") != "true":
        print("gh_ops: writes to GitHub only in Actions mode (GITHUB_ACTIONS=true); locally, print instead",
              file=sys.stderr)
        return 2
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", a.repo):
        print("gh_ops: bad --repo", file=sys.stderr)
        return 2
    gh = run_gh or _real_gh
    try:
        if a.cmd == "post":
            with open(a.body_file, encoding="utf-8") as f:
                res = post(gh, a.repo, a.issue, a.kind, a.id, f.read(), update=a.update)
            print(res.get("html_url", ""), res.get("updated_at", ""))
        elif a.cmd == "label":
            label(gh, a.repo, a.issue, a.stage)
        elif a.cmd == "ensure-dante":
            ensure_dante(gh, a.repo, a.issue)
        else:
            cleanup(gh, a.repo, a.issue)
    except (RuntimeError, ValueError, OSError) as e:
        print(f"gh_ops: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
