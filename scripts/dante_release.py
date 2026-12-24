#!/usr/bin/env python3
"""dante `release-tag` job (design 5.6): after a merged dante PR, tag and release `v<version>` at the merge
commit when the merged PR added or changed the run folder's `release-notes.md`. Deterministic, no Claude, no checkout of target code: every
file is read through `gh api` at the merge commit. A release is never re-tagged (5.11).

  python3 -I dante_release.py --repo R --issue N --pr P --sha MERGE_SHA --note-out FILE

Writes `released=<url|none>`, `error=<one line>` and a multi-line `note` to $GITHUB_OUTPUT (when set), and the
note (lines for the `merged` comment) to FILE. Exit 0 (released, already released, or no notes), 1 on an error,
2 on bad arguments.
"""
import argparse
import base64
import json
import os
import re
import secrets
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dante_events import artifacts_dir  # noqa: E402

SEMVER = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)(?:\.(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*))*))?"
    r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$")
WORKFLOW_RE = re.compile(r"^[A-Za-z0-9_.-]+\.ya?ml$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def _missing(e):
    s = str(e)
    return "HTTP 404" in s or "HTTP 422" in s


def _get(gh, path):
    """Parsed JSON, or None when GitHub says it isn't there (404, or 422 for an unknown commit-ish)."""
    try:
        return json.loads(gh(["api", path]))
    except RuntimeError as e:
        if _missing(e):
            return None
        raise


def _file(gh, repo, path, sha):
    d = _get(gh, f"repos/{repo}/contents/{path}?ref={sha}")
    if not isinstance(d, dict) or "content" not in d:
        return None
    return base64.b64decode(d["content"]).decode("utf-8", errors="replace")


def split_notes(text):
    """(front-matter dict, body) of release-notes.md; ValueError when the --- block is missing."""
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("no front-matter")
    for i, line in enumerate(lines[1:], 1):
        if line.strip() == "---":
            fm = {}
            for raw in lines[1:i]:
                m = re.match(r"^([A-Za-z_][\w-]*):[ \t]*(.*?)[ \t]*$", raw)
                if m:
                    fm[m.group(1)] = m.group(2)
            return fm, "\n".join(lines[i + 1:]).strip() + "\n"
    raise ValueError("unterminated front-matter")


def _pr_changed(gh, repo, pr, path):
    """True when PR <pr> adds or modifies <path>. The notes stay on the default branch after a release, so a later
    merge for the same issue (a `-r<n>` re-run, a fix) must not release again."""
    for page in range(1, 31):  # GitHub lists at most 3000 files
        files = _get(gh, f"repos/{repo}/pulls/{int(pr)}/files?per_page=100&page={page}") or []
        for f in files:
            if f.get("filename") == path and f.get("status") != "removed":
                return True
        if len(files) < 100:
            return False
    return False


def run(gh, repo, issue, sha, pr):
    """Returns {released, error, note}."""
    adir = artifacts_dir(_file(gh, repo, "CLAUDE.md", sha))
    rel = f"{adir}/{int(issue)}/release-notes.md"
    text = _file(gh, repo, rel, sha)
    if text is None or not _pr_changed(gh, repo, pr, rel):
        return {"released": "none", "error": "", "note": ""}
    try:
        fm, body = split_notes(text)
        ver = fm.get("version", "")
        if not SEMVER.match(ver):
            raise ValueError(f"version {ver!r} is not SemVer (no 'v')")
        wf = fm.get("publish_workflow", "")
        if wf and not WORKFLOW_RE.match(wf):
            raise ValueError(f"publish_workflow {wf!r} is not a workflow file name")
    except ValueError as e:
        err = f"bad release-notes.md: {e}"
        return {"released": "none", "error": err, "note": f"release not created: {err}"}
    tag = f"v{ver}"
    manual = f"tag by hand: `gh release create {tag} --target {sha} --notes-file {rel}` (without its front-matter)"
    publish = f"publish: `gh workflow run {wf} --ref {tag}`" if wf else ""
    try:
        commit = _get(gh, f"repos/{repo}/commits/{tag}")
        at = (commit or {}).get("sha")
        if at and at != sha:
            raise RuntimeError(f"{tag} already exists at {at[:7]}; a release is never re-tagged (design 5.11)")
        existing = _get(gh, f"repos/{repo}/releases/tags/{tag}")
        if existing:
            url = existing.get("html_url", "")
        else:
            payload = {"tag_name": tag, "target_commitish": sha, "name": tag, "body": body,
                       "prerelease": "-" in ver.split("+")[0]}
            res = json.loads(gh(["api", "-X", "POST", f"repos/{repo}/releases", "--input", "-"], json.dumps(payload)))
            url = res.get("html_url", "")
    except (RuntimeError, ValueError) as e:
        err = " ".join(str(e).split())
        return {"released": "none", "error": err, "note": "\n".join(x for x in (f"release failed: {err}", manual) if x)}
    note = "\n".join(x for x in (f"released {tag}: {url}", publish) if x)
    return {"released": url or tag, "error": "", "note": note}


def _real_gh(args, stdin=None):
    p = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:4])}: {p.stderr.strip()}")
    return p.stdout


def main(argv=None, run_gh=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--issue", required=True, type=int)
    ap.add_argument("--pr", required=True, type=int)
    ap.add_argument("--sha", required=True)
    ap.add_argument("--note-out", required=True)
    a = ap.parse_args(argv)
    if not REPO_RE.match(a.repo) or not SHA_RE.match(a.sha):
        print("dante_release: bad --repo or --sha", file=sys.stderr)
        return 2
    try:
        res = run(run_gh or _real_gh, a.repo, a.issue, a.sha, a.pr)
    except (RuntimeError, ValueError, OSError) as e:
        err = " ".join(str(e).split())
        res = {"released": "none", "error": err, "note": f"release step failed: {err}"}
    with open(a.note_out, "w", encoding="utf-8") as f:
        f.write(res["note"] + ("\n" if res["note"] else ""))
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        delim = f"EOF_{secrets.token_hex(8)}"
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"released={res['released']}\nerror={res['error']}\nnote<<{delim}\n{res['note']}\n{delim}\n")
    print(f"dante_release: released={res['released']} error={res['error'] or '-'}")
    return 1 if res["error"] else 0


if __name__ == "__main__":
    sys.exit(main())
