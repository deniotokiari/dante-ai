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
CHANGELOG = "CHANGELOG.md"
MCP_ALLOWED = {"uiux"}
TEMPLATE = "templates/workflows/dante.yml"
RUN_WORKFLOW = ".github/workflows/dante-run.yml"
SETUP_TEMPLATE = "templates/actions/dante-setup/action.yml"
DEPENDABOT_TEMPLATE = "templates/dependabot.yml"
BLOCK_TEMPLATE = "templates/claude-md-block.md"
CONTRACT = "scripts/caller_contract.json"
LEVELS = {"none": 0, "read": 1, "write": 2}
KEY_RE = re.compile(r"^( *)([A-Za-z0-9_.-]+):[ \t]*(.*?)[ \t]*$")
USES_RE = re.compile(r"^\s*uses:\s*\S+/\.github/workflows/dante-run\.yml@__DANTE_SHA__\s+#\s*__DANTE_VERSION__\s*$", re.M)


def parse_frontmatter(text):
    """Flat `key: value` and inline `[a, b]` lists in a leading --- block; None if absent or unterminated."""
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    out, key = {}, None
    for line in lines[1:]:
        if line.strip() == "---":
            return out
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            if val.startswith("[") and val.endswith("]"):
                out[key] = [v.strip() for v in val[1:-1].split(",") if v.strip()]
            else:
                out[key] = val
        elif key and re.match(r"^\s+-\s+\S", line):
            if not isinstance(out.get(key), list):
                out[key] = []
            out[key].append(re.sub(r"^\s+-\s+", "", line).strip())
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
    plugins = market.get("plugins") if isinstance(market, dict) else None
    if isinstance(market, dict) and not (isinstance(plugins, list) and all(isinstance(p, dict) for p in plugins)):
        out.append(("BAD_JSON", MARKET, "plugins must be a list of objects"))
        market = None
    if isinstance(market, dict) and name:
        entry = next((p for p in plugins if p.get("name") == name), None)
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

    # A skill split into references/*.md: every file is named in SKILL.md, every named file exists, and none uses
    # ${CLAUDE_PLUGIN_ROOT}, which Claude Code expands only in SKILL.md itself.
    for p in sorted(root.glob("skills/*/SKILL.md")):
        folder = p.parent / "references"
        have = {f.name for f in folder.glob("*.md")} if folder.is_dir() else set()
        if not have:
            continue
        rel = p.relative_to(root).as_posix()
        named = set(re.findall(r"(?m)^\| `([a-z-]+\.md)` \|", p.read_text(errors="replace")))
        for f in sorted(have ^ named):
            out.append(("SKILL_REFERENCE", rel, f"'{f}' " + ("is not in the files table" if f in have
                                                            else "is in the files table but not in references/")))
        for f in sorted(have):
            if "${CLAUDE_PLUGIN_ROOT}/" in (folder / f).read_text(errors="replace"):
                out.append(("SKILL_REFERENCE", f"{folder.relative_to(root).as_posix()}/{f}",
                            "uses ${CLAUDE_PLUGIN_ROOT}/, which is expanded only in SKILL.md: write <plugin>/"))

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
        text = p.read_text(errors="replace")
        if "```dante-result" not in text or "never a placeholder" not in text:
            out.append(("AGENT_RESULT", rel, "needs the ```dante-result return block and the hand-back rule "
                                             "('… its message is that block, never a placeholder')"))

    for p in sorted(root.glob("commands/*.md")):
        rel = p.relative_to(root).as_posix()
        fm = front(rel)
        if fm is not None:
            need(rel, fm, ["description"])

    check_cases(root, out)
    check_template(root, out)
    check_contract(root, out)
    check_install_templates(root, out)
    check_version_pair(root, plugin, entry, out)

    if tag and isinstance(plugin, dict):
        if "v" + str(plugin.get("version", "")) != tag:
            out.append(("VERSION_TAG", PLUGIN, f"version '{plugin.get('version')}' does not match tag '{tag}'"))
        src = entry.get("source") if entry else None
        if not (isinstance(src, dict) and src.get("ref") == tag):
            out.append(("PIN_TAG", MARKET, f"plugin source must be pinned to ref '{tag}'"))
    return out


