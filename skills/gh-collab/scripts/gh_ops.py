#!/usr/bin/env python3
"""gh-collab writes in Actions mode (design 5.5, 5.6): marker comments and stage labels.

Deterministic, so the model never builds `gh api` calls by hand. Bodies are read from files and sent on stdin,
never on a command line. Only runs when GITHUB_ACTIONS=true.

  gh_ops.py post --repo R --issue N --kind K --id ID --body-file F [--update]
  gh_ops.py label --repo R --issue N --stage none|needs-input|awaiting-approval|building|in-review
  gh_ops.py ensure-dante --repo R --issue N
  gh_ops.py cleanup --repo R --issue N
  gh_ops.py pr-open --repo R --issue N --base B --title-file T --body-file F   (prints: <number> <url> created|updated)
  gh_ops.py pr-ready --repo R --pr N
  gh_ops.py pr-state --repo R --issue N   (prints: none|open|merged|closed <number or ->)
  gh_ops.py review-post --repo R --pr N --issue I --head SHA --body-file F [--comments-file J]
                                                     (prints: <review id> posted|exists <inline count>)
  gh_ops.py reply --repo R --pr N --comment-id C --body-file F
  gh_ops.py resolve-threads --repo R --pr N --issue I [--keep-head SHA]   (prints: <threads resolved>)
  gh_ops.py merged --repo R --issue N --pr P [--note-file F]   (prints: posted|exists; the `merged` job)
  gh_ops.py close --repo R --issue N   (closes it as completed; prints: closed|exists; a chore audit's end)
  gh_ops.py split --repo R --issue N --slices-file J --status-path <root>/N/status.md
                    (only while origin/dante/N's status.md says split: pending; prints {"children": {S-n: n}, "deviations"})
  gh_ops.py links --repo R --issue N   (prints {"parent", "slice", "api_parent", "blocked_by": [{number, state}]})
  gh_ops.py attachments --repo R --issue N --out DIR   (downloads the issue body's GitHub-hosted images into DIR;
                    prints {"saved": [paths], "failed": [{"image": n, "reason"}]}; read-only on GitHub)
  gh_ops.py intake --repo R --issue N [--comments]   (prints the issue as JSON, title and body redacted; read-only,
                    also outside Actions)
In an Actions run (DANTE_ID set) every op is pinned: --repo must be $GITHUB_REPOSITORY, --issue $DANTE_ID, and
--pr a PR from this repository's own branch dante/$DANTE_ID.
  gh_ops.py push --repo R --issue N   (git push of dante/N, only from branch dante/N)
"""
import argparse
import json
import os
import re
import subprocess
import sys
import html
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "scripts"))
from dante_events import PLAN_LOGINS, SELF_LOGINS, _values  # noqa: E402
from dante_resolve import LOGIN_RE, WRITER_ROLES  # noqa: E402
from redact import redact, summary  # noqa: E402

LABELS = {
    "dante": "5319e7",
    "dante:needs-input": "d93f0b",
    "dante:awaiting-approval": "fbca04",
    "dante:building": "1d76db",
    "dante:in-review": "0e8a16",
}
STAGES = ("needs-input", "awaiting-approval", "building", "in-review")
KINDS = ("plan", "questions", "status", "stopped", "cleanup", "merged", "blocked", "capped")
MAX_SLICES = 10  # split creates issues: a bound on what one plan (or text planted in it) can create
# Only the trailer `split` writes counts: the marker is the body's last line, and "Blocked by" the line before it.
CHILD_RE = re.compile(r"<!-- dante:child:([0-9]+):(S-[0-9]+) -->\s*\Z")
TRAILER_BLOCKED_RE = re.compile(r"(?m)^Blocked by ((?:#[0-9]+(?:, )?)+)\.\s*<!-- dante:child:[0-9]+:S-[0-9]+ -->\s*\Z")
PLANTED_RE = re.compile(r"(?mi)^.*(<!--\s*dante:|^\s*blocked by\b|^\s*part of #).*\n?")
PENDING_RE = re.compile(r"(?m)^split:\s*pending\s*$")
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
               if (c.get("user") or {}).get("login") in PLAN_LOGINS
               and (c.get("body") or "").rstrip().endswith(mark)]
        if own:
            newest = max(own, key=lambda c: int(c["id"]))
            return json.loads(_send(run_gh, "PATCH", f"repos/{repo}/issues/comments/{int(newest['id'])}",
                                    {"body": body}))
    return json.loads(_send(run_gh, "POST", f"repos/{repo}/issues/{int(issue)}/comments", {"body": body}))


