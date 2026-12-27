#!/usr/bin/env python3
"""The deterministic half of /dante:init (design 5.8): render the caller, merge the Dependabot entry and the
CLAUDE.md block, and report repo facts. Text is handled line by line: the stdlib has no YAML parser, and a
merge must leave every byte it does not own untouched. Ops print JSON.

  python3 -I dante_init.py detect
  python3 -I dante_init.py pin --version <x.y.z> [--sha <40 hex>]
  python3 -I dante_init.py checks --repo <owner/name> --branch <default branch>
  python3 -I dante_init.py write --sha <40 hex> --label <label> [--artifacts-dir D] [--prompt-paths P]
                                [--automerge --codeowner <login>] [--stitch]
  python3 -I dante_init.py automerge-settings --repo <owner/name> --branch <b> [--check <name> …] [--apply]
  python3 -I dante_init.py merge-token --repo <owner/name> (--file <path> | --env <VAR>) [--delete-file]
  python3 -I dante_init.py stitch-key --repo <owner/name> (--file <path> | --env <VAR>) [--delete-file]

merge-token and stitch-key read the secret themselves and never print it: it goes to `gh secret set` on stdin.
"""
import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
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
        if re.match(r"^\s*" + key + r":\s*(#.*)?\r?$", line):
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
    if any(re.match(r"^\s*" + key + r":\s*[^\s#]", l) for l in old_lines):
        raise ValueError(f"the existing caller writes '{key}:' inline; rewrite it as a block, then run init again")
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


AUTOMERGE_COMMENTED = '      # automerge: "on"\n'


def render_caller(template, sha, label, existing, automerge=False):
    """The caller from the template, pinned to `sha # label`; inputs and extra secrets kept from `existing`.
    `automerge` turns the `automerge: "on"` input on (otherwise an existing value is kept)."""
    if not SHA_RE.match(sha or ""):
        raise ValueError(f"not a 40-hex commit SHA: {sha!r}")
    if not LABEL_RE.match(label or ""):
        raise ValueError(f"bad version label: {label!r}")
    out = template.replace("__DANTE_SHA__", sha).replace("__DANTE_VERSION__", label)
    if automerge:
        if AUTOMERGE_COMMENTED not in out:
            raise ValueError("the caller template has no commented automerge input")
        out = out.replace(AUTOMERGE_COMMENTED, AUTOMERGE_COMMENTED.replace("# ", "", 1))
    if not existing:
        return out
    lines, old = out.split("\n"), existing.split("\n")
    lines = _merge_block(lines, old, "with", lambda k: k != "caller_version"
                         and not (automerge and k.lstrip("# ") == "automerge"))
    lines = _merge_block(lines, old, "secrets", lambda k: True)
    return "\n".join(lines)


# --- dependabot -----------------------------------------------------------------------------------

def merge_dependabot(text, template, renovate):
    """(new text or None when unchanged, outcome). The entry is the template's `updates:` list item."""
    if renovate:
        return None, "renovate"
    if text is None:
        return template, "created"
    glob = re.search(r"dependency-name:\s*(\S+)", template).group(1).strip("'\"")
    if re.search(r"(?m)^\s*-?\s*dependency-name:\s*['\"]?" + re.escape(glob) + r"['\"]?\s*(#.*)?$", text):
        return None, "present"
    # Before v0.2.1 the entry named the bare repo, which matches no dependency (Dependabot names it
    # <repo>/.github/workflows/dante-run.yml): rewrite those names in place.
    bare = re.compile(r"(?m)^(\s*-?\s*dependency-name:\s*)(['\"]?)" + re.escape(glob[:-2]) + r"\2(?=\s*(#.*)?$)")
    if bare.search(text):
        return bare.sub(lambda m: m.group(1) + '"' + glob + '"', text), "renamed"
    if re.search(r"(?m)^\s*-?\s*package-ecosystem:\s*['\"]?github-actions['\"]?\s*(#.*)?$", text):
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
    while ins > start + 1 and (not lines[ins - 1].strip() or lines[ins - 1].startswith("#")):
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


def _check_paths(paths):
    for p in (paths or "").split(" "):
        if p and (not DIR_RE.match(p.rstrip("/")) or any(x == ".." for x in p.split("/"))):
            raise ValueError(f"prompt_paths must be relative paths separated by spaces: {p!r}")


