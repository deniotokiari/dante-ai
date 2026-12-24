#!/usr/bin/env python3
"""Release facts for dante's `release` pipeline (design 5.2 DEVOPS, Releases). Read-only git, no model.

  python3 -I release_facts.py [--root DIR] [--version X.Y.Z]

Prints JSON: last_tag (greatest `v<x.y.z>` without a pre-release part reachable from HEAD, or null), first,
commits since it (sha, subject, body; merges and dante's own `Dante-Run:` commits excluded), level from Conventional Commits (major|minor|patch|
unknown; null with no commits), proposed next version, the named version (or named_error), tag_exists for the
named or proposed version, nothing_to_release. Exit 0; 2 when --root is not a git repository.
"""
import argparse
import json
import re
import subprocess
import sys

SEMVER = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)(?:\.(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*))*))?"
    r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$")
CC = re.compile(r"^[a-z]+(\([^)]*\))?(!)?: \S")
FEAT = re.compile(r"^feat(\([^)]*\))?!?: ")
BREAKING = re.compile(r"^BREAKING[ -]CHANGE: ", re.M)
SEP = "\x1e"
DANTE_RUN = re.compile(r"^Dante-Run: \S+$", re.M)  # dante's own run commits (design 5.13): not release content


def parse(version):
    """(major, minor, patch, prerelease or None) for SemVer 2.0.0 text without `v`; None if invalid."""
    m = SEMVER.match(version or "")
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)


def semver_tags(tags):
    """Release tags `v<x.y.z>` (no pre-release, no build part), sorted ascending."""
    out = []
    for t in tags:
        if t.startswith("v") and "+" not in t:
            p = parse(t[1:])
            if p and p[3] is None:
                out.append((p[:3], t))
    return [t for _, t in sorted(out)]


def cc_level(commits, last_version):
    if not commits:
        return None
    subjects = [c["subject"] for c in commits]
    if not any(CC.match(s) for s in subjects):
        return "unknown"
    breaking = any((CC.match(c["subject"]) or [None, None, None])[2] for c in commits) or \
        any(BREAKING.search(c["body"]) for c in commits)
    if breaking:
        return "minor" if last_version and parse(last_version)[0] == 0 else "major"
    if any(FEAT.match(s) for s in subjects):
        return "minor"
    return "patch"


def bump(version, level):
    major, minor, patch, _ = parse(version)
    if level == "major":
        return f"{major + 1}.0.0"
    if level == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def _git(root, *args):
    p = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip() or "git failed")
    return p.stdout


def facts(root, named=None):
    _git(root, "rev-parse", "--git-dir")
    has_head = subprocess.run(["git", "rev-parse", "--verify", "-q", "HEAD"], cwd=root,
                              capture_output=True).returncode == 0
    reachable = _git(root, "tag", "--merged", "HEAD").split() if has_head else []
    tags = semver_tags(reachable)
    last_tag = tags[-1] if tags else None
    last = last_tag[1:] if last_tag else None
    commits = []
    if has_head:
        rng = [f"{last_tag}..HEAD"] if last_tag else ["HEAD"]
        out = _git(root, "log", "--no-merges", f"--format=%H%n%s%n%b{SEP}", *rng)
        for chunk in out.split(SEP):
            chunk = chunk.strip("\n")
            if not chunk:
                continue
            lines = chunk.split("\n")
            if DANTE_RUN.search("\n".join(lines[1:])):
                continue
            commits.append({"sha": lines[0], "subject": lines[1] if len(lines) > 1 else "",
                            "body": "\n".join(lines[2:]).strip()})
        commits.reverse()
    level = cc_level(commits, last)
    proposed = bump(last, level) if last and level in ("major", "minor", "patch") else None
    named_ok, named_error = None, None
    if named is not None:
        v = named[1:] if named.startswith("v") else named
        p = parse(v)
        if not p:
            named_error = "not SemVer"
        elif last and _key(v) <= _key(last):
            named_error = f"not greater than {last_tag}"
        else:
            named_ok = v
    target = named_ok or proposed
    all_tags = set(_git(root, "tag", "--list").split())
    return {
        "last_tag": last_tag, "first": last_tag is None, "commits": commits, "level": level,
        "proposed": proposed, "named": named_ok, "named_error": named_error,
        "tag_exists": bool(target) and f"v{target}" in all_tags,
        "nothing_to_release": last_tag is not None and not commits,
    }


def _key(version):
    """SemVer precedence key: a pre-release sorts before its release (identifiers compared as text: enough here)."""
    major, minor, patch, pre = parse(version)
    return (major, minor, patch, 0 if pre else 1, pre or "")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=".")
    ap.add_argument("--version")
    a = ap.parse_args(argv)
    try:
        out = facts(a.root, a.version)
    except (RuntimeError, OSError) as e:
        print(f"release_facts: {e}", file=sys.stderr)
        return 2
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