def _delete_label(run_gh, repo, issue, name):
    """Remove a label from the issue; one already gone (HTTP 404) counts as removed."""
    try:
        _send(run_gh, "DELETE", f"repos/{repo}/issues/{int(issue)}/labels/{urllib.parse.quote(name, safe='')}")
    except RuntimeError as e:
        if "HTTP 404" not in str(e):
            raise


def _ensure_labels(run_gh, repo, names):
    for n in names:
        try:
            run_gh(["api", f"repos/{repo}/labels/{urllib.parse.quote(n, safe='')}"])
        except RuntimeError as e:
            if "HTTP 404" not in str(e):
                raise
            _send(run_gh, "POST", f"repos/{repo}/labels", {"name": n, "color": LABELS[n]})


def _issue_labels(run_gh, repo, issue):
    return [lb.get("name") for lb in _get_list(run_gh, f"repos/{repo}/issues/{int(issue)}/labels?per_page=100")]


def label(run_gh, repo, issue, stage):
    if stage != "none" and stage not in STAGES:
        raise ValueError(f"bad stage: {stage!r}")
    want = None if stage == "none" else f"dante:{stage}"
    current = _issue_labels(run_gh, repo, issue)
    for n in current:
        if n in LABELS and n != "dante" and n != want:
            _delete_label(run_gh, repo, issue, n)
    if want and want not in current:
        _ensure_labels(run_gh, repo, [want])
        _send(run_gh, "POST", f"repos/{repo}/issues/{int(issue)}/labels", {"labels": [want]})


def ensure_dante(run_gh, repo, issue):
    if "dante" not in _issue_labels(run_gh, repo, issue):
        _ensure_labels(run_gh, repo, ["dante"])
        _send(run_gh, "POST", f"repos/{repo}/issues/{int(issue)}/labels", {"labels": ["dante"]})


def cleanup(run_gh, repo, issue):
    for n in _issue_labels(run_gh, repo, issue):
        if n in LABELS and n != "dante":
            _delete_label(run_gh, repo, issue, n)
    return post(run_gh, repo, issue, "cleanup", str(int(issue)), CLEANUP_TEXT)


def merged(run_gh, repo, issue, pr, note=""):
    """After a merged dante PR (design 5.6 `merged` job, gap F1): remove the stage labels (`dante` stays) and post one
    "done: merged in #<pr>." comment with the release note. The orchestrator's own PR-state exit posts the same text
    as a `status` comment; whichever comes second posts nothing."""
    for n in _issue_labels(run_gh, repo, issue):
        if n in LABELS and n != "dante":
            _delete_label(run_gh, repo, issue, n)
    text = f"done: merged in #{int(pr)}"
    marks = (marker("merged", str(int(issue))), marker("status", str(int(issue))))
    for c in _get_list(run_gh, f"repos/{repo}/issues/{int(issue)}/comments?per_page=100"):
        body = (c.get("body") or "").rstrip()
        if (c.get("user") or {}).get("login") in SELF_LOGINS and body.endswith(marks) and \
                re.search(re.escape(text) + r"(?![0-9])", body):
            return {"posted": False}
    msg = text + "." + ("\n\n" + note.strip() if note.strip() else "")
    post(run_gh, repo, issue, "merged", str(int(issue)), msg)
    return {"posted": True}


def close(run_gh, repo, issue):
    """Close the issue as completed (a `chore` audit's end, design 5.3); `exists` when it is already closed."""
    state = json.loads(_send(run_gh, "GET", f"repos/{repo}/issues/{int(issue)}") or "{}").get("state")
    if state == "closed":
        return "exists"
    _send(run_gh, "PATCH", f"repos/{repo}/issues/{int(issue)}", {"state": "closed", "state_reason": "completed"})
    return "closed"


def _try(run_gh, method, path, payload=None):
    """A sub-issue or dependency call the token may not be allowed (SP-23): (answer or None, error or None)."""
    try:
        return json.loads(_send(run_gh, method, path, payload) or "null"), None
    except RuntimeError as e:
        return None, str(e).splitlines()[0][:200]


def _order(slices):
    """Slices in dependency order; ValueError (before any write) on a duplicate id, an unknown dependency or a cycle."""
    if not 2 <= len(slices) <= MAX_SLICES:
        raise ValueError(f"a split has 2 to {MAX_SLICES} slices, not {len(slices)}")
    ids = [s["id"] for s in slices]
    if len(set(ids)) != len(ids) or not all(re.fullmatch(r"S-[0-9]+", i) for i in ids):
        raise ValueError(f"slice ids must be unique S-n: {ids}")
    by = {s["id"]: s for s in slices}
    for s in slices:
        for d in s.get("depends_on") or []:
            if d not in by or d == s["id"]:
                raise ValueError(f"{s['id']} depends on {d}, which is not another slice")
    done, out = set(), []
    while len(out) < len(slices):
        ready = [s for s in slices if s["id"] not in done and set(s.get("depends_on") or []) <= done]
        if not ready:
            raise ValueError("slice dependencies form a cycle")
        for s in ready:
            done.add(s["id"])
            out.append(s)
    return out


