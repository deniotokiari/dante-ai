#!/usr/bin/env python3
"""dante events step (design 5.6): list the events a run must handle, after the status.md cursor.

Deterministic, no Claude. Reads `last_handled_at` from status.md on origin/dante/<n> (none → all events), lists
the issue's comments and, when an open dante/<n> PR exists, its conversation comments, reviews and review
comments, and writes them in (created_at, id) order with a `writer` flag (the same check as resolve). Comments
by dante itself or any bot are left out; so are approve-only reviews. The orchestrator reads events only from
this file and never decides who is a writer.

Usage: python3 -I dante_events.py --repo <owner/name> --issue <n> --out <file outside the work tree>
       [--artifacts-dir docs/dante] [--max-runs <n>]

Bodies are redacted here (`redactions` lists what was taken out), so no raw text reaches the session or its log.
With --max-runs (the caller's max_runs_per_issue, 0 = no cap) it also writes `capped=` and `cap_ask=` to
$GITHUB_OUTPUT: capped when status.md has that many `runs` lines and no writer raised the cap with `more`.
"""
import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dante_resolve import gh_is_writer, is_command  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "gh-collab", "scripts"))
from redact import redact, summary  # noqa: E402

# Logins dante posts as: in-session posts use the Claude GitHub App token; the failure and cleanup steps
# use the workflow GITHUB_TOKEN (design 7.2 SP-4).
SELF_LOGINS = frozenset({"claude[bot]", "github-actions[bot]"})
# The plan comment is posted and edited only in-session (claude[bot]); approve ordering and `post --update`
# trust only these.
PLAN_LOGINS = frozenset({"claude[bot]"})
CURSOR_RE = re.compile(r"^last_handled_at:[ \t]*(['\"]?)(\S+)[ \t]+([0-9]+)\1[ \t]*$")
KEY_RE = re.compile(r"^last_handled_at:[ \t]*(.*?)[ \t]*$")
DIR_RE = re.compile(r"^artifacts_dir:[ \t]*(\S+)[ \t]*$", re.M)
DEFAULT_DIR = "docs/dante"


def parse_cursor(status_text):
    """`last_handled_at: <created_at> <id>` from the front-matter, or None."""
    lines = (status_text or "").splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for line in lines[1:]:
        if line.strip() == "---":
            return None
        m = CURSOR_RE.match(line)
        if m:
            return (m.group(2), int(m.group(3)))
    return None


def cursor_state(status_text):
    """("ok", cursor-or-None), or ("bad", raw) when last_handled_at has a value that doesn't parse."""
    cur = parse_cursor(status_text)
    if cur:
        return ("ok", cur)
    lines = (status_text or "").splitlines()
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = KEY_RE.match(line)
        if m and m.group(1).strip("'\"").strip():
            return ("bad", m.group(1))
    return ("ok", None)


def artifacts_dir(claude_md):
    """`artifacts_dir:` from the CLAUDE.md dante block (design 5.13), else docs/dante. Relative paths only."""
    text = claude_md or ""
    b, e = text.find("<!-- dante:begin -->"), text.find("<!-- dante:end -->")
    if b < 0 or e < b:
        return DEFAULT_DIR
    m = DIR_RE.search(text[b:e])
    d = m.group(1).strip("/") if m else ""
    if not d or not re.fullmatch(r"[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*", d) or ".." in d.split("/"):
        return DEFAULT_DIR
    return d


def review_comment_times(reviews, comments):
    """A review comment is ordered by its review's submitted_at (its own created_at is when it was drafted)."""
    submitted = {r.get("id"): r.get("submitted_at") for r in reviews if r.get("submitted_at")}
    out = []
    for c in comments:
        c = dict(c)
        when = submitted.get(c.get("pull_request_review_id"))
        if when:
            c["created_at"] = when
        out.append(c)
    return out


def classify(body, writer, created_at, plan_at):
    """The event's command: "approve" (a writer's bare `/dante approve` newer than the plan comment's last
    update), "approve-stale" (a bare approve at or before it, or with no plan yet), "dante" (another `/dante`
    command), or None (plain text, including an approve with any other text)."""
    if not writer or not is_command(body):
        return None
    if (body or "").rstrip() == "/dante approve":
        return "approve" if plan_at and created_at > plan_at else "approve-stale"
    words = (body or "").splitlines()[0].split()
    if len(words) > 1 and words[1] == "approve":
        return None
    return "dante"


