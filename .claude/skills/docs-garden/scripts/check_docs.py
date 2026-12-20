#!/usr/bin/env python3
"""Mechanical doc-hygiene checks for this repo. Stdlib only; needs git.

Usage: python3 check_docs.py [--root DIR] [--informational KIND ...]
Prints one finding per line: KIND  path  detail. Exit 1 if any finding, 0 if clean.
NOTE_* lines are informational (e.g. owner_area paths not built yet) and do not affect the exit code.

Scope: every *.md that git tracks or would track (gitignored files are skipped) under docs/,
except docs/dante/** (dante run artifacts). Markdown outside docs/ is reported as STRAY unless it
lives in a known source location (plugin skills, agents, commands, templates, evals, .claude/).
"""
import argparse
import datetime as dt
import re
import subprocess
import sys
from pathlib import Path

STATUSES = {"active", "frozen", "superseded", "archived"}
SOURCE_DIRS = ("skills/", "agents/", "commands/", "templates/", "evals/", ".claude/",
               ".claude-plugin/", ".github/")
ROOT_FILES = {"CLAUDE.md", "README.md", "CHANGELOG.md", "CONTRIBUTING.md", "LICENSE.md"}


def git(root, *args):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def parse_header(text):
    """Return dict for a leading '---' YAML block (flat keys, inline or dash lists), or None."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    header, key = {}, None
    for line in lines[1:]:
        if line.strip() == "---":
            return header
        m = re.match(r"^([A-Za-z_]+):\s*(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            if val.startswith("[") and val.endswith("]"):
                header[key] = [v.strip() for v in val[1:-1].split(",") if v.strip()]
            else:
                header[key] = val
        elif key and re.match(r"^\s+-\s+", line):
            if not isinstance(header.get(key), list):
                header[key] = []
            header[key].append(re.sub(r"^\s+-\s+", "", line).strip())
    return None  # unterminated block


def last_change(root, paths):
    """Latest date any of paths changed: today if uncommitted changes exist, else last commit date."""
    if git(root, "status", "--porcelain", "--", *paths):
        return dt.date.today(), "uncommitted changes"
    d = git(root, "log", "-1", "--format=%cs", "--", *paths)
    return (dt.date.fromisoformat(d), "commit " + git(root, "log", "-1", "--format=%h", "--", *paths)) if d else (None, "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--informational", action="append", default=[], metavar="KIND",
                    help="report KIND as NOTE_KIND, not counted for the exit code (repeatable)")
    args = ap.parse_args()
    root = Path(args.root).resolve()

    files = git(root, "ls-files", "-co", "--exclude-standard")
    if not files and not (root / ".git").exists():
        print("ERROR  .  not a git repository", file=sys.stderr)
        return 2
    md = sorted(f for f in files.splitlines() if f.endswith(".md") and (root / f).exists())

    docs = [f for f in md if f.startswith("docs/") and not f.startswith("docs/dante/")]
    strays = [f for f in md if not f.startswith("docs/") and f not in ROOT_FILES
              and not f.startswith(SOURCE_DIRS)]

    # Text that can link to a doc: CLAUDE.md files, README, and all docs.
    corpus = {f: (root / f).read_text(errors="replace") for f in md
              if f.startswith("docs/") or f.endswith(("CLAUDE.md", "README.md"))}
    tracked = set(git(root, "ls-files").splitlines())

    out = []
    for f in docs:
        text = corpus[f]
        h = parse_header(text)
        if h is None:
            out.append(("NO_HEADER", f, "missing or unterminated --- header"))
            continue
        status = h.get("status", "")
        if status not in STATUSES:
            out.append(("BAD_STATUS", f, f"status '{status}' not in {sorted(STATUSES)}"))
            continue
        try:
            updated = dt.date.fromisoformat(h.get("updated", ""))
        except ValueError:
            out.append(("BAD_DATE", f, f"updated '{h.get('updated', '')}' is not YYYY-MM-DD"))
            updated = None

        if status == "superseded":
            target = h.get("superseded_by", "")
            if not target:
                out.append(("BROKEN_SUPERSEDED", f, "superseded_by missing"))
            elif not (root / target).exists():
                out.append(("BROKEN_SUPERSEDED", f, f"superseded_by '{target}' does not exist"))

        if status == "frozen" and updated and f in tracked:
            when, why = last_change(root, [f])
            if when and when > updated:
                out.append(("FROZEN_EDITED", f, f"changed {when} ({why}) after updated {updated}"))

        if status == "active":
            area = h.get("owner_area") or []
            if isinstance(area, str):
                area = [area]
            if not area:
                out.append(("NO_OWNER_AREA", f, "active doc has no owner_area"))
            else:
                missing = [p for p in area if not (root / p).exists()]
                present = [p for p in area if (root / p).exists()]
                if missing:
                    out.append(("NOTE_MISSING_OWNER_PATH", f, "not in repo yet: " + ", ".join(missing)))
                if present and updated:
                    when, why = last_change(root, present)
                    if when and when > updated:
                        out.append(("STALE", f, f"owner_area changed {when} ({why}), doc updated {updated}"))
            name = Path(f).name
            if not any(name in t for g, t in corpus.items() if g != f):
                out.append(("UNLINKED", f, "no CLAUDE.md, README or other doc mentions it"))

    for f in strays:
        out.append(("STRAY", f, "markdown outside docs/ and known source dirs"))

    out = [("NOTE_" + k if k in args.informational else k, p, d) for k, p, d in out]
    for kind, path, detail in out:
        print(f"{kind:<23} {path}  {detail}")
    return 1 if any(not k.startswith("NOTE_") for k, _, _ in out) else 0


if __name__ == "__main__":
    sys.exit(main())