def _own_children(run_gh, repo, parent, since):
    """{S-n: issue} for issues dante created for this parent: its trailing marker, on an issue opened by the
    session's own login (PLAN_LOGINS; any workflow can open issues as github-actions[bot])."""
    found = {}
    q = urllib.parse.urlencode({"state": "all", "per_page": 100, "since": since or "1970-01-01T00:00:00Z"})
    for i in _get_list(run_gh, f"repos/{repo}/issues?{q}"):
        m = CHILD_RE.search(i.get("body") or "")
        if m and int(m.group(1)) == int(parent) and (i.get("user") or {}).get("login") in PLAN_LOGINS \
                and "pull_request" not in i:
            found.setdefault(m.group(2), i)
    return found


def split(run_gh, repo, issue, slices, status_text):
    """Design 5.3 Splitting: one unlabeled child issue per slice, in dependency order, linked as sub-issues with
    "blocked by" links; a child that already exists (dante's marker) is reused. API refusals become deviations.
    Runs only while the pushed status.md says `split: pending`, and never makes a parent's children exceed
    MAX_SLICES in all."""
    if not PENDING_RE.search(status_text or ""):
        raise ValueError("split runs only while the pushed status.md says split: pending")
    order = _order(slices)
    p = json.loads(_send(run_gh, "GET", f"repos/{repo}/issues/{int(issue)}"))
    subs, _ = _try(run_gh, "GET", f"repos/{repo}/issues/{int(issue)}/sub_issues")
    sub_ids = {s.get("id") for s in (subs if isinstance(subs, list) else [])}
    existing = _own_children(run_gh, repo, issue, p.get("created_at"))
    if len(set(existing) | {s["id"] for s in order}) > MAX_SLICES:
        raise ValueError(f"#{int(issue)} would have more than {MAX_SLICES} children")
    children, ids, deviations = {}, {}, []
    for s in order:
        deps = [children[d] for d in s.get("depends_on") or []]
        if s["id"] in existing:
            c = existing[s["id"]]
        else:
            body = PLANTED_RE.sub("", s.get("body") or "").strip() + f"\n\nPart of #{int(issue)}."
            if deps:
                body += "\n\nBlocked by " + ", ".join(f"#{d}" for d in deps) + "."
            body += "\n\n" + f"<!-- dante:child:{int(issue)}:{s['id']} -->"
            c = json.loads(_send(run_gh, "POST", f"repos/{repo}/issues",
                                 {"title": f"{p.get('title', '')} — {s['id']} {s['title']}", "body": body}))
        children[s["id"]], ids[s["id"]] = int(c["number"]), c.get("id")
        if c.get("id") not in sub_ids:
            _, err = _try(run_gh, "POST", f"repos/{repo}/issues/{int(issue)}/sub_issues", {"sub_issue_id": c.get("id")})
            if err:
                deviations.append(f"sub-issue link #{c['number']} refused: {err}")
        if deps:
            have, _ = _try(run_gh, "GET", f"repos/{repo}/issues/{int(c['number'])}/dependencies/blocked_by")
            have = {b.get("number") for b in (have if isinstance(have, list) else [])}
            for d in s.get("depends_on") or []:
                if children[d] in have:
                    continue
                _, err = _try(run_gh, "POST", f"repos/{repo}/issues/{int(c['number'])}/dependencies/blocked_by",
                              {"issue_id": ids[d]})
                if err:
                    deviations.append(f"blocked-by link #{c['number']} ← #{children[d]} refused: {err}")
    return {"children": children, "deviations": deviations}


