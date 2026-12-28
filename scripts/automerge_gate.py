#!/usr/bin/env python3
"""dante's auto-merge gate (design 5.12, step 7). Stdlib only; reads GitHub state through `gh api` only.

  automerge_gate.py arm    --repo O/R --issue N [--pipelines a,b] [--deny g1,g2] [--terms t1,t2] [--token-kind pat|github]
  automerge_gate.py disarm --repo O/R --issue N [--why <one line for the PR comment>]

`arm` checks the six rules of 5.12 in order and either arms `gh pr merge --auto --squash --match-head-commit
<head>` on the open `dante/<N>` PR or refuses; either way it prints `armed` (or `merged` when the checks already passed: GitHub refuses `--auto` on a mergeable PR) or `refused: <first failed rule>`
and keeps one PR comment (marker `<!-- dante:automerge:N -->`). `disarm` turns auto-merge off on that PR.
It never runs target code and trusts no file from the run job: the PR, its artifacts and its diff come from
the API at the PR head.
"""
import argparse
import base64
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dante_events import PLAN_LOGINS, SELF_LOGINS, artifacts_dir, classify, plan_updated_at  # noqa: E402
from dante_resolve import gh_is_writer, is_command  # noqa: E402

VETO = "dante:no-automerge"
DEFAULT_PIPELINES = "quick-fix,feature,product,chore"
MAX_PAGES = 30  # the files API stops at 3000 files
MAX_COMMIT_FILES = 300  # one page of a commit's files
MAX_LISTED = 5

# Built-in high-risk path globs by category (design 5.12, 1-7). `<root>` is the artifacts root.
PATHS = {
    "release": ["**/CHANGELOG*", "**/VERSION", "**/version.txt", "**/.release-please*", "**/.goreleaser*",
                "**/.releaserc*", "**/release.config.*", ".changeset/**"],
    "config": [".github/**", "**/CODEOWNERS", "<root>/*/ci/**", ".claude/**", "**/CLAUDE.md", "**/AGENTS.md",
               ".mcp.json", ".gitmodules", ".gitattributes", ".gitlab-ci.yml", ".circleci/**", "**/Jenkinsfile",
               "azure-pipelines.yml", ".travis.yml", "**/Makefile", "**/*.mk", "**/CMakeLists.txt",
               "**/webpack.config.*", "**/vite.config.*", "**/rollup.config.*", "**/tsconfig*.json",
               "**/babel.config.*", "**/.babelrc*", "**/.eslintrc*", "**/eslint.config.*", "**/.prettierrc*",
               "**/setup.cfg", "**/tox.ini", "**/pytest.ini", "**/.pre-commit-config.yaml", "**/noxfile.py",
               "**/Rakefile", "**/gradle.properties", "**/.env*", "**/Dockerfile*", "**/*.dockerfile",
               "**/docker-compose*", "**/compose.yml", "**/compose.yaml", "**/*.tf", "**/*.tfvars", "**/*.hcl",
               "**/k8s/**", "**/kubernetes/**", "**/helm/**", "**/Chart.yaml", "**/Procfile", "**/vercel.json",
               "**/netlify.toml", "**/fly.toml", "**/serverless.y*ml", "**/app.yaml"],
    "secrets": ["**/*.pem", "**/*.key", "**/*.p12", "**/*.pfx", "**/*.keystore", "**/*.jks", "**/id_rsa*",
                "**/id_ed25519*", "**/secrets/**", "**/*secret*", "**/.npmrc", "**/.pypirc", "**/credentials*"],
    "auth": ["**/auth/**", "**/*login*", "**/*session*", "**/*permission*", "**/*oauth*"],
    "payment": ["**/payment*/**", "**/*payment*", "**/billing/**", "**/checkout/**", "**/*stripe*"],
    "dependencies": ["**/package.json", "**/package-lock.json", "**/npm-shrinkwrap.json", "**/yarn.lock",
                     "**/pnpm-lock.yaml", "**/bun.lockb", "**/requirements*.txt", "**/Pipfile", "**/Pipfile.lock",
                     "**/pyproject.toml", "**/poetry.lock", "**/uv.lock", "**/setup.py", "**/go.mod", "**/go.sum",
                     "**/Cargo.toml", "**/Cargo.lock", "**/Gemfile", "**/Gemfile.lock", "**/*.gemspec",
                     "**/composer.json", "**/composer.lock", "**/pom.xml", "**/build.gradle*", "**/settings.gradle*",
                     "**/gradle.lockfile", "**/*.csproj", "**/packages.config", "**/Package.swift",
                     "**/Package.resolved", "**/Podfile", "**/Podfile.lock", "**/mix.exs", "**/mix.lock",
                     "**/pubspec.yaml", "**/pubspec.lock", "**/deno.json", "**/deno.lock"],
    "migrations": ["**/migrations/**", "**/migrate/**", "**/*migration*", "**/alembic/**", "**/db/schema.rb",
                   "**/schema.prisma", "**/*.sql"],
}
# Built-in terms (categories 3-5), matched case-insensitively in changed paths and added or removed lines.
TERMS = {
    "secrets": ["token", "secret", "api_key", "apikey", "password", "passwd", "credential", "private_key"],
    "auth": ["oauth", "jwt", "auth", "login", "session", "permission"],
    "payment": ["payment", "billing", "checkout", "invoice", "stripe", "paypal"],
}
TEST_DIRS = {"test", "tests", "__tests__", "spec", "specs", "testing"}
TEST_NAME_RE = re.compile(r"(^test_.*\.py$|_test\.[a-z]+$|\.test\.[a-z]+$|\.spec\.[a-z]+$|Tests?\.[a-z]+$)")
SKIP_MARKERS = ("@pytest.mark.skip", "pytest.skip(", "@unittest.skip", "unittest.skip", "xfail", "skipIf",
                ".skip(", ".only(", "@Disabled", "@Ignore", "t.Skip(", "#[ignore]", "xit(", "xdescribe(",
                "fit(", "fdescribe(", "@skip")