def plan_updated_at(comments, issue):
    """`updated_at` of the newest plan comment for this issue by a PLAN_LOGINS login, or None."""
    mark = f"<!-- dante:plan:{issue} -->"
    times = [c.get("updated_at") or "" for c in comments
             if (c.get("user") or {}).get("login") in PLAN_LOGINS and (c.get("body") or "").rstrip().endswith(mark)]
    return max(times) if times else None


def _key(e):
    return (e["created_at"], int(e["id"]))


def select(raw, cursor, is_writer, plan_at=None, more_ids=frozenset()):
    cache = {}

    def writer(login):
        if login not in cache:
            try:
                cache[login] = bool(is_writer(login))
            except Exception:
                cache[login] = False
        return cache[login]

    out = []
    feedback = False  # a writer's non-approve event earlier in this batch: a later approve predates the revised plan
    for e in sorted(raw, key=_key):
        if cursor is not None and _key(e) <= cursor:
            continue
        if e["author"] in SELF_LOGINS or e.get("author_type") == "Bot" or e["author"].endswith("[bot]"):
            continue
        if e["kind"] == "review" and not (e.get("body") or "").strip() and e.get("state") == "APPROVED":
            continue
        w = writer(e["author"])
        body = e.get("body") or ""
        command = classify(body, w, e["created_at"], plan_at)
        if (e["kind"], int(e["id"])) in more_ids:
            command = "more-runs"
        if command == "approve" and feedback:
            command = "approve-stale"
        if w and command in (None, "dante"):
            feedback = True
        text, kinds = redact(body)
        o = {"kind": e["kind"], "id": int(e["id"]), "created_at": e["created_at"], "author": e["author"],
             "body": text, "writer": w, "command": command}
        if kinds:
            o["redactions"] = summary(kinds)
        if e["kind"] == "review":
            o["state"] = e.get("state")
        if e["kind"] == "review_comment":
            # Replies go to the thread's root comment.
            o.update(path=e.get("path") or "", line=e.get("line"), in_reply_to=int(e.get("in_reply_to") or e["id"]),
                     review_id=e.get("review_id"))
        out.append(o)
    return out


def count_runs(status_text):
    """The entries of status.md's `runs:` list (inline or one `- ` line each), one per dante run."""
    lines = (status_text or "").splitlines()
    n, inside = 0, False
    for line in lines[1:] if lines and lines[0].strip() == "---" else []:
        if line.strip() == "---":
            break
        if line.startswith("runs:"):
            rest, inside = line[5:].strip(), True
            if rest.startswith("["):
                try:
                    return len(json.loads(rest))
                except ValueError:
                    inner = rest.strip("[]").strip()
                    return len([x for x in inner.split(",") if x.strip()])
        elif inside and re.match(r"^\s*-\s+\S", line):
            n += 1
        elif inside and re.match(r"^\S", line):
            break
    return n


def run_cap(raw, issue, runs, max_runs, is_writer):
    """(capped, ask, ids of the `more` replies). Each "run cap" comment by the workflow is answered by the first
    later writer comment that says only `more`; every answer allows max_runs more. `ask`: post the question (it isn't
    already waiting for an answer)."""
    if max_runs <= 0:
        return False, False, frozenset()
    mark, waiting, more = f"<!-- dante:capped:{issue} -->", False, set()
    for e in sorted(raw, key=_key):
        body = (e.get("body") or "").strip()
        if e["author"] in SELF_LOGINS:
            waiting = waiting or body.endswith(mark)
        elif waiting and body.lower() == "more" and is_writer(e["author"]):
            more.add((e["kind"], int(e["id"])))
            waiting = False
    capped = runs >= max_runs * (1 + len(more))
    return capped, capped and not waiting, frozenset(more)


def _run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    return p.returncode, p.stdout, p.stderr


def _values(text):
    """Every JSON value in `text` (gh --paginate prints one array per page), arrays flattened."""
    dec, i, out = json.JSONDecoder(), 0, []
    text = text.strip()
    while i < len(text):
        v, i = dec.raw_decode(text, i)
        out.extend(v if isinstance(v, list) else [v])
        while i < len(text) and text[i].isspace():
            i += 1
    return out


