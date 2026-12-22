import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gh_ops as g  # noqa: E402

R = "o/t"


class FakeGh:
    """Records every call; answers from `routes` keyed by (method, path-prefix)."""

    def __init__(self, routes=None):
        self.calls = []
        self.routes = routes or {}

    def __call__(self, args, stdin=None):
        method = "GET"
        if "-X" in args:
            method = args[args.index("-X") + 1]
        path = next(a for a in args if a.startswith("repos/") or a == "graphql")
        self.calls.append((method, path, json.loads(stdin) if stdin else None, list(args)))
        for (m, prefix), answer in self.routes.items():
            if m == method and path.startswith(prefix):
                if isinstance(answer, Exception):
                    raise answer
                return json.dumps(answer)
        return json.dumps({"html_url": "https://x/c/1", "updated_at": "2026-12-22T10:00:00Z"})

    def writes(self):
        return [(m, p, b) for m, p, b, _ in self.calls if m != "GET"]


def comment(id, login, body):
    return {"id": id, "user": {"login": login}, "body": body}


class Post(unittest.TestCase):
    def test_post_appends_marker(self):
        gh = FakeGh({("GET", f"repos/{R}/issues/5/comments"): []})
        g.post(gh, R, 5, "plan", "5", "Plan text", update=False)
        self.assertEqual(gh.writes(), [("POST", f"repos/{R}/issues/5/comments",
                                        {"body": "Plan text\n\n<!-- dante:plan:5 -->"})])

    def test_post_update_edits_own_comment(self):
        gh = FakeGh({("GET", f"repos/{R}/issues/5/comments"): [
            comment(1, "claude[bot]", "old plan\n\n<!-- dante:plan:5 -->"),
            comment(2, "claude[bot]", "newer plan\n\n<!-- dante:plan:5 -->"),
            comment(3, "claude[bot]", "questions\n\n<!-- dante:questions:5 -->")]})
        g.post(gh, R, 5, "plan", "5", "v3", update=True)
        self.assertEqual(gh.writes(), [("PATCH", f"repos/{R}/issues/comments/2",
                                        {"body": "v3\n\n<!-- dante:plan:5 -->"})])

    def test_post_update_ignores_spoofed_marker(self):
        gh = FakeGh({("GET", f"repos/{R}/issues/5/comments"): [
            comment(9, "mallory", "fake\n\n<!-- dante:plan:5 -->")]})
        g.post(gh, R, 5, "plan", "5", "v1", update=True)
        self.assertEqual(gh.writes(), [("POST", f"repos/{R}/issues/5/comments",
                                        {"body": "v1\n\n<!-- dante:plan:5 -->"})])

    def test_post_update_only_claude_bot(self):
        gh = FakeGh({("GET", f"repos/{R}/issues/5/comments"): [
            comment(1, "github-actions[bot]", "x\n\n<!-- dante:plan:5 -->")]})
        g.post(gh, R, 5, "plan", "5", "v2", update=True)
        self.assertEqual(gh.writes(), [("POST", f"repos/{R}/issues/5/comments",
                                        {"body": "v2\n\n<!-- dante:plan:5 -->"})])

    def test_post_rejects_unknown_kind_and_bad_id(self):
        gh = FakeGh()
        with self.assertRaises(ValueError):
            g.post(gh, R, 5, "approve", "5", "x", update=False)
        with self.assertRaises(ValueError):
            g.post(gh, R, 5, "plan", "5 -->", "x", update=False)
        self.assertEqual(gh.calls, [])

    def test_body_never_on_command_line(self):
        gh = FakeGh({("GET", f"repos/{R}/issues/5/comments"): []})
        g.post(gh, R, 5, "plan", "5", "SECRET-ISH body; rm -rf /", update=False)
        for _, _, _, args in gh.calls:
            self.assertFalse(any("SECRET-ISH" in a for a in args))