def _block_values(text):
    """The block's key values; None with no markers; ValueError unless exactly one BEGIN comes before one END."""
    nb, ne = text.count(BEGIN), text.count(END)
    if nb == ne == 0:
        return None
    b, e = text.find(BEGIN), text.find(END)
    if nb != 1 or ne != 1 or e < b:
        raise ValueError(f"CLAUDE.md has broken dante markers (need one {BEGIN} before one {END}): fix it by hand")
    vals = {}
    for line in text[b:e].replace("\r", "").split("\n"):
        m = re.match(r"^(" + "|".join(BLOCK_KEYS) + r"):[ \t]*(.*?)[ \t]*$", line)
        if m:
            vals[m.group(1)] = m.group(2)
    return vals


def merge_claude_md(text, block, artifacts_dir, prompt_paths, stitch=False):
    """CLAUDE.md with the dante block; an existing block's values win, text outside the markers is kept.
    `stitch` writes `stitch: on` (design step 8), over an existing value."""
    old = _block_values(text) if text else None
    vals = {"artifacts_dir": artifacts_dir, "prompt_paths": prompt_paths or ""}
    if old is not None:
        vals.update({k: v for k, v in old.items() if k in ("artifacts_dir", "prompt_paths")})
    _check_dir(vals["artifacts_dir"])
    _check_paths(vals["prompt_paths"])
    rendered = block.replace("{artifacts_dir}", vals["artifacts_dir"])
    line = ("prompt_paths: " + vals["prompt_paths"]).rstrip()
    rendered = re.sub(r"(?m)^prompt_paths: \{prompt_paths\}$", lambda m: line, rendered)
    if stitch:
        rendered = rendered.replace(END, f"stitch: on\n{END}")
    elif old and "stitch" in old and re.match(r"^[A-Za-z0-9_-]*$", old["stitch"]):
        rendered = rendered.replace(END, f"stitch: {old['stitch']}\n{END}")
    if old is not None:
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


def _default_branch(run_git, has_origin):
    """origin's HEAD (local ref, else asked of the remote); offline: init.defaultBranch, main or master if they
    exist, else the current branch. Never a dante/* branch."""
    rc, out = run_git(["symbolic-ref", "--short", "refs/remotes/origin/HEAD"])
    if rc == 0 and "/" in out.strip():
        return out.strip().split("/", 1)[1]
    if has_origin:
        rc, out = run_git(["ls-remote", "--symref", "origin", "HEAD"])
        m = re.search(r"(?m)^ref: refs/heads/(\S+)\s+HEAD$", out) if rc == 0 else None
        if m:
            return m.group(1)
    rc, out = run_git(["config", "init.defaultBranch"])
    names = ([out.strip()] if rc == 0 and out.strip() else []) + ["main", "master"]
    for n in names:
        if run_git(["rev-parse", "--verify", "-q", f"refs/heads/{n}"])[0] == 0:
            return n
    rc, out = run_git(["branch", "--show-current"])
    cur = out.strip() if rc == 0 else ""
    return cur if cur and not cur.startswith("dante/") else (names[0] if names else "main")


def detect(root, run_git):
    rc, out = run_git(["remote", "get-url", "origin"])
    m = GITHUB_URL.match(out.strip()) if rc == 0 else None
    default = _default_branch(run_git, has_origin=rc == 0)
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


# --- pin and settings checks (read-only gh api) ---------------------------------------------------

VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
SECRETS = ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")
TITLE_CHECK = re.compile(r"action-semantic-pull-request|pr-title|commitlint")


def _gh_run(args, stdin=None, env=None):
    p = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=60, input=stdin, env=env)
    return p.returncode, p.stdout, p.stderr


UNAVAILABLE = "Upgrade to GitHub Pro"  # the 403 for protection or rulesets on a free plan's private repo


def _get(run_gh, path):
    """(HTTP status, parsed JSON or None) for a GET; never raises on an HTTP error. A 403 that says the plan
    lacks the feature is reported as 402, so callers can tell "none possible" from "not allowed to read"."""
    rc, out, err = run_gh(["api", path])
    if rc == 0:
        try:
            return 200, json.loads(out or "null")
        except ValueError:
            return 0, None
    m = re.search(r"HTTP ([0-9]{3})", err or "")
    st = int(m.group(1)) if m else 0
    return (402 if st == 403 and UNAVAILABLE in (err or "") else st), None


