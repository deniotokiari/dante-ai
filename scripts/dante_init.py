#!/usr/bin/env python3
"""The deterministic half of /dante:init (design 5.8): render the caller, merge the Dependabot entry and the
CLAUDE.md block, and report repo facts. Text is handled line by line: the stdlib has no YAML parser, and a
merge must leave every byte it does not own untouched. Ops print JSON.

  python3 -I dante_init.py detect
  python3 -I dante_init.py write --sha <40 hex> --label <label> [--artifacts-dir D] [--prompt-paths P]
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
CALLER_TEMPLATE = PLUGIN_ROOT / "templates/workflows/dante.yml"
SETUP_TEMPLATE = PLUGIN_ROOT / "templates/actions/dante-setup/action.yml"
DEPENDABOT_TEMPLATE = PLUGIN_ROOT / "templates/dependabot.yml"
BLOCK_TEMPLATE = PLUGIN_ROOT / "templates/claude-md-block.md"

CALLER = ".github/workflows/dante.yml"
SETUP = ".github/actions/dante-setup/action.yml"
DEPENDABOT = ".github/dependabot.yml"
CLAUDE_MD = "CLAUDE.md"
BEGIN, END = "<!-- dante:begin -->", "<!-- dante:end -->"
BLOCK_KEYS = ("artifacts_dir", "prompt_paths", "stitch")
RENOVATE = ("renovate.json", "renovate.json5", ".renovaterc", ".renovaterc.json", ".github/renovate.json",
            ".github/renovate.json5")
DOCS_GENERATORS = ("mkdocs.yml", "mkdocs.yaml", "docs/conf.py", "docusaurus.config.js", "docusaurus.config.ts",
                   "docusaurus.config.mjs")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
LABEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")
DIR_RE = re.compile(r"^[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*$")
GITHUB_URL = re.compile(r"^(?:git@github\.com:|ssh://git@github\.com/|https://github\.com/)"
                        r"([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


# --- caller ---------------------------------------------------------------------------------------

def _indent(line):
    return len(line) - len(line.lstrip(" "))


def _children(lines, key):
    """(start, end) of the lines under the first `<indent>key:` line nested in `jobs:` → `dante:`."""
    for i, line in enumerate(lines):
        if line.strip() == key + ":":
            ind, j = _indent(line), i + 1
            while j < len(lines) and (not lines[j].strip() or _indent(lines[j]) > ind):
                j += 1
            while j > i + 1 and not lines[j - 1].strip():
                j -= 1
            return i + 1, j
    return None


def _entries(lines):
    """[(key, [lines])] for a block of `key: value` children; deeper lines belong to the entry above."""
    out, ind = [], None
    for line in lines:
        if ind is None:
            ind = _indent(line)
        if _indent(line) == ind and ":" in line and line.strip():
            out.append((line.strip().split(":", 1)[0], [line]))
        elif out:
            out[-1][1].append(line)
    return out


def _merge_block(new_lines, old_lines, key, keep):
    """Carry entries of `key` from the old caller into the new one: old values win for keys in `keep(k)`."""
    nb, ob = _children(new_lines, key), _children(old_lines, key)
    if not nb or not ob:
        return new_lines
    new_e = _entries(new_lines[nb[0]:nb[1]])
    old_e = dict(_entries(old_lines[ob[0]:ob[1]]))
    merged, seen = [], set()
    for k, ls in new_e:
        seen.add(k)
        merged.extend(old_e[k] if k in old_e and keep(k) else ls)
    for k, ls in _entries(old_lines[ob[0]:ob[1]]):
        if k not in seen and keep(k):
            merged.extend(ls)
    return new_lines[:nb[0]] + merged + new_lines[nb[1]:]


def render_caller(template, sha, label, existing):
    """The caller from the template, pinned to `sha # label`; inputs and extra secrets kept from `existing`."""
    if not SHA_RE.match(sha or ""):
        raise ValueError(f"not a 40-hex commit SHA: {sha!r}")
    if not LABEL_RE.match(label or ""):
        raise ValueError(f"bad version label: {label!r}")
    out = template.replace("__DANTE_SHA__", sha).replace("__DANTE_VERSION__", label)
    if not existing:
        return out
    lines, old = out.split("\n"), existing.split("\n")
    lines = _merge_block(lines, old, "with", lambda k: k != "caller_version")
    lines = _merge_block(lines, old, "secrets", lambda k: True)
    return "\n".join(lines)


# --- dependabot -----------------------------------------------------------------------------------

def merge_dependabot(text, template, renovate):
    """(new text or None when unchanged, outcome). The entry is the template's `updates:` list item."""
    if renovate:
        return None, "renovate"
    if text is None:
        return template, "created"
    repo = re.search(r"dependency-name:\s*(\S+)", template).group(1)
    if re.search(r"(?m)^\s*-?\s*dependency-name:\s*['\"]?" + re.escape(repo) + r"['\"]?\s*$", text):
        return None, "present"
    if re.search(r"(?m)^\s*-?\s*package-ecosystem:\s*['\"]?github-actions['\"]?\s*$", text):
        return None, "existing-github-actions"
    lines = text.split("\n")
    start = next((i for i, l in enumerate(lines) if re.match(r"^updates:\s*(#.*)?$", l)), None)
    if start is None:
        return None, "no-updates-key"
    t = template.split("\n")
    ti = next(i for i, l in enumerate(t) if l.lstrip().startswith("- package-ecosystem"))
    entry = [l for l in t[ti:] if l.strip()]
    first = next((l for l in lines[start + 1:] if l.lstrip().startswith("- ")), None)
    shift = (_indent(first) if first else 2) - _indent(entry[0])
    entry = [(" " * shift + l) if shift >= 0 else l[-shift:] for l in entry]
    end = next((i for i in range(start + 1, len(lines)) if lines[i] and not lines[i][0].isspace()
                and not lines[i].startswith("#")), len(lines))
    ins = end
    while ins > start + 1 and not lines[ins - 1].strip():
        ins -= 1
    if ins == len(lines) and lines and lines[-1] == "":
        ins -= 1
    out = lines[:ins] + entry + lines[ins:]
    if ins == len(lines):
        out.append("")
    return "\n".join(out), "added"


