import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import automerge_gate as g  # noqa: E402

DIR = "docs/dante"
ID = 7
PR = 12
HEAD = "c" * 40
QA_HEAD = "a" * 40
REPO = "o/r"


def f(name, patch="@@ -1,1 +1,2 @@\n x\n+y", status="modified", prev=None):
    d = {"filename": name, "status": status, "patch": patch}
    if prev:
        d["previous_filename"] = prev
    return d


def cats(files, **kw):
    return [m.split(":")[0] for m in g.risk(files, run_dir=f"{DIR}/{ID}", **kw)]


class Glob(unittest.TestCase):
    def test_patterns(self):
        self.assertTrue(g.glob_match(".github/workflows/ci.yml", ".github/**"))
        self.assertTrue(g.glob_match("a/b/package.json", "**/package.json"))
        self.assertTrue(g.glob_match("package.json", "**/package.json"))
        self.assertTrue(g.glob_match("Dockerfile.dev", "**/Dockerfile*"))
        self.assertFalse(g.glob_match("src/github.py", ".github/**"))
        self.assertFalse(g.glob_match("docs/x.md", "**/package.json"))


class Risk(unittest.TestCase):
    def test_plain_change_is_low(self):
        self.assertEqual(cats([f("src/todo.py")]), [])

    def test_each_category_by_path(self):
        for path, cat in (("CHANGELOG.md", "release"), ("VERSION", "release"),
                          (".github/workflows/ci.yml", "config"), ("docs/CODEOWNERS", "config"),
                          ("CLAUDE.md", "config"), (".env.local", "config"), ("Dockerfile", "config"),
                          ("infra/main.tf", "config"), (f"{DIR}/7/ci/ci.yml", "config"),
                          ("certs/server.pem", "secrets"), ("src/auth/views.py", "auth"),
                          ("app/billing/invoice.py", "payment"), ("package-lock.json", "dependencies"),
                          ("requirements.txt", "dependencies"), ("db/migrations/0002_x.py", "migrations")):
            with self.subTest(path=path):
                self.assertIn(cat, cats([f(path, patch="@@ -0,0 +1 @@\n+x")]))

    def test_each_term_category_by_added_or_removed_line(self):
        for line, cat in (("API_TOKEN = 1", "secrets"), ("check_password(p)", "secrets"),
                          ("if user.is_authenticated:", "auth"), ("session.clear()", "auth"),
                          ("stripe.Charge.create()", "payment")):
            for sign in ("+", "-"):
                with self.subTest(line=line, sign=sign):
                    self.assertIn(cat, cats([f("src/x.py", patch=f"@@ -1,1 +1,1 @@\n{sign}{line}")]))

    def test_term_in_a_path(self):
        self.assertIn("auth", cats([f("src/login_form.py")]))

    def test_terms_skip_this_runs_own_folder_but_paths_still_count(self):
        self.assertEqual(cats([f(f"{DIR}/{ID}/plan.md", patch="@@ -0,0 +1 @@\n+tokens and auth")]), [])
        self.assertIn("config", cats([f(f"{DIR}/{ID}/ci/x.yml", patch="@@ -0,0 +1 @@\n+x")]))

    def test_extra_deny_and_terms(self):
        self.assertIn("deny", cats([f("src/core/x.py")], deny=["src/core/**"]))
        self.assertIn("term", cats([f("src/x.py", patch="@@ -1 +1 @@\n+launch_rockets()")], terms=["rocket"]))

    def test_symlink_and_submodule(self):
        self.assertIn("link", cats([f("lib")], modes={"lib": "120000"}))
        self.assertIn("link", cats([f("vendor/x")], modes={"vendor/x": "160000"}))

    def test_weakened_tests(self):
        self.assertIn("tests", cats([f("tests/test_a.py", status="removed")]))
        self.assertIn("tests", cats([f("old/a.py", status="renamed", prev="tests/test_a.py")]))
        for marker in ("@pytest.mark.skip", "@unittest.skip('x')", "it.only(", "describe.skip(", "@Disabled",
                       "t.Skip()", "#[ignore]", "xit(", "pytest.mark.xfail"):
            with self.subTest(marker=marker):
                self.assertIn("tests", cats([f("tests/test_a.py", patch=f"@@ -1 +1,2 @@\n x\n+{marker}")]))
        self.assertNotIn("tests", cats([f("tests/test_a.py", patch="@@ -1 +1,2 @@\n x\n+assert ok")]))

    def test_changelog_unreleased_additions_are_not_release(self):
        text = "# Changelog\n\n## [Unreleased]\n\n- old\n- new entry\n\n## [1.0.0]\n- x\n"
        rng = g.unreleased_range(text)
        added = f("CHANGELOG.md", patch="@@ -5,1 +5,2 @@\n - old\n+- new entry")
        self.assertEqual(cats([added], changelog={"CHANGELOG.md": rng}), [])
        removed = f("CHANGELOG.md", patch="@@ -5,2 +5,1 @@\n - old\n-- gone")
        self.assertIn("release", cats([removed], changelog={"CHANGELOG.md": rng}))
        below = f("CHANGELOG.md", patch="@@ -8,1 +8,2 @@\n ## [1.0.0]\n+- edited")
        self.assertIn("release", cats([below], changelog={"CHANGELOG.md": rng}))
        self.assertIn("auth", cats([f("CHANGELOG.md", patch="@@ -5,1 +5,2 @@\n - old\n+- fix login")],
                                   changelog={"CHANGELOG.md": rng}))

    def test_a_file_without_a_patch_is_high(self):
        self.assertIn("unscanned", cats([f("src/big.py", patch=None)]))