HUNK_RE = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")
RISK_RE = re.compile(r"(?m)^Risk:[ \t]*(low|high)[ \t]*$")
VERDICT_RE = re.compile(r"(?m)^Verdict:[ \t]*(\S+)[ \t]*$")
HEADSHA_RE = re.compile(r"(?m)^Head:[ \t]*([0-9a-f]{7,40})\b")
PIPELINE_RE = re.compile(r"(?m)^pipeline:[ \t]*(\S+)[ \t]*$")


# --- pure risk rules -----------------------------------------------------------------------------------------
def glob_match(path, pattern):
    """gitignore-like: `**/` any leading folders, `/**` everything below, `*` within one segment. Case-insensitive."""
    rx, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            rx, i = rx + "(?:.*/)?", i + 3
        elif pattern.startswith("/**", i) and i + 3 == len(pattern):
            rx, i = rx + "/.*", i + 3
        elif pattern.startswith("**", i):
            rx, i = rx + ".*", i + 2
        elif pattern[i] == "*":
            rx, i = rx + "[^/]*", i + 1
        elif pattern[i] == "?":
            rx, i = rx + "[^/]", i + 1
        else:
            rx, i = rx + re.escape(pattern[i]), i + 1
    return re.fullmatch(rx, path, re.I) is not None


def _is_test(path):
    parts = path.split("/")
    return any(p in TEST_DIRS for p in parts[:-1]) or TEST_NAME_RE.search(parts[-1]) is not None


def unreleased_range(text):
    """1-based (first, last) line numbers of the body under `## [Unreleased]`, or None."""
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if re.match(r"^##\s*\[Unreleased\]", l, re.I)), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return (start + 2, end)


def _changed_lines(patch):
    """Yield (sign, new_line_number_or_None, text) for each added or removed line of a unified-diff patch."""
    new = 0
    for line in (patch or "").splitlines():
        m = HUNK_RE.match(line)
        if m:
            new = int(m.group(2))
            continue
        if line.startswith("+"):
            yield "+", new, line[1:]
            new += 1
        elif line.startswith("-"):
            yield "-", None, line[1:]
        elif line.startswith("\\"):
            continue
        else:
            new += 1