# --- CLAUDE.md ------------------------------------------------------------------------------------

def _check_dir(d):
    if not DIR_RE.match(d or "") or any(p == ".." for p in d.split("/")):
        raise ValueError(f"artifacts_dir must be a relative path inside the repo: {d!r}")


def _block_values(text):
    b, e = text.find(BEGIN), text.find(END)
    if b < 0 or e < b:
        return None
    vals = {}
    for line in text[b:e].split("\n"):
        m = re.match(r"^(" + "|".join(BLOCK_KEYS) + r"):[ \t]*(.*?)[ \t]*$", line)
        if m:
            vals[m.group(1)] = m.group(2)
    return vals


def merge_claude_md(text, block, artifacts_dir, prompt_paths):
    """CLAUDE.md with the dante block; an existing block's values win, text outside the markers is kept."""
    old = _block_values(text) if text else None
    vals = {"artifacts_dir": artifacts_dir, "prompt_paths": prompt_paths or ""}
    if old:
        vals.update({k: v for k, v in old.items() if k in ("artifacts_dir", "prompt_paths")})
    _check_dir(vals["artifacts_dir"])
    rendered = block.replace("{artifacts_dir}", vals["artifacts_dir"])
    rendered = re.sub(r"(?m)^prompt_paths: \{prompt_paths\}$", ("prompt_paths: " + vals["prompt_paths"]).rstrip(),
                      rendered)
    if old and "stitch" in old:
        rendered = rendered.replace(END, f"stitch: {old['stitch']}\n{END}")
    if old:
        b, e = text.find(BEGIN), text.find(END) + len(END)
        inner = rendered[rendered.find(BEGIN):rendered.find(END) + len(END)]
        return text[:b] + inner + text[e:]
    if not text:
        return rendered
    return text + ("" if text.endswith("\n") else "\n") + "\n" + rendered