def dante_repo():
    """owner/name of dante-ai, from the caller template's `uses:` line (one definition)."""
    m = re.search(r"(?m)^\s*uses:\s*([^/\s]+/[^/\s]+)/\.github/workflows/dante-run\.yml@",
                  CALLER_TEMPLATE.read_text())
    return m.group(1)


def run_uses():
    """The actions dante-run.yml calls, as pinned there (`owner/name@ref`); local `./` actions excluded."""
    text = (PLUGIN_ROOT / ".github/workflows/dante-run.yml").read_text()
    return sorted(set(re.findall(r"(?m)^\s*(?:-\s*)?uses:\s*([A-Za-z0-9_.-]+/[^@\s]+@[^\s#]+)", text)))


def resolve_pin(run_gh, repo, version, sha):
    """{"sha", "label"}: the release tag v<version>, or a given commit labelled pre-v<version> (before a release)."""
    if not VERSION_RE.match(version or ""):
        raise ValueError(f"bad plugin version: {version!r}")
    if sha is not None:
        if not SHA_RE.match(sha):
            raise ValueError(f"not a 40-hex commit SHA: {sha!r}")
        return {"sha": sha, "label": f"pre-v{version}"}
    status, ref = _get(run_gh, f"repos/{repo}/git/ref/tags/v{version}")
    if status == 404:
        raise LookupError(f"no release tag v{version}: pass --sha <commit>")
    if status != 200 or not isinstance(ref, dict):
        raise LookupError(f"could not read tag v{version} of {repo} (HTTP {status})")
    obj = ref.get("object") or {}
    for _ in range(3):
        if obj.get("type") != "tag":
            break
        status, tag = _get(run_gh, f"repos/{repo}/git/tags/{obj.get('sha')}")
        if status != 200 or not isinstance(tag, dict):
            raise LookupError(f"could not read annotated tag v{version} (HTTP {status})")
        obj = tag.get("object") or {}
    if obj.get("type") != "commit" or not SHA_RE.match(obj.get("sha") or ""):
        raise LookupError(f"tag v{version} does not point at a commit")
    return {"sha": obj["sha"], "label": f"v{version}"}