def plan_comment(updated="2026-01-01T00:00:00Z"):
    return {"id": 1, "user": {"login": "claude[bot]"}, "body": f"plan\n\n<!-- dante:plan:{ID} -->",
            "created_at": updated, "updated_at": updated}


def approve(at="2026-01-02T00:00:00Z", login="alice"):
    return {"id": 2, "user": {"login": login}, "body": "/dante approve", "created_at": at, "updated_at": at}


def contents(text):
    import base64
    return {"content": base64.b64encode(text.encode()).decode(), "encoding": "base64"}


class FakeGh:
    def __init__(self, **over):
        status = f"---\npipeline: {over.pop('pipeline', 'feature')}\nstage: in-review\n---\n"
        review = over.pop("review", f"Verdict: PASS\nRound: 1\nHead: {QA_HEAD}\nRisk: low\n")
        qa = over.pop("qa", f"Verdict: PASS\nRound: 1\nHead: {QA_HEAD}\n")
        files = over.pop("files", [f("src/todo.py"), f(f"{DIR}/{ID}/review.md")])
        self.writers = over.pop("writers", {"alice"})
        self.routes = {
            f"repos/{REPO}": {"allow_auto_merge": True, "default_branch": "main"},
            f"repos/{REPO}/pulls/{PR}": {"number": PR, "state": "open", "draft": False, "user": {"login": "claude[bot]"},
                                         "head": {"ref": f"dante/{ID}", "sha": HEAD, "repo": {"full_name": REPO}},
                                         "base": {"ref": "main", "sha": "b" * 40}, "auto_merge": None},
            f"repos/{REPO}/pulls?state=open&head=o:dante/{ID}": [{"number": PR}],
            f"repos/{REPO}/pulls/{PR}/files": files,
            f"repos/{REPO}/pulls/{PR}/commits": [{"sha": QA_HEAD}, {"sha": HEAD}],
            f"repos/{REPO}/commits/{HEAD}": {"files": [{"filename": f"{DIR}/{ID}/review.md"}]},
            f"repos/{REPO}/pulls/{PR}/reviews": [],
            f"repos/{REPO}/issues/{PR}/comments": [],
            f"repos/{REPO}/issues/{PR}/events": [],
            f"repos/{REPO}/issues/{ID}/comments": [plan_comment(), approve()],
            f"repos/{REPO}/rules/branches/main": [{"type": "required_status_checks", "parameters": {
                "required_status_checks": [{"context": "test"}]}}],
            f"repos/{REPO}/contents/CLAUDE.md?ref=main": contents(f"artifacts_dir: elsewhere\n<!-- dante:begin -->\nartifacts_dir: {DIR}\n<!-- dante:end -->\n"),
            f"repos/{REPO}/contents/.claude-plugin/plugin.json?ref=main": None,
            f"repos/{REPO}/contents/{DIR}/{ID}/status.md?ref={HEAD}": contents(status),
            f"repos/{REPO}/contents/{DIR}/{ID}/qa-report.md?ref={HEAD}": contents(qa),
            f"repos/{REPO}/contents/{DIR}/{ID}/review.md?ref={HEAD}": contents(review),
            f"repos/{REPO}/git/trees/{HEAD}?recursive=1": {"truncated": False, "tree": []},
            f"repos/{REPO}/git/trees/{'b' * 40}?recursive=1": {"truncated": False, "tree": []},
        }
        self.routes.update(over)
        self.calls = []

    def __call__(self, args, stdin=None):
        self.calls.append((args, stdin))
        if args[0] == "pr":
            return ""
        if args[0] != "api":
            raise AssertionError(args)
        method = "GET"
        if "-X" in args:
            method = args[args.index("-X") + 1]
        path = next(a for a in args[1:] if a.startswith("repos/"))
        if method != "GET":
            return "{}"
        m = None
        import re
        m = re.match(r"repos/o/r/collaborators/([^/]+)/permission", path)
        if m:
            return json.dumps({"permission": "write" if m.group(1) in self.writers else "read"})
        base, _, q = path.partition("?")
        key = path if path in self.routes else base
        if "page=" in q and not q.endswith("page=1") and isinstance(self.routes.get(base), list):
            return "[]"
        if key not in self.routes:
            raise RuntimeError(f"gh: 404 {path}")
        v = self.routes[key]
        if v is None:
            raise RuntimeError(f"gh: Not Found (HTTP 404) {path}")
        if isinstance(v, Exception):
            raise v
        return json.dumps(v)

    def merged(self):
        return [a for a, _ in self.calls if a[:2] == ["pr", "merge"]]