def check_version_pair(root, plugin, entry, out):
    """On every run, not only on tags (design 5.11, gap C3): a tag made by GITHUB_TOKEN starts no ci.yml run, so
    the release PR itself must prove that the marketplace pin and the CHANGELOG match plugin.json's version."""
    ver = plugin.get("version") if isinstance(plugin, dict) else None
    if not ver:
        return
    src = entry.get("source") if entry else None
    ref = src.get("ref") if isinstance(src, dict) else None
    if entry is not None and ref != f"v{ver}":
        out.append(("PIN_VERSION", MARKET, f"plugin source ref '{ref}' must be 'v{ver}'"))
    cl = root / CHANGELOG
    text = cl.read_text(errors="replace") if cl.is_file() else ""
    if not re.search(r"^## \[" + re.escape(str(ver)) + r"\]", text, re.M):
        out.append(("CHANGELOG_VERSION", CHANGELOG, f"no '## [{ver}]' section"))


def check_template(root, out):
    """The caller template (design 5.6): one pinned `uses:` with both placeholders; caller_version in step."""
    t = root / TEMPLATE
    if not t.is_file():
        return
    text = t.read_text(errors="replace")
    n = len(USES_RE.findall(text))
    if n != 1:
        out.append(("BAD_TEMPLATE", TEMPLATE,
                    f"needs exactly one 'uses: …/dante-run.yml@__DANTE_SHA__ # __DANTE_VERSION__' line (found {n})"))
    m = re.search(r"^\s*caller_version:\s*([0-9]+)\s*(#.*)?$", text, re.M)
    rw = root / RUN_WORKFLOW
    r = re.search(r"^\s*CALLER_VERSION:\s*['\"]?([0-9]+)['\"]?\s*(#.*)?$", rw.read_text(errors="replace"), re.M) \
        if rw.is_file() else None
    if not m or not r or m.group(1) != r.group(1):
        out.append(("BAD_TEMPLATE", TEMPLATE, f"caller_version {m.group(1) if m else '?'} != CALLER_VERSION "
                                              f"{r.group(1) if r else '?'} in {RUN_WORKFLOW}"))


def _value(text):
    """A scalar's text without a trailing comment or quotes."""
    v = re.sub(r"\s+#.*$", "", text or "").strip()
    return v.strip("'\"")


def _children(lines, i, indent):
    """[(key, value, line index)] of the mapping under lines[i] (a key at `indent`); deeper lines are skipped."""
    out, child = [], None
    for j in range(i + 1, len(lines)):
        line = lines[j]
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        ind = len(line) - len(line.lstrip(" "))
        if ind <= indent:
            break
        if child is None:
            child = ind
        if ind == child:
            m = KEY_RE.match(line)
            if m:
                out.append((m.group(2), _value(m.group(3)), j))
    return out


def _find(lines, path):
    """The line index of the key at `path` (a list of keys from the top level), or None."""
    i, indent = -1, -1
    for key in path:
        kids = _children(lines, i, indent) if i >= 0 else \
            [(m.group(2), _value(m.group(3)), j) for j, l in enumerate(lines)
             if (m := KEY_RE.match(l)) and not m.group(1)]
        hit = next((k for k in kids if k[0] == key), None)
        if hit is None:
            return None
        i = hit[2]
        indent = len(lines[i]) - len(lines[i].lstrip(" "))
    return i


def _perm_map(lines, i, where, out):
    """{permission: level} under lines[i]; None after a finding."""
    indent = len(lines[i]) - len(lines[i].lstrip(" "))
    inline = _value(KEY_RE.match(lines[i]).group(3))
    if inline in ("{}",):
        return {}
    if inline:
        out.append(("CALLER_PERMISSIONS", where, f"permissions '{inline}': list each permission"))
        return None
    return {k: v for k, v, _ in _children(lines, i, indent)}


def caller_contract(text):
    """{'inputs': {name: {type, required}}, 'secrets': {name: {required}}} from a reusable workflow, or None."""
    lines = text.splitlines()
    call = _find(lines, ["on", "workflow_call"])
    if call is None:
        return None
    ind = len(lines[call]) - len(lines[call].lstrip(" "))
    out = {"inputs": {}, "secrets": {}}
    for key, _, j in _children(lines, call, ind):
        if key not in out:
            continue
        jind = len(lines[j]) - len(lines[j].lstrip(" "))
        for name, _, k in _children(lines, j, jind):
            props = {p: v for p, v, _ in _children(lines, k, len(lines[k]) - len(lines[k].lstrip(" ")))}
            entry = {"required": props.get("required") == "true"}
            if key == "inputs":
                entry = {"type": props.get("type"), **entry}
            out[key][name] = entry
    return out