def _gh_list(path):
    rc, out, err = _run(["gh", "api", "--paginate", path])
    if rc != 0:
        raise RuntimeError(f"gh api {path}: {err.strip()}")
    return _values(out)


def _norm(kind, x, when="created_at"):
    user = x.get("user") or {}
    e = {"kind": kind, "id": x["id"], "created_at": x.get(when) or "", "author": user.get("login", ""),
         "author_type": user.get("type", ""), "body": x.get("body") or "", "state": x.get("state")}
    if kind == "review_comment":
        e.update(path=x.get("path") or "", line=x.get("line"), in_reply_to=x.get("in_reply_to_id"),
                 review_id=x.get("pull_request_review_id"))
    return e


def fetch(repo, issue):
    """(normalized events, the issue's raw comments)."""
    issue_comments = _gh_list(f"repos/{repo}/issues/{issue}/comments?per_page=100")
    raw = [_norm("issue_comment", c) for c in issue_comments]
    owner = repo.split("/")[0]
    prs = _gh_list(f"repos/{repo}/pulls?head={owner}:dante/{issue}&state=open&per_page=100")
    for pr in prs:
        n = int(pr["number"])
        raw += [_norm("pr_comment", c) for c in _gh_list(f"repos/{repo}/issues/{n}/comments?per_page=100")]
        reviews = _gh_list(f"repos/{repo}/pulls/{n}/reviews?per_page=100")
        raw += [_norm("review", c, "submitted_at") for c in reviews]
        comments = review_comment_times(reviews, _gh_list(f"repos/{repo}/pulls/{n}/comments?per_page=100"))
        raw += [_norm("review_comment", c) for c in comments]
    return raw, issue_comments


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--issue", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--artifacts-dir", help="default: artifacts_dir from the CLAUDE.md dante block, else docs/dante")
    ap.add_argument("--max-runs", type=int, default=0, help="the run cap per issue; 0 = none")
    a = ap.parse_args(argv)
    if not re.fullmatch(r"[0-9]+", a.issue) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", a.repo):
        print("events: bad --issue or --repo", file=sys.stderr)
        return 2
    rc, top, _ = _run(["git", "rev-parse", "--show-toplevel"])
    out = os.path.realpath(a.out)
    if rc == 0 and top.strip():
        root = os.path.realpath(top.strip())
        if out == root or out.startswith(root + os.sep):
            print("events: --out must be outside the git work tree", file=sys.stderr)
            return 2
    adir = a.artifacts_dir
    if not adir:
        rc, md, _ = _run(["git", "show", "HEAD:CLAUDE.md"])
        adir = artifacts_dir(md if rc == 0 else None)
    branch_rc, _, _ = _run(["git", "rev-parse", "--verify", "-q", f"refs/remotes/origin/dante/{a.issue}"])
    rc, status, _ = _run(["git", "show", f"origin/dante/{a.issue}:{adir}/{a.issue}/status.md"])
    if rc != 0 and branch_rc == 0:
        print(f"events: dante/{a.issue} exists but has no {adir}/{a.issue}/status.md; refusing to replay every event",
              file=sys.stderr)
        return 1
    state, cursor = cursor_state(status) if rc == 0 else ("ok", None)
    if state == "bad":
        print(f"events: last_handled_at does not parse ({cursor!r}); refusing to replay every event", file=sys.stderr)
        return 1
    try:
        raw, issue_comments = fetch(a.repo, a.issue)
    except Exception as e:
        print(f"events: {e}", file=sys.stderr)
        return 1
    plan_at = plan_updated_at(issue_comments, a.issue)
    def is_writer(login):
        return gh_is_writer(a.repo, login)

    capped, ask, more = run_cap(raw, a.issue, count_runs(status) if rc == 0 else 0, a.max_runs, is_writer)
    events = select(raw, cursor, is_writer, plan_at, more)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"capped={str(capped).lower()}\ncap_ask={str(ask).lower()}\n")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"cursor": f"{cursor[0]} {cursor[1]}" if cursor else None, "plan_updated_at": plan_at,
                   "events": events}, f, indent=1)
    print(f"events: {len(events)} event(s) after cursor {cursor}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