def risk(files, run_dir, deny=(), terms=(), modes=None, changelog=None):
    """The fixed rules: a list of `<category>: <path>[ (<what>)]`, empty when nothing is high risk."""
    root = run_dir.rsplit("/", 1)[0]
    modes, changelog = modes or {}, changelog or {}
    out, seen = [], set()

    def hit(cat, path, what=""):
        if (cat, path) not in seen:
            seen.add((cat, path))
            out.append(f"{cat}: {path}" + (f" ({what})" if what else ""))

    extra_terms = [t.lower() for t in terms if t.strip()]
    for fobj in files:
        path, prev = fobj.get("filename", ""), fobj.get("previous_filename")
        own = path.startswith(run_dir + "/")
        for p in [path] + ([prev] if prev else []):
            for cat, globs in PATHS.items():
                for gl in globs:
                    if glob_match(p, gl.replace("<root>", root)):
                        if cat == "release" and p.rsplit("/", 1)[-1].upper().startswith("CHANGELOG") \
                                and _unreleased_only(fobj, changelog.get(p)):
                            continue
                        hit(cat, p)
            for gl in deny:
                if gl.strip() and glob_match(p, gl.strip()):
                    hit("deny", p, gl.strip())
            if modes.get(p) in ("120000", "160000"):
                hit("link", p, "symlink" if modes[p] == "120000" else "submodule")
        if (fobj.get("status") == "removed" and _is_test(path)) or (prev and _is_test(prev) and not _is_test(path)):
            hit("tests", prev or path, "test removed or moved out")
        if own:
            continue  # dante's own artifacts name the categories; path rules above still cover the folder
        low = path.lower()
        for cat, words in TERMS.items():
            for w in words:
                if w in low:
                    hit(cat, path, w)
        for w in extra_terms:
            if w in low:
                hit("term", path, w)
        if fobj.get("patch") is None:
            hit("unscanned", path, "no diff to read")
            continue
        for sign, _n, text in _changed_lines(fobj.get("patch")):
            t = text.lower()
            for cat, words in TERMS.items():
                for w in words:
                    if w in t:
                        hit(cat, path, w)
            for w in extra_terms:
                if w in t:
                    hit("term", path, w)
            if sign == "+" and _is_test(path) and any(mk in text for mk in SKIP_MARKERS):
                hit("tests", path, "skip marker added")
    return out


def _unreleased_only(fobj, rng):
    if not rng or fobj.get("status") in ("removed", "renamed") or fobj.get("patch") is None:
        return False
    for sign, n, _t in _changed_lines(fobj["patch"]):
        if sign == "-" or not (rng[0] <= n <= rng[1]):
            return False
    return True


# --- GitHub reads --------------------------------------------------------------------------------------------
def _get(run_gh, path):
    return json.loads(run_gh(["api", path]) or "null")


def _maybe(run_gh, path):
    try:
        return _get(run_gh, path)
    except RuntimeError as e:
        if "404" in str(e) or "Not Found" in str(e):
            return None
        raise


def _list(run_gh, path):
    out = []
    sep = "&" if "?" in path else "?"
    for page in range(1, MAX_PAGES + 1):
        chunk = _get(run_gh, f"{path}{sep}per_page=100&page={page}") or []
        out.extend(chunk)
        if len(chunk) < 100:
            return out
    raise RuntimeError(f"{path}: more than {MAX_PAGES * 100} entries")


def _file(run_gh, repo, path, ref):
    d = _maybe(run_gh, f"repos/{repo}/contents/{path}?ref={ref}")
    if not isinstance(d, dict) or "content" not in d:
        return None
    return base64.b64decode(d["content"]).decode("utf-8", errors="replace")


def _open_pr(run_gh, repo, issue):
    owner = repo.split("/")[0]
    prs = _get(run_gh, f"repos/{repo}/pulls?state=open&head={owner}:dante/{int(issue)}") or []
    return int(prs[0]["number"]) if prs else None


def _root(run_gh, repo, default):
    return artifacts_dir(_file(run_gh, repo, "CLAUDE.md", default))