def links(run_gh, repo, issue):
    """A child's parent, slice and blockers (design 5.3). Parent and slice come from dante's own trailing marker
    (an issue opened by PLAN_LOGINS); the sub-issue API only confirms (`api_parent`). Blockers: the API and the
    trailer's "Blocked by" line together; a blocker that can't be read has state `unknown`."""
    i = json.loads(_send(run_gh, "GET", f"repos/{repo}/issues/{int(issue)}"))
    body = i.get("body") or ""
    own = (i.get("user") or {}).get("login") in PLAN_LOGINS
    m = CHILD_RE.search(body) if own else None
    parent, slice_id = (int(m.group(1)), m.group(2)) if m else (None, None)
    par, _ = _try(run_gh, "GET", f"repos/{repo}/issues/{int(issue)}/parent")
    api_parent = par.get("number") if isinstance(par, dict) else None
    api, _ = _try(run_gh, "GET", f"repos/{repo}/issues/{int(issue)}/dependencies/blocked_by")
    blocked = {b["number"]: b.get("state") for b in (api if isinstance(api, list) else []) if "number" in b}
    t = TRAILER_BLOCKED_RE.search(body) if m else None
    for n in re.findall(r"#([0-9]+)", t.group(1) if t else ""):
        if int(n) not in blocked:
            got, _ = _try(run_gh, "GET", f"repos/{repo}/issues/{int(n)}")
            blocked[int(n)] = (got or {}).get("state", "unknown") if isinstance(got, dict) else "unknown"
    return {"parent": parent, "slice": slice_id, "api_parent": api_parent,
            "blocked_by": [{"number": n, "state": blocked[n]} for n in sorted(blocked)]}


def _run_prs(run_gh, repo, issue):
    """PRs of any state from this repo's own branch dante/<issue> (fork PRs never match), newest first."""
    head = f"dante/{int(issue)}"
    owner = repo.split("/")[0]
    prs = [p for p in _get_list(run_gh, f"repos/{repo}/pulls?head={owner}:{head}&state=all&per_page=100")
           if (p.get("head") or {}).get("ref") == head]
    return head, sorted(prs, key=lambda p: int(p["number"]), reverse=True)


def _pr_state(p):
    if p.get("state") == "open":
        return "open"
    return "merged" if p.get("merged_at") else "closed"


def pr_state(run_gh, repo, issue):
    """(state, number) of the newest PR for dante/<issue>; ("none", None) when there is none."""
    _, prs = _run_prs(run_gh, repo, issue)
    if not prs:
        return "none", None
    return _pr_state(prs[0]), int(prs[0]["number"])


AUTOMERGE_RE = re.compile(r"^auto-merge: (armed|refused: .+|disarmed: .+?)(?: at `[0-9a-f]+`.*)?$")


def automerge_state(run_gh, repo, issue):
    """The auto-merge gate's last word on the open dante/<issue> PR, for status.md `automerge:` (design 5.5,
    5.12): `armed`, `refused: <rule>`, `disarmed: <why>`, or `off` (no gate comment by dante or a writer)."""
    _, prs = _run_prs(run_gh, repo, issue)
    found = [p for p in prs if _pr_state(p) == "open"]
    if not found:
        return "off"
    mark = f"<!-- dante:automerge:{int(issue)} -->"
    last = "off"
    for c in _get_list(run_gh, f"repos/{repo}/issues/{int(found[0]['number'])}/comments?per_page=100"):
        body = (c.get("body") or "").rstrip()
        if not body.endswith(mark):
            continue
        login = (c.get("user") or {}).get("login", "")
        if login not in SELF_LOGINS:
            try:
                perm = json.loads(run_gh(["api", f"repos/{repo}/collaborators/{login}/permission"]))
            except (RuntimeError, ValueError):
                continue
            if perm.get("permission") not in ("admin", "maintain", "write"):
                continue
        m = AUTOMERGE_RE.match(body.splitlines()[0])
        if m:
            last = m.group(1)
    return last


def pr_open(run_gh, repo, issue, base, title, text):
    """The open PR for head dante/<issue>: update its body, or create it as a draft. Never a second PR: once a PR
    for the branch was merged or closed, refuse."""
    head, prs = _run_prs(run_gh, repo, issue)
    found = [p for p in prs if _pr_state(p) == "open"]
    if not found and prs:
        raise RuntimeError(f"PR #{prs[0]['number']} for {head} is {_pr_state(prs[0])}; not opening another")
    if found:
        number = int(found[0]["number"])
        res = json.loads(_send(run_gh, "PATCH", f"repos/{repo}/pulls/{number}", {"body": text}))
        return {"number": number, "html_url": res.get("html_url", ""), "created": False}
    res = json.loads(_send(run_gh, "POST", f"repos/{repo}/pulls",
                           {"head": head, "base": base, "title": title, "body": text, "draft": True}))
    return {"number": int(res["number"]), "html_url": res.get("html_url", ""), "created": True}


READY_MUTATION = ("mutation($id: ID!) { markPullRequestReadyForReview(input: {pullRequestId: $id}) "
                  "{ pullRequest { isDraft } } }")