def run_checks(run_gh, repo, branch, workflow_texts):
    """Warnings [{"id", "text"}] about settings that break dante or weaken review. Reads only; changes nothing."""
    warn = []

    def add(id, text):
        warn.append({"id": id, "text": text})

    st, perm = _get(run_gh, f"repos/{repo}/actions/permissions")
    if st != 200 or not isinstance(perm, dict):
        add("cannot-read:actions-permissions", f"could not read the Actions policy (HTTP {st}); check that Actions "
            "may run anthropics/claude-code-action and dante-ai's reusable workflow")
    elif not perm.get("enabled", True):
        add("actions-disabled", "GitHub Actions is disabled for this repository: dante can't run until it is enabled")
    elif perm.get("allowed_actions") == "local_only":
        add("actions-not-allowed", "the Actions policy allows only local actions: allow anthropics/claude-code-action "
            f"and {dante_repo()}'s reusable workflow")
    elif perm.get("allowed_actions") == "selected":
        st, sel = _get(run_gh, f"repos/{repo}/actions/permissions/selected-actions")
        pats = (sel or {}).get("patterns_allowed") or [] if st == 200 else None
        if pats is None:
            add("cannot-read:selected-actions", f"could not read the allowed-actions list (HTTP {st})")
        else:
            owned = bool((sel or {}).get("github_owned_allowed"))
            need = [u for u in run_uses() if not (owned and u.startswith("actions/"))]
            need.append(f"{dante_repo()}/.github/workflows/dante-run.yml@{'0' * 40}")
            miss = sorted({n.split("@")[0] for n in need if not any(fnmatch.fnmatchcase(n, p) for p in pats)})
            if miss:
                add("actions-not-allowed", "the allowed-actions list blocks " + " and ".join(miss)
                    + ": add a pattern for each, or dante's run fails at its first step")

    reviews = signed = resolution = queue = unavailable = False
    st, prot = _get(run_gh, f"repos/{repo}/branches/{branch}/protection")
    if st == 200 and isinstance(prot, dict):
        reviews |= ((prot.get("required_pull_request_reviews") or {}).get("required_approving_review_count") or 0) > 0
        signed |= bool((prot.get("required_signatures") or {}).get("enabled"))
        resolution |= bool((prot.get("required_conversation_resolution") or {}).get("enabled"))
    elif st == 402:
        unavailable = True
    elif st != 404:
        add("cannot-read:branch-protection", f"could not read branch protection of {branch} (HTTP {st}; it needs "
            "admin access): check the warnings below by hand")
    st, rules = _get(run_gh, f"repos/{repo}/rules/branches/{branch}")
    if st == 200 and isinstance(rules, list):
        for r in rules:
            t, par = r.get("type"), r.get("parameters") or {}
            if t == "pull_request":
                reviews |= (par.get("required_approving_review_count") or 0) > 0
                resolution |= bool(par.get("required_review_thread_resolution"))
            signed |= t == "required_signatures"
            queue |= t == "merge_queue"
    elif st == 402:
        unavailable = True
    elif st != 404:
        add("cannot-read:rulesets", f"could not read the rulesets of {branch} (HTTP {st})")
    if not reviews:
        add("no-approving-review", "dante's token can merge its own PRs: human review is a convention here, not a "
            f"guarantee (design 5.12); add a required approving review on {branch}"
            + (" (a private repository needs GitHub Pro or a paid plan for that)" if unavailable else ""))
    if signed:
        add("signed-commits", f"{branch} requires signed commits: merging dante's PRs may be blocked (design SP-17)")
    if queue:
        add("merge-queue", f"{branch} uses a merge queue: dante never enqueues; a human merges its PRs")
    if resolution:
        add("conversation-resolution", f"{branch} requires resolved conversations: dante leaves human review threads "
            "open for you to resolve before merging")
    if any(TITLE_CHECK.search(t) for t in workflow_texts):
        add("pr-title-check", "a workflow checks PR titles or commit messages: dante's titles are "
            "`<type>: <summary>` and its commits `dante(<id>): …`, which may fail it")

    st, info = _get(run_gh, f"repos/{repo}")
    if st == 200 and isinstance(info, dict) and info.get("delete_branch_on_merge") is False:
        add("delete-branch-off", "\"Automatically delete head branches\" is off: merged dante/* branches stay "
            "around; turning it on is recommended")

    st, sec = _get(run_gh, f"repos/{repo}/actions/secrets")
    if st != 200:
        add("cannot-read:secrets", f"could not list the repository's secret names (HTTP {st})")
    else:
        names = {s.get("name") for s in (sec or {}).get("secrets") or []}
        ost, osec = _get(run_gh, f"repos/{repo}/actions/organization-secrets")
        if ost == 200:
            names |= {s.get("name") for s in (osec or {}).get("secrets") or []}
        if not names & set(SECRETS):
            add("no-secret", "no secret CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY: run "
                "`gh secret set CLAUDE_CODE_OAUTH_TOKEN` yourself (value from `claude setup-token`)")
    return warn


# --- auto-merge setup (design 5.8, 5.12): local only, with the person's own gh login ---------------

RULESET_NAME = "dante auto-merge backstops"
LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
CODEOWNERS = ".github/CODEOWNERS"
CODEOWNERS_PLACES = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")  # where GitHub looks, in order
CODEOWNED = ("/.github/", "**/CODEOWNERS", "/.claude/", "**/CLAUDE.md")


def codeowners_text(login):
    return ("# dante auto-merge backstop (design 5.12): changes to automation and agent instructions need a\n"
            "# code owner's review, even when dante's gate is wrong. Written by /dante:init --automerge.\n"
            + "".join(f"{p} @{login}\n" for p in CODEOWNED))


def _check_names(run_gh, repo, branch):
    """Names of the checks that ran on the branch head and on its last merged PRs' heads (CI often runs only
    on pull requests), dante's own jobs left out."""
    refs = [branch]
    st, prs = _get(run_gh, f"repos/{repo}/pulls?state=closed&base={branch}&sort=updated&direction=desc&per_page=10")
    if st == 200 and isinstance(prs, list):
        refs += [p["head"]["sha"] for p in prs if p.get("merged_at") and SHA_RE.match((p.get("head") or {})
                                                                                         .get("sha") or "")][:5]
    names = set()
    for ref in refs:
        st, runs = _get(run_gh, f"repos/{repo}/commits/{ref}/check-runs?per_page=100")
        if st == 200 and isinstance(runs, dict):
            names |= {c.get("name") for c in runs.get("check_runs") or [] if c.get("name")}
    return sorted(n for n in names if not n.startswith("dante"))