def evaluate(gh, **kw):
    o = dict(pipelines="quick-fix,feature,product,chore", deny="", terms="")
    o.update(kw)
    return g.evaluate(gh, REPO, ID, **o)


class Rules(unittest.TestCase):
    def test_all_rules_hold_arms(self):
        gh = FakeGh()
        self.assertEqual(evaluate(gh), ("arm", PR, HEAD))

    def test_rule1_eligibility(self):
        cases = {
            "not dante's PR": {f"repos/{REPO}/pulls/{PR}": dict(FakeGh().routes[f"repos/{REPO}/pulls/{PR}"], user={"login": "alice"})},
            "draft": {f"repos/{REPO}/pulls/{PR}": dict(FakeGh().routes[f"repos/{REPO}/pulls/{PR}"], draft=True)},
            "pipeline": {"pipeline": "release"},
            "other run's docs": {"files": [f("src/a.py"), f(f"{DIR}/3/plan.md")]},
            "dante-ai": {f"repos/{REPO}/contents/.claude-plugin/plugin.json?ref=main": contents('{"name": "dante"}')},
        }
        for why, over in cases.items():
            with self.subTest(why=why):
                verdict = evaluate(FakeGh(**over))
                self.assertEqual(verdict[0], "refuse", why)
                self.assertTrue(verdict[1].startswith("not eligible"), verdict)

    def test_pipeline_not_in_the_list(self):
        self.assertEqual(evaluate(FakeGh(pipeline="chore"), pipelines="feature")[0], "refuse")

    def commits(self, qa_at, review_at, *files):
        """A PR whose commit i changes files[i]; the last one is the head."""
        shas = [f"{i:x}" * 40 for i in range(1, len(files))] + [HEAD]
        over = {f"repos/{REPO}/commits/{s}": {"files": [{"filename": n} for n in fs]} for s, fs in zip(shas, files)}
        return FakeGh(qa=f"Verdict: PASS\nHead: {shas[qa_at]}\n", review=f"Verdict: PASS\nHead: {shas[review_at]}\nRisk: low\n",
                      **over, **{f"repos/{REPO}/pulls/{PR}/commits": [{"sha": s} for s in shas]})

    def test_rule2_code_between_qa_and_review(self):
        rep, rev = f"{DIR}/{ID}/qa-report.md", f"{DIR}/{ID}/review.md"
        self.assertEqual(evaluate(self.commits(0, 1, ["src/a.py"], ["src/a.py"], [rev]))[0], "refuse")
        # QA's own commit: the report with its acceptance tests, but never code or tests without the report.
        self.assertEqual(evaluate(self.commits(0, 1, ["src/a.py"], [rep, "tests/test_a.py"], [rev]))[0], "arm")
        self.assertEqual(evaluate(self.commits(0, 1, ["src/a.py"], [rep, "src/a.py"], [rev]))[0], "refuse")
        self.assertEqual(evaluate(self.commits(0, 1, ["src/a.py"], ["tests/test_a.py"], [rev]))[0], "refuse")
        # QA's commit after the review is not covered by the review.
        self.assertEqual(evaluate(self.commits(0, 0, ["src/a.py"], [rep, "tests/test_a.py"], [rev]))[0], "refuse")

    def test_rule2_commit_list_cut_short(self):
        verdict = evaluate(FakeGh(**{f"repos/{REPO}/pulls/{PR}/commits": [{"sha": QA_HEAD}]}))
        self.assertEqual(verdict[0], "refuse")
        self.assertIn("too many commits", verdict[1])

    def test_rule2_verdicts(self):
        for why, over in (("qa fail", {"qa": f"Verdict: FAIL\nHead: {QA_HEAD}\n"}),
                          ("review fail", {"review": f"Verdict: FAIL\nHead: {QA_HEAD}\nRisk: low\n"}),
                          ("head not in PR", {"qa": "Verdict: PASS\nHead: " + "d" * 40 + "\n"}),
                          ("code after the reports", {f"repos/{REPO}/commits/{HEAD}": {"files": [{"filename": "src/a.py"}]}})):
            with self.subTest(why=why):
                v = evaluate(FakeGh(**over))
                self.assertEqual(v[0], "refuse")
                self.assertTrue(v[1].startswith("verdicts"), v)

    def test_rule3_plan_approval(self):
        for why, comments in (("none", [plan_comment()]),
                              ("stale", [plan_comment("2026-01-03T00:00:00Z"), approve("2026-01-02T00:00:00Z")]),
                              ("not a writer", [plan_comment(), approve(login="mallory")]),
                              ("plan by someone else", [dict(plan_comment(), user={"login": "alice"}), approve()])):
            with self.subTest(why=why):
                v = evaluate(FakeGh(**{f"repos/{REPO}/issues/{ID}/comments": comments}))
                self.assertEqual(v, ("refuse", "no plan approval"))

    def test_rule4_risk(self):
        v = evaluate(FakeGh(files=[f("src/auth/session.py")]))
        self.assertEqual(v[0], "refuse")
        self.assertTrue(v[1].startswith("high-risk (auth: src/auth/session.py"), v)
        for review, tag in ((f"Verdict: PASS\nHead: {QA_HEAD}\nRisk: high\n", "reviewer: high"),
                            (f"Verdict: PASS\nHead: {QA_HEAD}\n", "reviewer: no Risk line"),
                            (f"Verdict: PASS\nHead: {QA_HEAD}\nRisk: low-ish\n", "reviewer: no Risk line")):
            with self.subTest(review=review):
                v = evaluate(FakeGh(review=review))
                self.assertEqual(v, ("refuse", f"high-risk ({tag})"))

    def test_rule5_ci_enforced(self):
        rules = f"repos/{REPO}/rules/branches/main"
        for why, over in (("no rules", {rules: []}),
                          ("no contexts", {rules: [{"type": "required_status_checks", "parameters": {"required_status_checks": []}}]}),
                          ("merge queue", {rules: FakeGh().routes[rules] + [{"type": "merge_queue", "parameters": {}}]}),
                          ("403", {rules: RuntimeError("gh: Upgrade to GitHub Pro (HTTP 403)")}),
                          ("repo setting", {f"repos/{REPO}": {"allow_auto_merge": False, "default_branch": "main"}})):
            with self.subTest(why=why):
                v = evaluate(FakeGh(**over))
                self.assertEqual(v[0], "refuse")
                self.assertTrue(v[1].startswith("ci not enforced"), v)

    def test_rule6_veto_and_human_review(self):
        ev = f"repos/{REPO}/issues/{PR}/events"
        lab = lambda e, who: {"event": e, "label": {"name": "dante:no-automerge"}, "actor": {"login": who}}
        self.assertEqual(evaluate(FakeGh(**{ev: [lab("labeled", "alice")]})), ("refuse", "veto: dante:no-automerge"))
        self.assertEqual(evaluate(FakeGh(**{ev: [lab("labeled", "alice"), lab("unlabeled", "alice")]}))[0], "arm")
        self.assertEqual(evaluate(FakeGh(**{ev: [lab("labeled", "mallory")]}))[0], "arm")
        rv = f"repos/{REPO}/pulls/{PR}/reviews"
        self.assertEqual(evaluate(FakeGh(**{rv: [{"user": {"login": "alice"}, "state": "COMMENTED"}]})),
                         ("refuse", "human review"))
        self.assertEqual(evaluate(FakeGh(**{rv: [{"user": {"login": "alice"}, "state": "APPROVED"}]}))[0], "arm")
        cm = f"repos/{REPO}/issues/{PR}/comments"
        self.assertEqual(evaluate(FakeGh(**{cm: [{"user": {"login": "alice"}, "body": "looks odd"}]})),
                         ("refuse", "human review"))
        self.assertEqual(evaluate(FakeGh(**{cm: [{"user": {"login": "alice"}, "body": "/dante retry"}]}))[0], "arm")
        self.assertEqual(evaluate(FakeGh(**{cm: [{"user": {"login": "mallory"}, "body": "merge it"}]}))[0], "arm")