def pr_ready(run_gh, repo, number):
    """Mark a draft PR ready (GraphQL; REST has no endpoint). An already-ready PR is left alone."""
    p = json.loads(run_gh(["api", f"repos/{repo}/pulls/{int(number)}"]))
    if not p.get("draft"):
        return
    _send(run_gh, "POST", "graphql", {"query": READY_MUTATION, "variables": {"id": p["node_id"]}})


# GraphQL shows a bot's login without the "[bot]" suffix (spike SP-20); the type must be Bot too, since a
# human account could be named "claude".
THREAD_LOGINS = frozenset({"claude"})

THREADS_QUERY = ("query($owner: String!, $name: String!, $number: Int!, $after: String) { repository(owner: $owner, name: $name) "
                 "{ pullRequest(number: $number) { reviewThreads(first: 100, after: $after) { pageInfo { hasNextPage endCursor } nodes { id isResolved "
                 "comments(first: 1) { nodes { body author { login __typename } } } } } } } }")
RESOLVE_MUTATION = "mutation($id: ID!) { resolveReviewThread(input: {threadId: $id}) { thread { isResolved } } }"


def review_post(run_gh, repo, pr, issue, head, text, comments):
    """Post dante's COMMENT review for `head` (never APPROVE or REQUEST_CHANGES), once per head. Inline comments
    that GitHub refuses (HTTP 422: a line outside the diff) move into the body, so no finding is lost."""
    mark = f"<!-- dante:review:{int(issue)}:{head} -->"
    path = f"repos/{repo}/pulls/{int(pr)}/reviews"
    for r in _get_list(run_gh, f"{path}?per_page=100"):
        if (r.get("user") or {}).get("login") in PLAN_LOGINS and (r.get("body") or "").rstrip().endswith(mark):
            return {"id": int(r["id"]), "posted": False, "inline": 0}
    body = f"{text.rstrip()}\n\n{mark}"
    payload = {"event": "COMMENT", "commit_id": head, "body": body}
    if comments:
        # The marker on each inline comment is how resolve-threads tells dante's threads from those of any
        # other workflow that posts as the same Claude App.
        payload["comments"] = [{"path": c["path"], "line": int(c["line"]), "side": "RIGHT",
                                "body": f"{c['body'].rstrip()}\n\n{mark}"} for c in comments]
        try:
            res = json.loads(_send(run_gh, "POST", path, payload))
            return {"id": int(res["id"]), "posted": True, "inline": len(comments)}
        except RuntimeError as e:
            if "HTTP 422" not in str(e):
                raise
        moved = "\n".join(f"- `{c['path']}:{int(c['line'])}`: {c['body']}" for c in comments)
        payload = {"event": "COMMENT", "commit_id": head,
                   "body": f"{text.rstrip()}\n\n**Blocking findings** (lines outside the diff):\n{moved}\n\n{mark}"}
    res = json.loads(_send(run_gh, "POST", path, payload))
    return {"id": int(res["id"]), "posted": True, "inline": 0}


def reply(run_gh, repo, pr, issue, event_id, comment_id, text):
    """Reply in the review thread whose root comment is `comment_id`, answering event `event_id`, once: the reply
    carries `<!-- dante:reply:<issue>:<event_id> -->`, and when dante's reply with that marker is already in the
    thread nothing is posted (a later sweep after a lost result can't double-reply)."""
    mark = f"<!-- dante:reply:{int(issue)}:{int(event_id)} -->"
    for c in _get_list(run_gh, f"repos/{repo}/pulls/{int(pr)}/comments?per_page=100"):
        if (c.get("in_reply_to_id") == int(comment_id) and (c.get("user") or {}).get("login") in PLAN_LOGINS
                and (c.get("body") or "").rstrip().endswith(mark)):
            return {"posted": False, "id": int(c["id"]), "html_url": c.get("html_url", "")}
    res = json.loads(_send(run_gh, "POST", f"repos/{repo}/pulls/{int(pr)}/comments/{int(comment_id)}/replies",
                           {"body": f"{text.rstrip()}\n\n{mark}"}))
    return {"posted": True, "id": int(res["id"]), "html_url": res.get("html_url", "")}