# --- the six rules -------------------------------------------------------------------------------------------
def evaluate(run_gh, repo, issue, pipelines=DEFAULT_PIPELINES, deny="", terms="", is_writer=None):
    """("arm", pr, head) or ("refuse", reason)."""
    issue = int(issue)
    cache = {}

    def writer(login):
        if login in SELF_LOGINS or str(login).endswith("[bot]"):
            return False
        if login not in cache:
            try:
                cache[login] = bool((is_writer or _writer_via(run_gh, repo))(login))
            except Exception:
                cache[login] = False
        return cache[login]

    pr_n = _open_pr(run_gh, repo, issue)
    if pr_n is None:
        return ("refuse", "no open PR")
    repo_info = _get(run_gh, f"repos/{repo}")
    default = repo_info.get("default_branch", "main")
    pr = _get(run_gh, f"repos/{repo}/pulls/{pr_n}")
    head, base = pr["head"]["sha"], pr["base"]

    # 1. Eligible PR.
    root = _root(run_gh, repo, default)
    run_dir = f"{root}/{issue}"
    plugin = _file(run_gh, repo, ".claude-plugin/plugin.json", default)
    if plugin:
        try:
            if json.loads(plugin).get("name") == "dante":
                return ("refuse", "not eligible (dante-ai itself never auto-merges)")
        except ValueError:
            pass
    if (pr.get("user") or {}).get("login") not in PLAN_LOGINS:
        return ("refuse", "not eligible (PR is not dante's)")
    if pr["head"].get("ref") != f"dante/{issue}" or (pr["head"].get("repo") or {}).get("full_name") != repo:
        return ("refuse", "not eligible (head is not dante/<id> in this repo)")
    if pr.get("draft") or pr.get("state") != "open":
        return ("refuse", "not eligible (draft or not open)")
    status = _file(run_gh, repo, f"{run_dir}/status.md", head) or ""
    m = PIPELINE_RE.search(status)
    pipeline = m.group(1) if m else ""
    allowed = {p.strip() for p in (pipelines or DEFAULT_PIPELINES).split(",") if p.strip()} - {"release"}
    if pipeline not in allowed:
        return ("refuse", f"not eligible (pipeline {pipeline or 'unknown'} is not in automerge_pipelines)")
    files = _list(run_gh, f"repos/{repo}/pulls/{pr_n}/files")
    for fobj in files:
        for p in (fobj.get("filename", ""), fobj.get("previous_filename") or ""):
            mm = re.match(re.escape(root) + r"/([^/]+)/", p)
            if mm and mm.group(1) != str(issue):
                return ("refuse", f"not eligible (touches another run's folder: {p})")

    # 2. Verdicts at the PR head; nothing but the run folder after them (QA's own test commit excepted).
    commits = [c["sha"] for c in _list(run_gh, f"repos/{repo}/pulls/{pr_n}/commits")]
    if not commits or commits[-1] != head:  # GitHub lists at most 250: the rest would go unchecked
        return ("refuse", "verdicts (the PR's commit list does not end at its head: too many commits to check)")
    idx = []
    for name in ("qa-report.md", "review.md"):
        text = _file(run_gh, repo, f"{run_dir}/{name}", head)
        if text is None:
            return ("refuse", f"verdicts ({name} missing)")
        v = VERDICT_RE.search(text)
        if not v or v.group(1) != "PASS":
            return ("refuse", f"verdicts ({name} is not Verdict: PASS)")
        h = HEADSHA_RE.search(text)
        at = [i for i, c in enumerate(commits) if h and c.startswith(h.group(1))]
        if not at:
            return ("refuse", f"verdicts ({name} Head is not a commit of this PR)")
        idx.append(at[0])
    qa_at, review_at = idx
    for i in range(min(idx) + 1, len(commits)):
        sha = commits[i]
        changed = [x.get("filename", "") for x in (_get(run_gh, f"repos/{repo}/commits/{sha}").get("files") or [])]
        if len(changed) >= MAX_COMMIT_FILES:
            return ("refuse", f"verdicts (commit {sha[:7]} after the reports has too many files to check)")
        outside = [p for p in changed if not p.startswith(run_dir + "/")]
        # QA's Head is the commit it tested; its own commit then adds the report and its acceptance tests.
        if i <= review_at and i > qa_at and f"{run_dir}/qa-report.md" in changed and all(map(_is_test, outside)):
            continue
        if outside:
            return ("refuse", f"verdicts (commit {sha[:7]} after the reports changes {outside[0]})")

    # 3. Human plan approval.
    comments = _list(run_gh, f"repos/{repo}/issues/{issue}/comments")
    plan_at = plan_updated_at(comments, issue)
    if not any(classify(c.get("body"), writer((c.get("user") or {}).get("login", "")), c.get("created_at", ""),
                        plan_at) == "approve" for c in comments):
        return ("refuse", "no plan approval")

    # 4. Low risk: the fixed rules and REVIEWER's Risk line, either one blocks.
    paths = {x.get("filename") for x in files} | {x.get("previous_filename") for x in files if x.get("previous_filename")}
    modes = {}
    for sha in (base.get("sha"), head):
        tree = _get(run_gh, f"repos/{repo}/git/trees/{sha}?recursive=1") or {}
        if tree.get("truncated"):
            return ("refuse", "high-risk (unscanned: the tree is too large to check for links)")
        for e in tree.get("tree") or []:
            if e.get("path") in paths and e.get("mode") in ("120000", "160000"):
                modes[e["path"]] = e["mode"]
    changelog = {}
    for x in files:
        name = x.get("filename", "")
        if name.rsplit("/", 1)[-1].upper().startswith("CHANGELOG") and x.get("status") != "removed":
            text = _file(run_gh, repo, name, head)
            changelog[name] = unreleased_range(text) if text else None
    found = risk(files, run_dir, _csv(deny), _csv(terms), modes, changelog)
    review = _file(run_gh, repo, f"{run_dir}/review.md", head) or ""
    rm = RISK_RE.search(review)
    if not rm:
        found.append("reviewer: no Risk line")
    elif rm.group(1) != "low":
        found.append("reviewer: high")
    if found:
        more = f"; +{len(found) - MAX_LISTED} more" if len(found) > MAX_LISTED else ""
        return ("refuse", f"high-risk ({'; '.join(found[:MAX_LISTED])}{more})")

    # 5. CI will be enforced.
    if not repo_info.get("allow_auto_merge"):
        return ("refuse", "ci not enforced (auto-merge is off in the repo settings)")
    bref = base.get("ref", default)
    try:
        rules = _get(run_gh, f"repos/{repo}/rules/branches/{bref}") or []
    except RuntimeError as e:
        return ("refuse", f"ci not enforced (cannot read the rules of {bref}: {str(e)[:80]})")
    if any(r.get("type") == "merge_queue" for r in rules):
        return ("refuse", f"ci not enforced (merge queue on {bref}: merge by hand)")
    contexts = [c for r in rules if r.get("type") == "required_status_checks"
                for c in (r.get("parameters") or {}).get("required_status_checks") or []]
    if not contexts:
        return ("refuse", f"ci not enforced (no required status check on {bref})")

    # 6. No veto, no human review yet.
    last = None
    for e in _list(run_gh, f"repos/{repo}/issues/{pr_n}/events"):
        if e.get("event") in ("labeled", "unlabeled") and (e.get("label") or {}).get("name") == VETO \
                and writer((e.get("actor") or {}).get("login", "")):
            last = e["event"]
    if last == "labeled":
        return ("refuse", f"veto: {VETO}")
    for rv in _list(run_gh, f"repos/{repo}/pulls/{pr_n}/reviews"):
        if writer((rv.get("user") or {}).get("login", "")) and rv.get("state") != "APPROVED":
            return ("refuse", "human review")
    mark = f"<!-- dante:automerge:{issue} -->"
    for c in _list(run_gh, f"repos/{repo}/issues/{pr_n}/comments"):
        body = c.get("body") or ""
        if body.rstrip().endswith(mark) or is_command(body):
            continue
        if writer((c.get("user") or {}).get("login", "")):
            return ("refuse", "human review")
    return ("arm", pr_n, head)