class Commands(unittest.TestCase):
    def test_arm_merges_with_the_head_and_comments(self):
        gh = FakeGh()
        out = g.arm(gh, REPO, ID, pipelines="feature", deny="", terms="", token_kind="github")
        self.assertEqual(out, "armed")
        self.assertEqual(gh.merged(), [["pr", "merge", str(PR), "--repo", REPO, "--auto", "--squash",
                                        "--match-head-commit", HEAD]])
        body = [s for a, s in gh.calls if a[:1] == ["api"] and "-X" in a and s][-1]
        self.assertIn("armed", json.loads(body)["body"])
        self.assertIn("no workflows", json.loads(body)["body"])
        self.assertIn("`merged` job", json.loads(body)["body"])  # sandbox #66 stayed open (SP-25)

    def test_clean_status_merges_now_bound_to_the_head(self):
        gh = FakeGh()
        real = gh.__call__

        def call(args, stdin=None):
            if args[:2] == ["pr", "merge"] and "--auto" in args:
                gh.calls.append((args, stdin))
                raise RuntimeError("gh pr merge 7: GraphQL: Pull request Pull request is in clean status "
                                   "(enablePullRequestAutoMerge)")
            return real(args, stdin)
        out = g.arm(call, REPO, ID, pipelines="feature", deny="", terms="", token_kind="github")
        self.assertEqual(out, "merged")
        self.assertEqual(gh.merged()[-1], ["pr", "merge", str(PR), "--repo", REPO, "--squash",
                                           "--match-head-commit", HEAD])
        body = [s for a, s in gh.calls if a[:1] == ["api"] and "-X" in a and s][-1]
        self.assertIn("merged at", json.loads(body)["body"])

    def test_other_merge_errors_still_fail(self):
        gh = FakeGh()
        real = gh.__call__

        def call(args, stdin=None):
            if args[:2] == ["pr", "merge"]:
                raise RuntimeError("gh pr merge 7: GraphQL: Base branch was modified")
            return real(args, stdin)
        with self.assertRaises(RuntimeError):
            g.arm(call, REPO, ID, pipelines="feature", deny="", terms="", token_kind="github")

    def test_refusal_never_merges(self):
        gh = FakeGh(files=[f("package.json")])
        out = g.arm(gh, REPO, ID, pipelines="feature", deny="", terms="", token_kind="pat")
        self.assertTrue(out.startswith("refused: high-risk (dependencies: package.json"), out)
        self.assertEqual(gh.merged(), [])

    def test_a_draft_pr_gets_no_comment(self):
        pr = dict(FakeGh().routes[f"repos/{REPO}/pulls/{PR}"], draft=True)
        gh = FakeGh(**{f"repos/{REPO}/pulls/{PR}": pr})
        out = g.arm(gh, REPO, ID, pipelines="feature", deny="", terms="", token_kind="github")
        self.assertTrue(out.startswith("refused: not eligible (draft"), out)
        self.assertEqual([a for a, _ in gh.calls if "-X" in a], [])

    def test_disarm(self):
        pr = dict(FakeGh().routes[f"repos/{REPO}/pulls/{PR}"], auto_merge={"merge_method": "squash"})
        gh = FakeGh(**{f"repos/{REPO}/pulls/{PR}": pr})
        self.assertEqual(g.disarm(gh, REPO, ID), "disarmed")
        self.assertIn(["pr", "merge", str(PR), "--repo", REPO, "--disable-auto"], [a for a, _ in gh.calls])
        self.assertFalse([a for a, _ in gh.calls if "-X" in a], "no comment without --why")
        gh = FakeGh(**{f"repos/{REPO}/pulls/{PR}": pr})
        self.assertEqual(g.disarm(gh, REPO, ID, why="a push after arming"), "disarmed")
        body = [st for a, st in gh.calls if "-X" in a][-1]
        self.assertIn("auto-merge: disarmed: a push after arming", json.loads(body)["body"])
        self.assertEqual(g.disarm(FakeGh(), REPO, ID, why="x"), "not armed")
        self.assertEqual(g.disarm(FakeGh(**{f"repos/{REPO}/pulls?state=open&head=o:dante/{ID}": []}), REPO, ID),
                         "no open PR")


if __name__ == "__main__":
    unittest.main()