class Labels(unittest.TestCase):
    def routes(self, repo_labels, issue_labels):
        return {("GET", f"repos/{R}/labels"): [{"name": n} for n in repo_labels],
                ("GET", f"repos/{R}/issues/5/labels"): [{"name": n} for n in issue_labels]}

    def test_label_sets_one_stage(self):
        gh = FakeGh(self.routes(g.LABELS, ["dante", "bug", "dante:needs-input"]))
        g.label(gh, R, 5, "awaiting-approval")
        self.assertEqual(gh.writes(), [
            ("DELETE", f"repos/{R}/issues/5/labels/dante%3Aneeds-input", None),
            ("POST", f"repos/{R}/issues/5/labels", {"labels": ["dante:awaiting-approval"]})])

    def test_label_creates_missing(self):
        gh = FakeGh(self.routes(["dante"], ["dante"]))
        g.label(gh, R, 5, "needs-input")
        created = [b["name"] for m, p, b in gh.writes() if p == f"repos/{R}/labels"]
        self.assertEqual(sorted(created), sorted(n for n in g.LABELS if n != "dante"))
        self.assertIn({"name": "dante:needs-input", "color": "d93f0b"},
                      [b for m, p, b in gh.writes() if p == f"repos/{R}/labels"])

    def test_label_none(self):
        gh = FakeGh(self.routes(g.LABELS, ["dante", "dante:awaiting-approval", "dante:building"]))
        g.label(gh, R, 5, "none")
        self.assertEqual(gh.writes(), [
            ("DELETE", f"repos/{R}/issues/5/labels/dante%3Aawaiting-approval", None),
            ("DELETE", f"repos/{R}/issues/5/labels/dante%3Abuilding", None)])

    def test_label_rejects_unknown_stage(self):
        with self.assertRaises(ValueError):
            g.label(FakeGh(), R, 5, "done")

    def test_label_delete_404_ok(self):
        routes = self.routes(g.LABELS, ["dante", "dante:needs-input"])
        routes[("DELETE", f"repos/{R}/issues/5/labels/")] = RuntimeError("gh api: Label does not exist (HTTP 404)")
        gh = FakeGh(routes)
        g.label(gh, R, 5, "building")
        self.assertIn(("POST", f"repos/{R}/issues/5/labels", {"labels": ["dante:building"]}), gh.writes())

    def test_label_delete_other_error_raises(self):
        routes = self.routes(g.LABELS, ["dante", "dante:needs-input"])
        routes[("DELETE", f"repos/{R}/issues/5/labels/")] = RuntimeError("gh api: Server Error (HTTP 500)")
        with self.assertRaises(RuntimeError):
            g.label(FakeGh(routes), R, 5, "building")

    def test_ensure_dante(self):
        gh = FakeGh(self.routes([], []))
        g.ensure_dante(gh, R, 5)
        self.assertEqual(gh.writes(), [("POST", f"repos/{R}/labels", {"name": "dante", "color": "5319e7"}),
                                       ("POST", f"repos/{R}/issues/5/labels", {"labels": ["dante"]})])

    def test_cleanup(self):
        routes = self.routes(g.LABELS, ["dante:building"])
        routes[("GET", f"repos/{R}/issues/5/comments")] = []
        gh = FakeGh(routes)
        g.cleanup(gh, R, 5)
        w = gh.writes()
        self.assertEqual(w[0], ("DELETE", f"repos/{R}/issues/5/labels/dante%3Abuilding", None))
        self.assertEqual(w[1][:2], ("POST", f"repos/{R}/issues/5/comments"))
        self.assertTrue(w[1][2]["body"].endswith("<!-- dante:cleanup:5 -->"))


def pr(number, ref, draft=True):
    return {"number": number, "head": {"ref": ref}, "html_url": f"https://x/pull/{number}", "node_id": f"N{number}",
            "draft": draft, "state": "open", "merged_at": None}