def _csv(s):
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def _writer_via(run_gh, repo):
    def check(login):
        d = _get(run_gh, f"repos/{repo}/collaborators/{login}/permission")
        return d.get("permission") in ("admin", "maintain", "write")
    return check


# --- commands ------------------------------------------------------------------------------------------------
def _comment(run_gh, repo, pr, issue, text):
    mark = f"<!-- dante:automerge:{issue} -->"
    body = json.dumps({"body": f"{text}\n\n{mark}"})
    own = [c for c in _list(run_gh, f"repos/{repo}/issues/{pr}/comments")
           if (c.get("body") or "").rstrip().endswith(mark)]
    if own:
        try:
            run_gh(["api", "-X", "PATCH", f"repos/{repo}/issues/comments/{int(own[-1]['id'])}", "--input", "-"], body)
            return
        except RuntimeError:
            pass
    run_gh(["api", "-X", "POST", f"repos/{repo}/issues/{pr}/comments", "--input", "-"], body)


def arm(run_gh, repo, issue, pipelines=DEFAULT_PIPELINES, deny="", terms="", token_kind="github", is_writer=None):
    verdict = evaluate(run_gh, repo, issue, pipelines, deny, terms, is_writer)
    if verdict[0] == "arm":
        _, pr, head = verdict
        try:
            run_gh(["pr", "merge", str(pr), "--repo", repo, "--auto", "--squash", "--match-head-commit", head])
            text = f"auto-merge: armed at `{head[:7]}`; it squash-merges when the required checks pass."
            outcome = "armed"
        except RuntimeError as e:
            # GitHub refuses --auto on a PR that can merge now ("clean status": the required checks already
            # passed, sandbox #82). Every rule held at this head, so merge it now, bound to the same head.
            if "clean status" not in str(e):
                raise
            run_gh(["pr", "merge", str(pr), "--repo", repo, "--squash", "--match-head-commit", head])
            text = f"auto-merge: merged at `{head[:7]}`; the required checks had already passed."
            outcome = "merged"
        if token_kind != "pat":
            text += (" It merges with `GITHUB_TOKEN`, so no workflows run after the merge: no CI or deploy on the"
                     " default branch, and dante's `merged` job does not post \"done\" or close the issue. A"
                     " `DANTE_MERGE_TOKEN` secret changes that (design 5.6).")
        _comment(run_gh, repo, pr, issue, text)
        return outcome
    reason = verdict[1]
    if reason.startswith("not eligible (draft"):
        return f"refused: {reason}"  # still building: no comment until the PR is ready
    pr = _open_pr(run_gh, repo, issue)
    if pr is not None:
        _comment(run_gh, repo, pr, issue, f"auto-merge: refused: {reason}")
    return f"refused: {reason}"


