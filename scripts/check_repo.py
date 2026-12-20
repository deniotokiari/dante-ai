#!/usr/bin/env python3
"""Deterministic checks for the dante-ai repo (design 5.9). Stdlib only.

Usage: python3 -I scripts/check_repo.py [--root DIR] [--tag TAG]
Prints one finding per line: KIND  path  detail. Exit 1 if any finding, 0 if clean.
--tag defaults to the tag in GITHUB_REF when it starts with refs/tags/.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

PLUGIN = ".claude-plugin/plugin.json"
MARKET = ".claude-plugin/marketplace.json"
MCP_ALLOWED = {"uiux"}


def parse_frontmatter(text):
    """Flat `key: value` and inline `[a, b]` lists in a leading --- block; None if absent or unterminated."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    out = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return out
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if m:
            val = m.group(2).strip()
            if val.startswith("[") and val.endswith("]"):
                out[m.group(1)] = [v.strip() for v in val[1:-1].split(",") if v.strip()]
            else:
                out[m.group(1)] = val
    return None


def as_list(val):
    if isinstance(val, list):
        return val
    return [v.strip() for v in (val or "").split(",") if v.strip()]


def load_json(root, rel, out):
    try:
        return json.loads((root / rel).read_text())
    except FileNotFoundError:
        out.append(("BAD_JSON", rel, "missing"))
    except ValueError as e:
        out.append(("BAD_JSON", rel, f"does not parse: {e}"))
    return None


def check(root, tag):
    root = Path(root)
    out = []
    plugin = load_json(root, PLUGIN, out)
    market = load_json(root, MARKET, out)
    name = plugin.get("name") if isinstance(plugin, dict) else None
    entry = None
    if isinstance(market, dict) and name:
        entry = next((p for p in market.get("plugins", []) if p.get("name") == name), None)
        if entry is None:
            out.append(("NAME_MISMATCH", MARKET, f"no plugins[] entry named '{name}' (plugin.json name)"))

    def front(rel):
        fm = parse_frontmatter((root / rel).read_text(errors="replace"))
        if fm is None:
            out.append(("NO_FRONTMATTER", rel, "missing or unterminated --- block"))
        return fm

    def need(rel, fm, fields):
        for f in fields:
            if not fm.get(f):
                out.append(("MISSING_FIELD", rel, f"'{f}' missing or empty"))

    skills = set()
    for p in sorted(root.glob("skills/*/SKILL.md")):
        rel = p.relative_to(root).as_posix()
        skills.add(p.parent.name)
        fm = front(rel)
        if fm is None:
            continue
        need(rel, fm, ["name", "description"])
        if fm.get("name") and fm["name"] != p.parent.name:
            out.append(("NAME_NOT_DIR", rel, f"name '{fm['name']}' != dir '{p.parent.name}'"))

    for p in sorted(root.glob("agents/*.md")):
        rel = p.relative_to(root).as_posix()
        fm = front(rel)
        if fm is None:
            continue
        need(rel, fm, ["name", "description", "tools", "model"])
        if fm.get("name") and fm["name"] != p.stem:
            out.append(("NAME_NOT_DIR", rel, f"name '{fm['name']}' != file '{p.stem}'"))
        for s in as_list(fm.get("skills")):
            prefix, _, bare = s.rpartition(":")
            if (prefix and prefix != name) or bare not in skills:
                out.append(("UNKNOWN_SKILL", rel, f"skill '{s}' not found under skills/"))
        if p.stem not in MCP_ALLOWED and any(t.startswith("mcp__") for t in as_list(fm.get("tools"))):
            out.append(("MCP_TOOL", rel, "only agents/uiux.md may list mcp__* tools"))

    for p in sorted(root.glob("commands/*.md")):
        rel = p.relative_to(root).as_posix()
        fm = front(rel)
        if fm is not None:
            need(rel, fm, ["description"])

    if tag and isinstance(plugin, dict):
        if "v" + str(plugin.get("version", "")) != tag:
            out.append(("VERSION_TAG", PLUGIN, f"version '{plugin.get('version')}' does not match tag '{tag}'"))
        src = entry.get("source") if entry else None
        if not (isinstance(src, dict) and src.get("ref") == tag):
            out.append(("PIN_TAG", MARKET, f"plugin source must be pinned to ref '{tag}'"))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--tag")
    a = ap.parse_args(argv)
    tag = a.tag
    ref = os.environ.get("GITHUB_REF", "")
    if tag is None and ref.startswith("refs/tags/"):
        tag = ref[len("refs/tags/"):]
    findings = check(Path(a.root).resolve(), tag)
    for kind, path, detail in findings:
        print(f"{kind:<15} {path}  {detail}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
