#!/usr/bin/env python3
"""dante `resolve` job (design 5.6): decide whether a GitHub event starts a dante run.

Deterministic, no Claude. Checks the sender (bots and non-writers never run; fail closed), filters events,
and works out the run id (the issue number). Writes `run=`, `id=`, `cleanup=`, `merged=`, `pr=` and `merge_sha=`
to $GITHUB_OUTPUT.

Usage (in Actions): python3 -I dante_resolve.py
Reads GITHUB_EVENT_NAME, GITHUB_EVENT_PATH, GITHUB_REPOSITORY. Exit 0, or 2 on an unreadable event file.
"""
import json
import os
import re
import subprocess
import sys

WRITER_ROLES = {"admin", "maintain", "write"}
LOGIN_RE = re.compile(r"^[A-Za-z0-9_-]+(\[bot\])?$")  # `_`: Enterprise Managed User logins
HEAD_RE = re.compile(r"^dante/([0-9]+)(-r[0-9]+)?$")
DANTE_LOGIN = "claude[bot]"  # who dante pushes as (the Claude GitHub App)
SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def is_command(body):
    """Line 1 starts at column 0 with `/dante`, then end or whitespace. Indented (code), quoted and later
    lines never count."""
    lines = (body or "").splitlines()
    first = lines[0] if lines else ""
    return first == "/dante" or (first.startswith("/dante") and first[6:7].isspace())


def _result(run, id="", cleanup=False, reason="", merged=False, pr="", merge_sha="", disarm=False):
    return {"run": run, "id": id, "cleanup": cleanup, "merged": merged, "pr": pr, "merge_sha": merge_sha,
            "disarm": disarm, "reason": reason}


def _writer(is_writer, login):
    try:
        return bool(is_writer(login))
    except Exception:
        return False


def _from_head(ref, head_repo, state, merged, repo):
    m = HEAD_RE.match(ref or "")
    if not m:
        return None, "head is not dante/<n>"
    if m.group(2):  # the events step and gh_ops work on dante/<n> only: a run would act on another branch
        return None, "re-run branches (dante/<n>-r<k>) start no run"
    if head_repo != repo:
        return None, "head is not in this repo"
    if state != "open" or merged:
        return None, "PR is not open"
    return m.group(1), ""