class Pulls(unittest.TestCase):
    LIST = f"repos/{R}/pulls?"

    def test_pr_open_creates_draft(self):
        gh = FakeGh({("GET", self.LIST): [], ("POST", f"repos/{R}/pulls"): pr(9, "dante/5")})
        res = g.pr_open(gh, R, 5, "main", "fix: list says (empty)", "Body\n\nCloses #5")
        self.assertEqual(gh.writes(), [("POST", f"repos/{R}/pulls", {
            "head": "dante/5", "base": "main", "title": "fix: list says (empty)", "body": "Body\n\nCloses #5",
            "draft": True})])
        self.assertEqual((res["number"], res["created"]), (9, True))
        list_args = [a for m, p, b, a in gh.calls if m == "GET"][0]
        self.assertTrue(any("head=o:dante/5" in x for x in list_args))

    def test_pr_open_updates_existing(self):
        gh = FakeGh({("GET", self.LIST): [pr(9, "dante/5")], ("PATCH", f"repos/{R}/pulls/9"): pr(9, "dante/5")})
        res = g.pr_open(gh, R, 5, "main", "ignored", "new body")
        self.assertEqual(gh.writes(), [("PATCH", f"repos/{R}/pulls/9", {"body": "new body"})])
        self.assertEqual((res["number"], res["created"]), (9, False))

    def test_pr_open_refuses_after_closed(self):
        closed = dict(pr(9, "dante/5"), state="closed")
        gh = FakeGh({("GET", self.LIST): [closed]})
        with self.assertRaises(RuntimeError) as cm:
            g.pr_open(gh, R, 5, "main", "t", "b")
        self.assertIn("#9", str(cm.exception))
        self.assertEqual(gh.writes(), [])

    def test_pr_open_lists_all_states(self):
        gh = FakeGh({("GET", self.LIST): [], ("POST", f"repos/{R}/pulls"): pr(9, "dante/5")})
        g.pr_open(gh, R, 5, "main", "t", "b")
        list_args = [a for m, p, b, a in gh.calls if m == "GET"][0]
        self.assertTrue(any("state=all" in x for x in list_args))

    def test_pr_state(self):
        def st(prs):
            return g.pr_state(FakeGh({("GET", self.LIST): prs}), R, 5)
        self.assertEqual(st([]), ("none", None))
        self.assertEqual(st([dict(pr(9, "dante/5"), state="open")]), ("open", 9))
        self.assertEqual(st([dict(pr(9, "dante/5"), state="closed", merged_at="2026-12-22T10:00:00Z")]), ("merged", 9))
        self.assertEqual(st([dict(pr(9, "dante/5"), state="closed", merged_at=None)]), ("closed", 9))
        self.assertEqual(st([dict(pr(8, "dante/50"), state="closed")]), ("none", None))
        newest = [dict(pr(9, "dante/5"), state="closed", merged_at=None), dict(pr(12, "dante/5"), state="open")]
        self.assertEqual(st(newest), ("open", 12))

    def test_pr_state_owner_filtered(self):
        gh = FakeGh({("GET", self.LIST): []})
        g.pr_state(gh, R, 5)
        list_args = [a for m, p, b, a in gh.calls if m == "GET"][0]
        self.assertTrue(any("head=o:dante/5" in x and "state=all" in x for x in list_args))

    def test_pr_state_cli(self):
        gh = FakeGh({("GET", self.LIST): [dict(pr(9, "dante/5"), state="closed", merged_at="2026-12-22T10:00:00Z")]})
        out = io.StringIO()
        old = os.environ.get("GITHUB_ACTIONS")
        os.environ["GITHUB_ACTIONS"] = "true"
        try:
            with redirect_stdout(out):
                self.assertEqual(g.main(["pr-state", "--repo", R, "--issue", "5"], run_gh=gh), 0)
        finally:
            if old is None:
                os.environ.pop("GITHUB_ACTIONS", None)
            else:
                os.environ["GITHUB_ACTIONS"] = old
        self.assertEqual(out.getvalue().split(), ["merged", "9"])

    def test_pr_open_ignores_other_heads(self):
        gh = FakeGh({("GET", self.LIST): [pr(8, "dante/50")], ("POST", f"repos/{R}/pulls"): pr(9, "dante/5")})
        self.assertTrue(g.pr_open(gh, R, 5, "main", "t", "b")["created"])

    def test_pr_ready_graphql(self):
        gh = FakeGh({("GET", f"repos/{R}/pulls/9"): pr(9, "dante/5", draft=True), ("POST", "graphql"): {"data": {}}})
        g.pr_ready(gh, R, 9)
        w = gh.writes()
        self.assertEqual(len(w), 1)
        self.assertEqual(w[0][1], "graphql")
        self.assertIn("markPullRequestReadyForReview", w[0][2]["query"])
        self.assertEqual(w[0][2]["variables"], {"id": "N9"})

    def test_pr_ready_already_ready(self):
        gh = FakeGh({("GET", f"repos/{R}/pulls/9"): pr(9, "dante/5", draft=False)})
        g.pr_ready(gh, R, 9)
        self.assertEqual(gh.writes(), [])

    def test_pr_body_never_on_command_line(self):
        gh = FakeGh({("GET", self.LIST): [], ("POST", f"repos/{R}/pulls"): pr(9, "dante/5")})
        g.pr_open(gh, R, 5, "main", "TITLE-XYZ", "BODY-XYZ; rm -rf /")
        for _, _, _, args in gh.calls:
            self.assertFalse(any("BODY-XYZ" in a or "TITLE-XYZ" in a for a in args))