def automerge_settings(run_gh, repo, branch, checks, apply):
    """Plan (or, with `apply`, make) the settings auto-merge needs: "Allow auto-merge", and a ruleset on the
    default branch with the missing rules among a required status check and Code Owner review. Never changes
    an existing rule. Returns the plan; `blocked` says why nothing can be done, `needs: "checks"` asks the
    person to pick required checks from `candidates`."""
    res = {"allow_auto_merge": "on", "ruleset": "present", "required_checks": [], "code_owner_review": False,
           "candidates": [], "needs": None, "blocked": None}

    def block(why):
        res["blocked"] = why
        return res

    st, info = _get(run_gh, f"repos/{repo}")
    if st != 200 or not isinstance(info, dict):
        return block(f"could not read {repo} (HTTP {st})")
    st, rules = _get(run_gh, f"repos/{repo}/rules/branches/{branch}")
    if st == 402:
        return block("rulesets need a public repository or a paid plan (GitHub Pro, Team); without a required "
                     "check the gate refuses every PR")
    if st != 200 or not isinstance(rules, list):
        return block(f"could not read the rules of {branch} (HTTP {st})")
    for rule in rules:
        t, par = rule.get("type"), rule.get("parameters") or {}
        if t == "merge_queue":
            return block(f"{branch} uses a merge queue: the gate refuses it (design 5.12)")
        if t == "required_status_checks":
            res["required_checks"] += [c.get("context") for c in par.get("required_status_checks") or []
                                       if c.get("context")]
        if t == "pull_request" and par.get("require_code_owner_review"):
            res["code_owner_review"] = True
    res["candidates"] = _check_names(run_gh, repo, branch)
    for c in checks:
        if c not in res["candidates"]:
            raise ValueError(f"{c!r} is not a check that ran on {branch}: pick from {res['candidates']}")
    need_checks = not res["required_checks"]
    need_rules = need_checks or not res["code_owner_review"]
    need_flag = not info.get("allow_auto_merge")
    if need_rules:
        res["ruleset"] = "needed"
    if need_flag:
        res["allow_auto_merge"] = "needed"
    if not (need_rules or need_flag):
        return res
    if not (info.get("permissions") or {}).get("admin"):
        return block(f"changing {repo}'s settings needs admin access")
    if need_rules:
        st, sets = _get(run_gh, f"repos/{repo}/rulesets")
        if st == 200 and any(s.get("name") == RULESET_NAME for s in sets or []):
            return block(f"a ruleset named {RULESET_NAME!r} exists but does not apply to {branch} as needed "
                         "(disabled, or rules removed): fix or delete it in Settings → Rules")
    if need_checks and not checks:
        if not res["candidates"]:
            return block(f"no CI check has run on {branch}: add CI first (a `chore` issue: \"add CI\"), then "
                         "run init again")
        res["needs"] = "checks"
        return res
    if not apply:
        return res
    if need_flag:
        rc, _, err = run_gh(["api", "-X", "PATCH", f"repos/{repo}", "--input", "-"],
                            stdin=json.dumps({"allow_auto_merge": True}))
        if rc != 0:
            raise LookupError(f"could not turn on auto-merge: {err.strip()[:200]}")
        res["allow_auto_merge"] = "set"
    if need_rules:
        new = []
        if need_checks:
            new.append({"type": "required_status_checks", "parameters": {
                "strict_required_status_checks_policy": False, "do_not_enforce_on_create": False,
                "required_status_checks": [{"context": c} for c in checks]}})
            res["required_checks"] = list(checks)
        if not res["code_owner_review"]:
            new.append({"type": "pull_request", "parameters": {
                "required_approving_review_count": 0, "dismiss_stale_reviews_on_push": False,
                "require_code_owner_review": True, "require_last_push_approval": False,
                "required_review_thread_resolution": False}})
            res["code_owner_review"] = True
        body = {"name": RULESET_NAME, "target": "branch", "enforcement": "active",
                "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}}, "rules": new}
        rc, _, err = run_gh(["api", "-X", "POST", f"repos/{repo}/rulesets", "--input", "-"], stdin=json.dumps(body))
        if rc != 0:
            raise LookupError(f"could not create the ruleset: {err.strip()[:200]}")
        res["ruleset"] = "created"
    return res


TOKEN_RE = re.compile(r"^(github_pat_|ghp_)[A-Za-z0-9_]{20,255}$")


def merge_token(run_gh, repo, value):
    """Check a DANTE_MERGE_TOKEN candidate and store it as the repo secret. The value goes only into the
    token's own `gh` calls (GH_TOKEN) and `gh secret set` on stdin; no message or return value holds it."""
    token = (value or "").strip()
    if not token:
        raise ValueError("the token is empty")
    if not TOKEN_RE.match(token):
        raise ValueError("this is not a GitHub token (github_pat_… or ghp_…)")
    env = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN")}
    env["GH_TOKEN"] = token
    rc, out, err = run_gh(["api", "user"], env=env)
    if rc != 0:
        m = re.search(r"HTTP ([0-9]{3})", err or "")
        raise ValueError(f"GitHub rejected the token (HTTP {m.group(1) if m else '?'}); is it expired?")
    who = json.loads(out or "{}")
    login = who.get("login") or ""
    if who.get("type") != "User":
        raise ValueError(f"the token belongs to {login or 'an unknown account'}, a bot: use a human writer's token")
    rc, _, _ = run_gh(["api", f"repos/{repo}/pulls?per_page=1"], env=env)
    if rc != 0:
        raise ValueError(f"the token can't read {repo}'s pull requests: give it access to this repository, "
                         "with Pull requests and Contents: read and write")
    st, perm = _get(run_gh, f"repos/{repo}/collaborators/{login}/permission")
    if st != 200 or (perm or {}).get("permission") not in ("admin", "maintain", "write"):
        raise ValueError(f"{login} has no write access to {repo}: the gate merges only with a writer's token")
    rc, _, err = run_gh(["secret", "set", "DANTE_MERGE_TOKEN", "--repo", repo], stdin=token)
    if rc != 0:
        raise LookupError(f"gh secret set failed: {(err or '').replace(token, '***').strip()[:200]}")
    return {"set": True, "owner": login, "kind": "fine-grained" if token.startswith("github_pat_") else "classic"}


STITCH_MCP = "https://stitch.googleapis.com/mcp"


def _stitch_list_projects(key):
    """(HTTP status, isError) of one read-only Stitch call: the handshake and tools/list accept any key."""
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": "list_projects", "arguments": {}}}).encode()
    req = urllib.request.Request(STITCH_MCP, body, {"Content-Type": "application/json", "X-Goog-Api-Key": key,
                                                    "Accept": "application/json, text/event-stream"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            text = r.read().decode(errors="replace")
            status = r.status
    except urllib.error.HTTPError as e:
        return e.code, True
    if text.lstrip().startswith(("event", "data")):
        text = "".join(l[5:] for l in text.splitlines() if l.startswith("data:"))
    try:
        return status, bool((json.loads(text).get("result") or {}).get("isError"))
    except ValueError:
        return status, True


def stitch_key(run_gh, repo, value, check=None):
    """Check a Stitch API key with one read-only call and store it as the STITCH_API_KEY repo secret (design step 8).
    The value goes only to Stitch's own endpoint and `gh secret set` on stdin; no message or return value holds it."""
    key = (value or "").strip()
    if not key:
        raise ValueError("the key is empty")
    if not re.fullmatch(r"[A-Za-z0-9._-]{20,200}", key):
        raise ValueError("this does not look like a Google API key")
    try:
        status, is_error = (check or _stitch_list_projects)(key)
    except OSError as e:
        raise LookupError(f"could not reach Stitch ({type(e).__name__}): try again later") from None
    if status != 200 or is_error:
        raise ValueError(f"Stitch rejected the key (HTTP {status}): check it in Stitch's settings")
    rc, _, err = run_gh(["secret", "set", "STITCH_API_KEY", "--repo", repo], stdin=key)
    if rc != 0:
        raise LookupError(f"gh secret set failed: {(err or '').replace(key, '***').strip()[:200]}")
    return {"set": True, "secret": "STITCH_API_KEY"}


# --- write ----------------------------------------------------------------------------------------

def _read(p):
    return p.read_text() if p.is_file() else None


def write(root, sha, label, artifacts_dir, prompt_paths, automerge=False, codeowner=None, stitch=False):
    """Write the four install files into `root` (and, with `automerge`, CODEOWNERS when the repo has none);
    report which changed. Same inputs twice → nothing changes."""
    root = Path(root)
    owners, owners_text = "skipped", None
    if automerge:
        if not LOGIN_RE.match(codeowner or ""):
            raise ValueError(f"--automerge needs --codeowner <GitHub login>, got {codeowner!r}")
        found = next((p for p in CODEOWNERS_PLACES if (root / p).is_file()), None)
        if found:
            owners = f"existing:{found}"
        else:
            owners, owners_text = "created", codeowners_text(codeowner)
    setup_created = not (root / SETUP).is_file()
    renovate = any((root / p).is_file() for p in RENOVATE)
    dep, outcome = merge_dependabot(_read(root / DEPENDABOT), DEPENDABOT_TEMPLATE.read_text(), renovate)
    texts = [  # all computed before anything is written: an error leaves the tree as it was
        (CALLER, render_caller(CALLER_TEMPLATE.read_text(), sha, label, _read(root / CALLER), automerge)),
        (CODEOWNERS, owners_text),
        (SETUP, SETUP_TEMPLATE.read_text() if setup_created else None),
        (DEPENDABOT, dep),
        (CLAUDE_MD, merge_claude_md(_read(root / CLAUDE_MD), BLOCK_TEMPLATE.read_text(),
                                    artifacts_dir or "docs/dante", prompt_paths or "", stitch)),
    ]
    changed = []
    for rel, text in texts:
        p = root / rel
        if text is not None and _read(p) != text:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
            changed.append(rel)
    if owners == "created" and CODEOWNERS not in changed:
        owners = "present"
    return {"changed": changed, "dependabot": outcome, "setup_created": setup_created, "codeowners": owners}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="op", required=True)
    sub.add_parser("detect")
    w = sub.add_parser("write")
    w.add_argument("--sha", required=True)
    w.add_argument("--label", required=True)
    w.add_argument("--artifacts-dir")
    w.add_argument("--prompt-paths")
    pn = sub.add_parser("pin")
    pn.add_argument("--version", required=True)
    pn.add_argument("--sha")
    ck = sub.add_parser("checks")
    ck.add_argument("--repo", required=True)
    ck.add_argument("--branch", required=True)
    w.add_argument("--automerge", action="store_true")
    w.add_argument("--codeowner")
    w.add_argument("--stitch", action="store_true")
    am = sub.add_parser("automerge-settings")
    am.add_argument("--repo", required=True)
    am.add_argument("--branch", required=True)
    am.add_argument("--check", action="append", default=[])
    am.add_argument("--apply", action="store_true")
    mt = sub.add_parser("merge-token")
    mt.add_argument("--repo", required=True)
    src = mt.add_mutually_exclusive_group(required=True)
    src.add_argument("--file")
    src.add_argument("--env")
    mt.add_argument("--delete-file", action="store_true")
    sk = sub.add_parser("stitch-key")
    sk.add_argument("--repo", required=True)
    ssrc = sk.add_mutually_exclusive_group(required=True)
    ssrc.add_argument("--file")
    ssrc.add_argument("--env")
    sk.add_argument("--delete-file", action="store_true")
    a = ap.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print("dante_init: /dante:init runs locally only, never in GitHub Actions", file=sys.stderr)
        return 2
    root = Path.cwd()
    try:
        if a.op == "detect":
            res = detect(root, _git(root))
        elif a.op == "pin":
            res = resolve_pin(_gh_run, dante_repo(), a.version, a.sha)
        elif a.op == "checks":
            wf = root / ".github/workflows"
            texts = [p.read_text(errors="replace") for p in sorted(wf.glob("*.y*ml"))] if wf.is_dir() else []
            res = run_checks(_gh_run, a.repo, a.branch, texts)
        elif a.op == "automerge-settings":
            res = automerge_settings(_gh_run, a.repo, a.branch, a.check, a.apply)
        elif a.op in ("merge-token", "stitch-key"):
            if a.file:
                path = Path(a.file).expanduser()
                if not path.is_file():
                    raise ValueError(f"no file {path}")
                value = path.read_text()
            else:
                value = os.environ.get(a.env) or ""
            res = (merge_token if a.op == "merge-token" else stitch_key)(_gh_run, a.repo, value)
            if a.file and a.delete_file:
                path.unlink()
                res["deleted"] = str(path)
        else:
            res = write(root, a.sha, a.label, a.artifacts_dir, a.prompt_paths, a.automerge, a.codeowner, a.stitch)
    except (ValueError, LookupError) as e:
        print(f"dante_init: {e}", file=sys.stderr)
        return 2
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