def decide(event_name, event, repo, is_writer, pr_head):
    snd = event.get("sender") or {}
    # Any push but dante's own can change what an armed auto-merge would merge, a bot's too (design 5.6, SP-26).
    push = event_name == "pull_request" and event.get("action") == "synchronize"
    if push and snd.get("login") == DANTE_LOGIN:
        return _result(False, reason="dante's own push")
    if not push and (snd.get("type") == "Bot" or str(snd.get("login", "")).endswith("[bot]")):
        return _result(False, reason="bot sender")

    def needs_writer(res):
        if (res["run"] or res["cleanup"] or res["merged"]) and not _writer(is_writer, snd.get("login", "")):
            return _result(False, reason="not a writer")
        return res

    if event_name == "issues":
        iss = event.get("issue") or {}
        label = (event.get("label") or {}).get("name")
        if label != "dante":
            return _result(False, reason="not the dante label")
        if iss.get("pull_request"):
            return _result(False, reason="label on a PR")
        num = str(iss.get("number", ""))
        if event.get("action") == "unlabeled":
            return needs_writer(_result(False, num, cleanup=True, reason="dante label removed"))
        if event.get("action") != "labeled":
            return _result(False, reason="not a label change")
        if iss.get("state") != "open":
            return _result(False, reason="issue is closed")
        return needs_writer(_result(True, num, reason="labeled dante"))

    if event_name == "issue_comment":
        iss = event.get("issue") or {}
        body = (event.get("comment") or {}).get("body", "")
        if event.get("action") != "created":
            return _result(False, reason="not a new comment")
        if iss.get("pull_request"):
            try:
                h = pr_head(int(iss["number"]))
            except Exception:
                return _result(False, reason="PR lookup failed")
            id_, why = _from_head(h.get("ref"), h.get("repo"), h.get("state"), h.get("merged"), repo)
            if not id_:
                return _result(False, reason=why)
            return needs_writer(_result(True, id_, reason="comment on a dante PR"))
        if iss.get("state") != "open":
            return _result(False, reason="issue is closed")
        labels = {lb.get("name") for lb in iss.get("labels") or []}
        if "dante" not in labels and not is_command(body):
            return _result(False, reason="no dante label and no /dante command")
        return needs_writer(_result(True, str(iss.get("number", "")), reason="comment"))

    if event_name == "pull_request_review":
        review = event.get("review") or {}
        if str(review.get("state", "")).lower() == "approved" and not (review.get("body") or "").strip():
            return _result(False, reason="approve-only review")
        pr = event.get("pull_request") or {}
        head = pr.get("head") or {}
        id_, why = _from_head(head.get("ref"), (head.get("repo") or {}).get("full_name"),
                              pr.get("state"), pr.get("merged"), repo)
        if not id_:
            return _result(False, reason=why)
        return needs_writer(_result(True, id_, reason="review on a dante PR"))

    if event_name == "pull_request":
        # Only a merged dante PR: the release-tag and merged jobs (design 5.6). A closed unmerged PR does nothing (A8).
        pr = event.get("pull_request") or {}
        if push:
            # A push after auto-merge was armed would merge unreviewed (SP-26): disarm, no run. dante's own pushes
            # were left out above: they come before its gate job arms, and a late disarm would race it.
            head = pr.get("head") or {}
            id_, why = _from_head(head.get("ref"), (head.get("repo") or {}).get("full_name"),
                                  pr.get("state"), pr.get("merged"), repo)
            if not id_:
                return _result(False, reason=why)
            return _result(False, id_, reason="push to a dante PR", pr=str(int(pr.get("number"))), disarm=True)
        if event.get("action") != "closed" or not pr.get("merged"):
            return _result(False, reason="not a merged PR")
        head = pr.get("head") or {}
        m = HEAD_RE.match(head.get("ref") or "")
        if not m:
            return _result(False, reason="head is not dante/<n>")
        if (head.get("repo") or {}).get("full_name") != repo:
            return _result(False, reason="head is not in this repo")
        sha = str(pr.get("merge_commit_sha") or "")
        if not SHA_RE.match(sha):
            return _result(False, reason="no merge commit")
        return needs_writer(_result(False, m.group(1), reason="merged dante PR", merged=True,
                                    pr=str(int(pr.get("number"))), merge_sha=sha))

    return _result(False, reason=f"event {event_name} is not handled")


def _gh(args):
    p = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip() or "gh failed")
    return p.stdout.strip()


def gh_is_writer(repo, login):
    """Collaborator permission `role_name` in admin|maintain|write. Anything else, or any error: False."""
    if not LOGIN_RE.match(login or "") or login.endswith("[bot]"):
        return False
    try:
        return _gh(["api", f"repos/{repo}/collaborators/{login}/permission", "--jq", ".role_name"]) in WRITER_ROLES
    except Exception:
        return False


def gh_pr_head(repo, number):
    out = _gh(["api", f"repos/{repo}/pulls/{int(number)}",
               "--jq", "{ref: .head.ref, repo: .head.repo.full_name, state: .state, merged: .merged}"])
    return json.loads(out)


def main():
    name = os.environ.get("GITHUB_EVENT_NAME", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    try:
        with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
            event = json.load(f)
        if not isinstance(event, dict):
            raise ValueError("event is not an object")
    except (KeyError, OSError, ValueError) as e:
        print(f"resolve: cannot read the event: {e}", file=sys.stderr)
        return 2
    res = decide(name, event, repo, lambda login: gh_is_writer(repo, login), lambda n: gh_pr_head(repo, n))
    lines = [f"run={'true' if res['run'] else 'false'}", f"id={res['id']}",
             f"cleanup={'true' if res['cleanup'] else 'false'}",
             f"merged={'true' if res['merged'] else 'false'}", f"pr={res['pr']}", f"merge_sha={res['merge_sha']}",
             f"disarm={'true' if res['disarm'] else 'false'}"]
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    print(f"resolve: {' '.join(lines)} ({res['reason']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