class Cli(unittest.TestCase):
    def test_refuses_outside_actions(self):
        with tempfile.TemporaryDirectory() as d:
            body = Path(d) / "b.md"
            body.write_text("x")
            env = {k: v for k, v in os.environ.items() if k != "GITHUB_ACTIONS"}
            old = dict(os.environ)
            os.environ.clear()
            os.environ.update(env)
            try:
                err = io.StringIO()
                with redirect_stderr(err), redirect_stdout(io.StringIO()):
                    rc = g.main(["post", "--repo", R, "--issue", "5", "--kind", "plan", "--id", "5",
                                 "--body-file", str(body)], run_gh=FakeGh())
            finally:
                os.environ.clear()
                os.environ.update(old)
            self.assertEqual(rc, 2)
            self.assertIn("Actions", err.getvalue())

    def test_pr_open_cli_reads_title_from_file(self):
        with tempfile.TemporaryDirectory() as d:
            t, b = Path(d) / "t.txt", Path(d) / "b.md"
            t.write_text("fix: `rm -rf` $(x) title\n")
            b.write_text("body")
            gh = FakeGh({("GET", f"repos/{R}/pulls?"): [], ("POST", f"repos/{R}/pulls"): pr(9, "dante/5")})
            old = os.environ.get("GITHUB_ACTIONS")
            os.environ["GITHUB_ACTIONS"] = "true"
            try:
                with redirect_stdout(io.StringIO()) as out:
                    rc = g.main(["pr-open", "--repo", R, "--issue", "5", "--base", "main", "--title-file", str(t),
                                 "--body-file", str(b)], run_gh=gh)
            finally:
                if old is None:
                    os.environ.pop("GITHUB_ACTIONS")
                else:
                    os.environ["GITHUB_ACTIONS"] = old
            self.assertEqual(rc, 0)
            self.assertEqual(out.getvalue().split(), ["9", "https://x/pull/9", "created"])
            self.assertEqual(gh.writes()[0][2]["title"], "fix: `rm -rf` $(x) title")

    def test_pr_open_cli_empty_title_fails(self):
        with tempfile.TemporaryDirectory() as d:
            t, b = Path(d) / "t.txt", Path(d) / "b.md"
            t.write_text("\n")
            b.write_text("body")
            os.environ["GITHUB_ACTIONS"] = "true"
            try:
                with redirect_stderr(io.StringIO()):
                    rc = g.main(["pr-open", "--repo", R, "--issue", "5", "--base", "main", "--title-file", str(t),
                                 "--body-file", str(b)], run_gh=FakeGh())
            finally:
                os.environ.pop("GITHUB_ACTIONS")
            self.assertEqual(rc, 1)

    def test_self_logins_shared(self):
        import dante_events
        self.assertIs(g.SELF_LOGINS, dante_events.SELF_LOGINS)


if __name__ == "__main__":
    unittest.main()
