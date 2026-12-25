#!/usr/bin/env python3
"""Chore facts for dante's `chore` pipeline and context refresh (design 5.2 DEVOPS, Chores). Read-only git, no model.

  python3 -I chore_facts.py [--root DIR] [--since SHA] [--artifacts-dir DIR]

Prints JSON from the tracked files: ci (CI systems and their files), manifests (ecosystem, path, lockfile or null),
dante_setup (the .github/actions/dante-setup composite exists), context_paths (paths whose change makes project.md
stale) and, with --since, stale and changed (the context paths changed since that commit). Vendored folders and
dante's run records are skipped. Exit 0; 2 when --root is not a git repository or --since is not a commit.
"""
import argparse
import fnmatch
import json
import subprocess
import sys
from pathlib import PurePosixPath

CI = [  # (system, glob)
    ("github-actions", ".github/workflows/*.yml"),
    ("github-actions", ".github/workflows/*.yaml"),
    ("gitlab-ci", ".gitlab-ci.yml"),
    ("circleci", ".circleci/config.yml"),
    ("jenkins", "Jenkinsfile"),
    ("azure-pipelines", "azure-pipelines.yml"),
    ("travis", ".travis.yml"),
    ("bitbucket", "bitbucket-pipelines.yml"),
]
MANIFESTS = {  # manifest file name (or glob) -> (ecosystem, lockfiles in the same folder, first found wins)
    "pyproject.toml": ("python", ["poetry.lock", "uv.lock", "pdm.lock"]),
    "requirements*.txt": ("python", []),
    "setup.py": ("python", []),
    "Pipfile": ("python", ["Pipfile.lock"]),
    "package.json": ("node", ["package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb"]),
    "Cargo.toml": ("rust", ["Cargo.lock"]),
    "go.mod": ("go", ["go.sum"]),
    "Gemfile": ("ruby", ["Gemfile.lock"]),
    "pom.xml": ("java", []),
    "build.gradle": ("java", ["gradle.lockfile"]),
    "build.gradle.kts": ("java", ["gradle.lockfile"]),
}
SKIP_DIRS = {"node_modules", ".venv", "venv", "vendor", "target", "dist", "build", "__pycache__", ".git"}
SKIP_PREFIXES = ["docs/dante/", ".dante/"]
DANTE_SETUP = ".github/actions/dante-setup/action.yml"
FIXED_CONTEXT = [".github/workflows/*", ".tool-versions", ".python-version", ".nvmrc", DANTE_SETUP]


def _git(root, *args):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or f"git {' '.join(args)} failed")
    return r.stdout


def _skipped(path, prefixes):
    if any(path.startswith(p) for p in prefixes):
        return True
    return any(part in SKIP_DIRS for part in PurePosixPath(path).parts[:-1])


def _match(path, glob):
    """fnmatch on the whole path, where `*` never crosses a `/` (fnmatch's own `*` does)."""
    return path.count("/") == glob.count("/") and fnmatch.fnmatchcase(path, glob)


LOCKFILES = {l for _, locks in MANIFESTS.values() for l in locks}


def _context_path(path, prefixes):
    """A path that feeds project.md by its name alone, tracked now or not (a deleted manifest or CI file counts)."""
    if _skipped(path, prefixes):
        return False
    name = PurePosixPath(path).name
    return (any(_match(path, g) for _, g in CI) or any(_match(path, g) for g in FIXED_CONTEXT)
            or name in LOCKFILES or any(fnmatch.fnmatchcase(name, m) for m in MANIFESTS))


def facts(root, since=None, artifacts_dir=None):
    try:
        _git(root, "rev-parse", "--git-dir")
    except (RuntimeError, OSError) as e:
        raise RuntimeError(f"{root} is not a git repository") from e
    prefixes = SKIP_PREFIXES + ([artifacts_dir.rstrip("/") + "/"] if artifacts_dir else [])
    files = sorted(p for p in _git(root, "ls-files", "-z").split("\0") if p and not _skipped(p, prefixes))
    present = set(files)

    ci = {}
    for system, glob in CI:
        for f in files:
            if _match(f, glob):
                ci.setdefault(system, []).append(f)
    ci_list = [{"system": s, "files": sorted(set(v))} for s, v in ci.items()]

    manifests = []
    for f in files:
        p = PurePosixPath(f)
        for pattern, (eco, locks) in MANIFESTS.items():
            if fnmatch.fnmatchcase(p.name, pattern):
                folder = "" if str(p.parent) == "." else str(p.parent) + "/"
                lock = next((folder + l for l in locks if folder + l in present), None)
                manifests.append({"ecosystem": eco, "path": f, "lockfile": lock})
                break

    context = set(FIXED_CONTEXT)
    for c in ci_list:
        context.update(c["files"])
    for m in manifests:
        context.add(m["path"])
        if m["lockfile"]:
            context.add(m["lockfile"])
    out = {"ci": ci_list, "manifests": manifests, "dante_setup": DANTE_SETUP in present,
           "context_paths": sorted(context)}

    if since is not None:
        try:
            _git(root, "rev-parse", "--verify", "--quiet", f"{since}^{{commit}}")
        except RuntimeError as e:
            raise RuntimeError(f"--since {since!r} is not a commit") from e
        changed = [p for p in _git(root, "diff", "-z", "--name-only", "--no-renames", f"{since}..HEAD").split("\0") if p]
        hit = sorted(p for p in changed if p in context or _context_path(p, prefixes))
        out["stale"] = bool(hit)
        out["changed"] = hit
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=".")
    ap.add_argument("--since")
    ap.add_argument("--artifacts-dir")
    a = ap.parse_args(argv)
    try:
        out = facts(a.root, a.since, a.artifacts_dir)
    except (RuntimeError, OSError) as e:
        print(f"chore_facts: {e}", file=sys.stderr)
        return 2
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