def _breaking(old, new):
    """Changes to the contract that break a caller written for `old` (design 5.11)."""
    found = []
    for kind in ("inputs", "secrets"):
        o, n = old.get(kind) or {}, new.get(kind) or {}
        for name in sorted(set(o) - set(n)):
            found.append(f"{kind[:-1]} '{name}' removed")
        for name, e in sorted(n.items()):
            was = o.get(name)
            if was is None:
                if e.get("required"):
                    found.append(f"new required {kind[:-1]} '{name}'")
            else:
                if e.get("required") and not was.get("required"):
                    found.append(f"{kind[:-1]} '{name}' made required")
                if kind == "inputs" and was.get("type") != e.get("type"):
                    found.append(f"input '{name}' type {was.get('type')} -> {e.get('type')}")
    return found


def check_contract(root, out):
    """Design 5.11 Contract checks (gap C5). Runs when both the reusable workflow and the caller template exist."""
    rw, tp = root / RUN_WORKFLOW, root / TEMPLATE
    if not (rw.is_file() and tp.is_file()):
        return
    run_lines = rw.read_text(errors="replace").splitlines()
    tpl_lines = tp.read_text(errors="replace").splitlines()

    # CALLER_PERMISSIONS: SP-39, a job asking for more than the caller grants fails every run at startup.
    ti = _find(tpl_lines, ["permissions"])
    granted = _perm_map(tpl_lines, ti, TEMPLATE, out) if ti is not None else {}
    jobs = _find(run_lines, ["jobs"])
    if granted is not None and jobs is not None:
        for job, _, j in _children(run_lines, jobs, 0):
            jind = len(run_lines[j]) - len(run_lines[j].lstrip(" "))
            pi = next((k for key, _, k in _children(run_lines, j, jind) if key == "permissions"), None)
            if pi is None:
                continue
            asked = _perm_map(run_lines, pi, f"{RUN_WORKFLOW} jobs.{job}", out) or {}
            for perm, level in sorted(asked.items()):
                have = granted.get(perm, "none")
                if LEVELS.get(level, 2) > LEVELS.get(have, 0):
                    out.append(("CALLER_PERMISSIONS", RUN_WORKFLOW,
                                f"job '{job}' asks for {perm}: {level}, the caller template grants "
                                f"{perm}: {have} (every pinned caller would fail at startup, SP-39)"))

    # CALLER_CONTRACT: the recorded contract of the current caller_version.
    live = caller_contract("\n".join(run_lines))
    if live is None:
        out.append(("CALLER_CONTRACT", RUN_WORKFLOW, "no 'on: workflow_call:' block"))
        return
    cp = root / CONTRACT
    try:
        rec = json.loads(cp.read_text())
        assert isinstance(rec, dict) and isinstance(rec.get("caller_version"), int)
    except (OSError, ValueError, AssertionError):
        out.append(("CALLER_CONTRACT", CONTRACT, "missing, not valid JSON, or without an integer caller_version"))
        return
    m = re.search(r"^\s*CALLER_VERSION:\s*['\"]?([0-9]+)", "\n".join(run_lines), re.M)
    if not m:
        return  # BAD_TEMPLATE reports the missing CALLER_VERSION
    version = int(m.group(1))
    recorded = {"inputs": rec.get("inputs") or {}, "secrets": rec.get("secrets") or {}}
    broken = _breaking(recorded, live)
    if broken and version == rec["caller_version"]:
        out.append(("CALLER_CONTRACT", RUN_WORKFLOW, f"breaking caller-contract change needs a caller_version bump: "
                                                     f"{'; '.join(broken)}"))
    elif live != recorded or version != rec["caller_version"]:
        out.append(("CALLER_CONTRACT", CONTRACT, f"update scripts/caller_contract.json to the contract of "
                                                 f"caller_version {version}"))

    # CALLER_BUMP_NOTE: a bump since the last release is marked in the newest CHANGELOG section's Upgrade notes.
    released = rec.get("released_caller_version")
    if isinstance(released, int) and rec["caller_version"] > released:
        cl = root / CHANGELOG
        text = cl.read_text(errors="replace") if cl.is_file() else ""
        sec = re.search(r"^## \[.*?(?=^## \[|\Z)", text, re.M | re.S)
        notes = re.search(r"^### Upgrade notes\s*$(.*?)(?=^### |\Z)", sec.group(0), re.M | re.S) if sec else None
        if not (notes and "/dante:init" in notes.group(1)):
            out.append(("CALLER_BUMP_NOTE", CHANGELOG, f"caller_version {rec['caller_version']} > released "
                                                       f"{released}: the newest section's '### Upgrade notes' must "
                                                       "say to re-run `/dante:init`"))