def resolve_threads(run_gh, repo, pr, issue, keep_head=None):
    """Resolve open threads that dante started for this issue (first comment by the Claude App and carrying this
    issue's review marker). A human's thread, or another workflow's, is never touched, even with a dante reply.
    Threads of the review for `keep_head` stay open: they are the current review's open findings."""
    prefix = f"<!-- dante:review:{int(issue)}:"
    keep = f"{prefix}{keep_head} -->" if keep_head else None
    owner, name = repo.split("/")
    nodes, after = [], None
    while True:
        data = json.loads(_send(run_gh, "POST", "graphql", {"query": THREADS_QUERY, "variables": {
            "owner": owner, "name": name, "number": int(pr), "after": after}}))
        page = data["data"]["repository"]["pullRequest"]["reviewThreads"]
        nodes += page["nodes"]
        info = page.get("pageInfo") or {}
        if not info.get("hasNextPage") or info.get("endCursor") in (None, after):
            break
        after = info["endCursor"]
    done = 0
    for t in nodes:
        first = (t.get("comments") or {}).get("nodes") or [{}]
        author = first[0].get("author") or {}
        body = first[0].get("body") or ""
        if t.get("isResolved") or author.get("__typename") != "Bot" or author.get("login") not in THREAD_LOGINS:
            continue
        if prefix not in body or (keep and keep in body):
            continue
        _send(run_gh, "POST", "graphql", {"query": RESOLVE_MUTATION, "variables": {"id": t["id"]}})
        done += 1
    return done


def _writer(run_gh, repo, login):
    if not LOGIN_RE.match(login or "") or login.endswith("[bot]"):
        return False
    try:
        return json.loads(run_gh(["api", f"repos/{repo}/collaborators/{login}/permission"])).get("role_name") in WRITER_ROLES
    except (RuntimeError, ValueError):
        return False


def intake(run_gh, repo, issue, comments=False):
    """The issue with every text redacted before anything reads it (design 5.2 gh-collab). Read-only. `comments` is
    for local runs: in Actions the events file has them."""
    i = json.loads(run_gh(["api", f"repos/{repo}/issues/{int(issue)}"]))
    if "pull_request" in i:
        raise ValueError(f"#{int(issue)} is a pull request, not an issue")
    title, k1 = redact(i.get("title") or "")
    body, k2 = redact(i.get("body") or "")
    login = (i.get("user") or {}).get("login", "")
    out = {"number": int(issue), "title": title, "body": body, "redactions": summary(k1 + k2), "author": login,
           "author_writer": _writer(run_gh, repo, login), "state": i.get("state"), "url": i.get("html_url", ""),
           "labels": [lb.get("name") for lb in i.get("labels") or []]}
    if comments:
        cache, out["comments"] = {}, []
        for c in _get_list(run_gh, f"repos/{repo}/issues/{int(issue)}/comments?per_page=100"):
            who = (c.get("user") or {}).get("login", "")
            if who not in cache:
                cache[who] = _writer(run_gh, repo, who)
            text, kinds = redact(c.get("body") or "")
            out["comments"].append({"author": who, "writer": cache[who], "created_at": c.get("created_at"),
                                    "body": text, "redactions": summary(kinds)})
    return out


def _comments_file(path):
    with open(path, encoding="utf-8") as f:
        items = json.load(f)
    if not isinstance(items, list):
        raise ValueError("--comments-file must hold a JSON list")
    for c in items:
        if not (isinstance(c, dict) and isinstance(c.get("path"), str) and c["path"].strip()
                and type(c.get("line")) is int and c["line"] > 0
                and isinstance(c.get("body"), str) and c["body"].strip()):
            raise ValueError(f"bad inline comment {c!r}: needs path, line (int) and body")
    return items


def push(run_git, issue):
    """Push branch dante/<issue> to origin, only when it is the current branch: never another ref (the allow-list
    entry for this script is what lets an Actions run push without a permission prompt)."""
    head = f"dante/{int(issue)}"
    branch = run_git(["rev-parse", "--abbrev-ref", "HEAD"]).strip()
    if branch != head:
        raise ValueError(f"current branch is {branch!r}, not {head}; not pushing")
    run_git(["push", "-u", "origin", f"refs/heads/{head}:refs/heads/{head}"])


# --- attachments (design 5.2 gh-collab, SP-7) -------------------------------------------------------------
# The REST API's body_html carries each uploaded image as a signed, short-lived URL (private-user-images…?jwt=…),
# which downloads without a token, also for a private repository. Only GitHub's own image hosts are fetched: an
# external image (camo proxy, any other host) is the author's server, and fetching it would tell them the runner's
# address. The signed URLs are never printed or written: they are credentials for a few minutes.
IMAGE_HOSTS = ("private-user-images.githubusercontent.com", "user-images.githubusercontent.com")
ATTACH_MAX = 10
ATTACH_BYTES = 10 * 1024 * 1024
_MAGIC = ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpg"), (b"GIF87a", "gif"), (b"GIF89a", "gif"))