def disarm(run_gh, repo, issue, why=""):
    pr = _open_pr(run_gh, repo, issue)
    if pr is None:
        return "no open PR"
    if not _get(run_gh, f"repos/{repo}/pulls/{pr}").get("auto_merge"):
        return "not armed"
    run_gh(["pr", "merge", str(pr), "--repo", repo, "--disable-auto"])
    if why:
        _comment(run_gh, repo, pr, issue, f"auto-merge: disarmed: {why}")
    return "disarmed"


def _real_gh(args, stdin=None):
    p = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:3])}: {p.stderr.strip()}")
    return p.stdout


def main(argv=None, run_gh=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("arm", "disarm"):
        sp = sub.add_parser(name)
        sp.add_argument("--repo", required=True)
        sp.add_argument("--issue", required=True, type=int)
        if name == "disarm":
            sp.add_argument("--why", default="")
        if name == "arm":
            sp.add_argument("--pipelines", default=DEFAULT_PIPELINES)
            sp.add_argument("--deny", default="")
            sp.add_argument("--terms", default="")
            sp.add_argument("--token-kind", choices=("pat", "github"), default="github")
    a = ap.parse_args(argv)
    run_gh = run_gh or _real_gh
    own = os.environ.get("GITHUB_REPOSITORY")
    if own and a.repo != own:
        print(f"automerge_gate: --repo {a.repo} is not this repository ({own})", file=sys.stderr)
        return 2
    try:
        if a.cmd == "arm":
            out = arm(run_gh, a.repo, a.issue, a.pipelines, a.deny, a.terms, a.token_kind,
                      lambda login: gh_is_writer(a.repo, login))
        else:
            out = disarm(run_gh, a.repo, a.issue, a.why[:200])
    except (RuntimeError, ValueError, KeyError) as e:
        out = f"refused: error ({str(e)[:120]})" if a.cmd == "arm" else f"error: {e}"
        print(out)
        return 1
    print(out)
    out_file = os.environ.get("GITHUB_OUTPUT")
    if out_file:
        with open(out_file, "a", encoding="utf-8") as f:
            f.write(f"result={out.splitlines()[0]}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