def check_install_templates(root, out):
    """The files /dante:init writes (design 5.8). Once any of them exists, all three must, each well-formed."""
    paths = (SETUP_TEMPLATE, DEPENDABOT_TEMPLATE, BLOCK_TEMPLATE)
    if not any((root / p).is_file() for p in paths):
        return
    text = {}
    for p in paths:
        if (root / p).is_file():
            text[p] = (root / p).read_text(errors="replace")
        else:
            out.append(("BAD_INSTALL_TEMPLATE", p, "missing (all install templates go together)"))
    t = text.get(SETUP_TEMPLATE)
    if t is not None and not re.search(r"^\s+using:\s*['\"]?composite['\"]?\s*$", t, re.M):
        out.append(("BAD_INSTALL_TEMPLATE", SETUP_TEMPLATE, "needs 'runs: using: composite'"))
    t = text.get(DEPENDABOT_TEMPLATE)
    if t is not None:
        caller = root / TEMPLATE
        m = re.search(r"^\s*uses:\s*([^/\s]+/[^/\s]+)/\.github/", caller.read_text(errors="replace"), re.M) \
            if caller.is_file() else None
        want = m.group(1) if m else None
        # Dependabot names the dependency <repo>/.github/workflows/dante-run.yml, so only <repo>/* matches it.
        if not want or not re.search(r"""^\s*-\s*dependency-name:\s*(['"]?)""" + re.escape(want + "/*")
                                     + r"\1\s*(#.*)?$", t, re.M):
            out.append(("BAD_INSTALL_TEMPLATE", DEPENDABOT_TEMPLATE,
                        f"the allow entry must be the caller template's repo as {want or '?'}/*"))
    t = text.get(BLOCK_TEMPLATE)
    if t is not None:
        if t.count("<!-- dante:begin -->") != 1 or t.count("<!-- dante:end -->") != 1:
            out.append(("BAD_INSTALL_TEMPLATE", BLOCK_TEMPLATE, "needs exactly one begin and one end marker"))
        elif not re.search(r"^artifacts_dir: \{artifacts_dir\}$", t, re.M):
            out.append(("BAD_INSTALL_TEMPLATE", BLOCK_TEMPLATE, "needs the line 'artifacts_dir: {artifacts_dir}'"))


FENCE = re.compile(r"^```(\w+)[ \t]*\n(.*?)^```[ \t]*$", re.M | re.S)


def case_blocks(text):
    """Fenced blocks of a case file by info string: {"steps": "...", ...}."""
    return {m.group(1): m.group(2) for m in FENCE.finditer(text)}


def check_cases(root, out):
    fixtures = root / "evals" / "fixtures"
    for p in sorted((root / "evals" / "cases").glob("*.md")):
        rel = p.relative_to(root).as_posix()
        text = p.read_text(errors="replace")
        fm = parse_frontmatter(text) or {}
        blocks = case_blocks(text)
        problems = [f"front-matter '{k}' missing" for k in ("fixture", "max_turns") if not fm.get(k)]
        problems += [f"no ```{b} block" for b in ("steps", "checks") if not blocks.get(b, "").strip()]
        bad = [l for l in blocks.get("checks", "").splitlines() if l.strip() and " :: " not in l]
        problems += [f"check line without ' :: ': {l.strip()[:40]}" for l in bad]
        for msg in problems:
            out.append(("BAD_CASE", rel, msg))
        if fm.get("fixture") and not (fixtures / fm["fixture"]).is_dir():
            out.append(("NO_FIXTURE", rel, f"fixture '{fm['fixture']}' not under evals/fixtures/"))
    if fixtures.is_dir():
        for p in sorted(fixtures.rglob("*")):
            if p.name in ("CLAUDE.md", ".claude"):
                out.append(("FIXTURE_CONFIG", p.relative_to(root).as_posix(),
                            "store as CLAUDE.md.fixture / .claude.fixture (design §8 C2)"))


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