def _image_urls(body_html):
    urls = []
    for src in re.findall(r"<img\b[^>]*?\bsrc=\"([^\"]+)\"", body_html or ""):
        u = html.unescape(src)
        parts = urllib.parse.urlsplit(u)
        if parts.scheme == "https" and parts.hostname in IMAGE_HOSTS and u not in urls:
            urls.append(u)
    return urls


def _kind(data):
    for magic, ext in _MAGIC:
        if data.startswith(magic):
            return ext
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def _real_fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "dante-gh-ops"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read(ATTACH_BYTES + 1)
    return data


def attachments(run_gh, repo, issue, out, fetch=None):
    fetch = fetch or _real_fetch
    issue_json = json.loads(run_gh(["api", f"repos/{repo}/issues/{int(issue)}",
                                    "-H", "Accept: application/vnd.github.full+json"]))
    urls = _image_urls(issue_json.get("body_html", ""))
    os.makedirs(out, exist_ok=True)
    saved, failed = [], []
    for n, url in enumerate(urls, 1):
        if n > ATTACH_MAX:
            failed.append({"image": n, "reason": f"more than {ATTACH_MAX} images"})
            continue
        try:
            data = fetch(url)
        except Exception as e:  # noqa: BLE001 - any download failure becomes an open question, never a stop
            failed.append({"image": n, "reason": f"download failed ({type(e).__name__})"})
            continue
        if len(data) > ATTACH_BYTES:
            failed.append({"image": n, "reason": f"over {ATTACH_BYTES // (1024 * 1024)} MB"})
            continue
        ext = _kind(data)
        if not ext:
            failed.append({"image": n, "reason": "not a PNG, JPEG, GIF or WebP image"})
            continue
        path = os.path.join(out, f"issue-{int(issue)}-image-{n}.{ext}")
        with open(path, "wb") as f:
            f.write(data)
        saved.append(path)
    return {"saved": saved, "failed": failed}


def _real_git(args):
    p = subprocess.run(["git", *args], capture_output=True, text=True, timeout=300)
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])}: {p.stderr.strip()}")
    return p.stdout


def _real_gh(args, stdin=None):
    p = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:4])}: {p.stderr.strip()}")
    return p.stdout


def _pin(run_gh, a):
    """In an Actions run (DANTE_ID set by the workflow), refuse any other repo, issue or PR: the allow-list entry for
    this script skips the permission classifier, so its arguments must not reach beyond this run."""
    run_id = os.environ.get("DANTE_ID")
    if not run_id:
        return
    own = os.environ.get("GITHUB_REPOSITORY")
    if own and a.repo != own:
        raise ValueError(f"--repo {a.repo} is not this repository ({own})")
    if getattr(a, "issue", None) is not None and str(a.issue) != run_id:
        raise ValueError(f"--issue {a.issue} is not this run's issue ({run_id})")
    if getattr(a, "pr", None) is not None:
        p = json.loads(run_gh(["api", f"repos/{a.repo}/pulls/{int(a.pr)}"]))
        head = p.get("head") or {}
        if head.get("ref") != f"dante/{run_id}" or (head.get("repo") or {}).get("full_name") != a.repo:
            raise ValueError(f"PR #{a.pr} is not this run's PR (head dante/{run_id} in {a.repo})")