# --- repo facts -----------------------------------------------------------------------------------

def _git(root):
    def run_git(args):
        p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
        return p.returncode, p.stdout
    return run_git


def detect(root, run_git):
    rc, out = run_git(["symbolic-ref", "--short", "refs/remotes/origin/HEAD"])
    default = out.strip().split("/", 1)[1] if rc == 0 and "/" in out.strip() else ""
    if not default:
        rc, out = run_git(["branch", "--show-current"])
        default = out.strip() if rc == 0 and out.strip() else "main"
    rc, out = run_git(["remote", "get-url", "origin"])
    m = GITHUB_URL.match(out.strip()) if rc == 0 else None
    rc, _ = run_git(["rev-parse", "--verify", "-q", "HEAD"])
    empty = rc != 0
    ref = f"origin/{default}" if run_git(["rev-parse", "--verify", "-q", f"origin/{default}"])[0] == 0 else default
    installed = not empty and run_git(["cat-file", "-e", f"{ref}:{CALLER}"])[0] == 0
    wf = root / ".github/workflows"
    ci = sorted(p.relative_to(root).as_posix() for p in wf.glob("*.y*ml")
                if p.suffix in (".yml", ".yaml") and p.name not in ("dante.yml", "dante.yaml")) if wf.is_dir() else []
    docs = any((root / p).exists() for p in DOCS_GENERATORS) or (root / "docs/dante").is_dir()
    return {
        "installed": installed,
        "default_branch": default,
        "base_ref": ref,
        "github_repo": f"{m.group(1)}/{m.group(2)}" if m else None,
        "renovate": any((root / p).is_file() for p in RENOVATE),
        "suggest_artifacts_dir": ".dante" if docs else "docs/dante",
        "ci_workflows": ci,
        "setup_exists": (root / SETUP).is_file(),
        "empty": empty,
    }


# --- write ----------------------------------------------------------------------------------------

def _read(p):
    return p.read_text() if p.is_file() else None


def write(root, sha, label, artifacts_dir, prompt_paths):
    """Write the four install files into `root`; report which changed. Same inputs twice → nothing changes."""
    root = Path(root)
    changed = []

    def put(rel, text):
        p = root / rel
        if text is not None and _read(p) != text:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
            changed.append(rel)

    put(CALLER, render_caller(CALLER_TEMPLATE.read_text(), sha, label, _read(root / CALLER)))
    setup_created = not (root / SETUP).is_file()
    if setup_created:
        put(SETUP, SETUP_TEMPLATE.read_text())
    renovate = any((root / p).is_file() for p in RENOVATE)
    new, outcome = merge_dependabot(_read(root / DEPENDABOT), DEPENDABOT_TEMPLATE.read_text(), renovate)
    put(DEPENDABOT, new)
    put(CLAUDE_MD, merge_claude_md(_read(root / CLAUDE_MD), BLOCK_TEMPLATE.read_text(),
                                   artifacts_dir or "docs/dante", prompt_paths or ""))
    return {"changed": changed, "dependabot": outcome, "setup_created": setup_created}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="op", required=True)
    sub.add_parser("detect")
    w = sub.add_parser("write")
    w.add_argument("--sha", required=True)
    w.add_argument("--label", required=True)
    w.add_argument("--artifacts-dir")
    w.add_argument("--prompt-paths")
    a = ap.parse_args(argv)
    root = Path.cwd()
    try:
        if a.op == "detect":
            res = detect(root, _git(root))
        else:
            res = write(root, a.sha, a.label, a.artifacts_dir, a.prompt_paths)
    except (ValueError, LookupError) as e:
        print(f"dante_init: {e}", file=sys.stderr)
        return 2
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