def main(argv=None, run_gh=None, run_git=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("post", "label", "ensure-dante", "cleanup", "pr-open", "pr-ready", "pr-state", "review-post",
                 "reply", "resolve-threads", "push", "merged", "close", "split", "links", "automerge-state",
                 "attachments", "intake"):
        s = sub.add_parser(name)
        s.add_argument("--repo", required=True)
        if name in ("pr-ready", "review-post", "reply", "resolve-threads", "merged"):
            s.add_argument("--pr", required=True, type=int)
        if name != "pr-ready":
            s.add_argument("--issue", required=True, type=int)
        if name == "review-post":
            s.add_argument("--head", required=True)
            s.add_argument("--body-file", required=True)
            s.add_argument("--comments-file")
        if name == "resolve-threads":
            s.add_argument("--keep-head")
        if name == "merged":
            s.add_argument("--note-file")
        if name == "split":
            s.add_argument("--slices-file", required=True)
            s.add_argument("--status-path", required=True)
        if name == "reply":
            s.add_argument("--comment-id", required=True, type=int)
            s.add_argument("--event-id", required=True, type=int)
            s.add_argument("--body-file", required=True)
        if name == "pr-open":
            s.add_argument("--base", required=True)
            s.add_argument("--title-file", required=True)
            s.add_argument("--body-file", required=True)
        if name == "post":
            s.add_argument("--kind", required=True, choices=KINDS)
            s.add_argument("--id", required=True)
            s.add_argument("--body-file", required=True)
            s.add_argument("--update", action="store_true")
        if name == "intake":
            s.add_argument("--comments", action="store_true")
        if name == "attachments":
            s.add_argument("--out", required=True)
        if name == "label":
            s.add_argument("--stage", required=True, choices=("none",) + STAGES)
    a = ap.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") != "true" and a.cmd != "intake":  # intake only reads
        print("gh_ops: writes to GitHub only in Actions mode (GITHUB_ACTIONS=true); locally, print instead",
              file=sys.stderr)
        return 2
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", a.repo):
        print("gh_ops: bad --repo", file=sys.stderr)
        return 2
    gh = run_gh or _real_gh
    try:
        _pin(gh, a)
        if a.cmd == "post":
            with open(a.body_file, encoding="utf-8") as f:
                res = post(gh, a.repo, a.issue, a.kind, a.id, f.read(), update=a.update)
            print(res.get("html_url", ""), res.get("updated_at", ""))
        elif a.cmd == "label":
            label(gh, a.repo, a.issue, a.stage)
        elif a.cmd == "pr-open":
            if not re.fullmatch(r"[A-Za-z0-9._/-]+", a.base) or ".." in a.base:
                raise ValueError(f"bad --base {a.base!r}")
            with open(a.title_file, encoding="utf-8") as f:
                lines = f.read().strip().splitlines()
            if not lines:
                raise ValueError("empty --title-file")
            title = lines[0].strip()
            with open(a.body_file, encoding="utf-8") as f:
                res = pr_open(gh, a.repo, a.issue, a.base, title, f.read())
            print(res["number"], res["html_url"], "created" if res["created"] else "updated")
        elif a.cmd == "pr-ready":
            pr_ready(gh, a.repo, a.pr)
        elif a.cmd == "review-post":
            if not re.fullmatch(r"[0-9a-f]{40}", a.head):
                raise ValueError("--head must be a full commit SHA")
            comments = _comments_file(a.comments_file) if a.comments_file else []
            with open(a.body_file, encoding="utf-8") as f:
                res = review_post(gh, a.repo, a.pr, a.issue, a.head, f.read(), comments)
            print(res["id"], "posted" if res["posted"] else "exists", res["inline"])
        elif a.cmd == "reply":
            with open(a.body_file, encoding="utf-8") as f:
                res = reply(gh, a.repo, a.pr, a.issue, a.event_id, a.comment_id, f.read())
            print(res["html_url"], "posted" if res["posted"] else "exists")
        elif a.cmd == "resolve-threads":
            if a.keep_head and not re.fullmatch(r"[0-9a-f]{40}", a.keep_head):
                raise ValueError("--keep-head must be a full commit SHA")
            print(resolve_threads(gh, a.repo, a.pr, a.issue, keep_head=a.keep_head))
        elif a.cmd == "push":
            push(run_git or _real_git, a.issue)
        elif a.cmd == "automerge-state":
            print(automerge_state(gh, a.repo, a.issue))
        elif a.cmd == "pr-state":
            state, number = pr_state(gh, a.repo, a.issue)
            print(state, number if number is not None else "-")
        elif a.cmd == "merged":
            note = ""
            if a.note_file:
                with open(a.note_file, encoding="utf-8") as f:
                    note = f.read()
            print("posted" if merged(gh, a.repo, a.issue, a.pr, note)["posted"] else "exists")
        elif a.cmd == "close":
            print(close(gh, a.repo, a.issue))
        elif a.cmd == "split":
            if ".." in a.status_path.split("/") or not a.status_path.endswith(f"/{int(a.issue)}/status.md"):
                raise ValueError(f"--status-path must be <root>/{int(a.issue)}/status.md")
            status = (run_git or _real_git)(["show", f"origin/dante/{int(a.issue)}:{a.status_path}"])
            with open(a.slices_file, encoding="utf-8") as f:
                print(json.dumps(split(gh, a.repo, a.issue, json.load(f), status)))
        elif a.cmd == "attachments":
            if ".." in a.out.split(os.sep):
                raise ValueError("bad --out")
            print(json.dumps(attachments(gh, a.repo, a.issue, a.out)))
        elif a.cmd == "intake":
            print(json.dumps(intake(gh, a.repo, a.issue, a.comments), ensure_ascii=False, indent=1))
        elif a.cmd == "links":
            print(json.dumps(links(gh, a.repo, a.issue)))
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
