import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import dante_resolve as r  # noqa: E402

REPO = "o/target"


def writer(login):
    return True


def non_writer(login):
    return False


def boom(login):
    raise RuntimeError("api down")


def no_pr(n):
    raise AssertionError("pr_head must not be called")


def sender(login="alice", kind="User"):
    return {"login": login, "type": kind}


def issue(number=12, labels=("dante",), state="open", pr=False):
    d = {"number": number, "state": state, "labels": [{"name": n} for n in labels]}
    if pr:
        d["pull_request"] = {"url": "x"}
    return d


def comment_event(body, **kw):
    return {"action": "created", "comment": {"body": body}, "issue": issue(**kw), "sender": sender()}


SHA = "a" * 40


def closed_event(ref="dante/7", repo=REPO, merged=True, sha=SHA):
    return {"action": "closed", "number": 30,
            "pull_request": {"number": 30, "state": "closed", "merged": merged, "merge_commit_sha": sha,
                             "head": {"ref": ref, "repo": {"full_name": repo}}},
            "sender": sender()}


def decide(name, event, is_writer=writer, pr_head=no_pr):
    return r.decide(name, event, REPO, is_writer, pr_head)


def res(run, id="", cleanup=False, reason=None, merged=False, pr="", merge_sha="", disarm=False):
    d = {"run": run, "id": id, "cleanup": cleanup, "merged": merged, "pr": pr, "merge_sha": merge_sha,
         "disarm": disarm}
    if reason is not None:
        d["reason"] = reason
    return d


def push_event(ref="dante/7", repo=REPO, state="open", login="alice", kind="User"):
    return {"action": "synchronize", "number": 30,
            "pull_request": {"number": 30, "state": state, "merged": False,
                             "head": {"ref": ref, "repo": {"full_name": repo}}},
            "sender": sender(login, kind)}


class Push(unittest.TestCase):
    """A push to an open dante/<id> PR by anyone but dante disarms auto-merge, with no run (design 5.6, SP-26)."""

    def test_human_push_disarms(self):
        self.assertEqual({k: v for k, v in decide("pull_request", push_event()).items() if k != "reason"},
                         res(False, "7", pr="30", disarm=True))

    def test_another_bots_push_disarms(self):
        got = decide("pull_request", push_event(login="pre-commit-ci[bot]", kind="Bot"))
        self.assertTrue(got["disarm"])
        self.assertFalse(got["run"])

    def test_no_disarm(self):
        for e in (push_event(login="claude[bot]", kind="Bot"), push_event(ref="feature/x"),
                  push_event(repo="x/fork"), push_event(state="closed"), push_event(ref="dante/x")):
            got = decide("pull_request", e)
            self.assertFalse(got["disarm"], e)
            self.assertFalse(got["run"], e)


class Decide(unittest.TestCase):
    def check(self, got, want):
        if "reason" not in want:
            got = {k: v for k, v in got.items() if k != "reason"}
        self.assertEqual(got, want)

    def test_label_dante_by_writer(self):
        e = {"action": "labeled", "label": {"name": "dante"}, "issue": issue(), "sender": sender()}
        self.check(decide("issues", e), res(True, "12"))

    def test_label_other(self):
        e = {"action": "labeled", "label": {"name": "bug"}, "issue": issue(), "sender": sender()}
        self.check(decide("issues", e), res(False, reason="not the dante label"))

    def test_unlabel_dante_by_writer(self):
        e = {"action": "unlabeled", "label": {"name": "dante"}, "issue": issue(labels=()), "sender": sender()}
        self.check(decide("issues", e), res(False, "12", cleanup=True))

    def test_bot_sender(self):
        e = {"action": "labeled", "label": {"name": "dante"}, "issue": issue(), "sender": sender("x[bot]", "Bot")}

        def never(login):
            raise AssertionError("is_writer must not be called for a bot")

        self.check(decide("issues", e, is_writer=never), res(False, reason="bot sender"))

    def test_non_writer(self):
        self.check(decide("issue_comment", comment_event("hi"), is_writer=non_writer),
                   res(False, reason="not a writer"))

    def test_permission_error(self):
        self.check(decide("issue_comment", comment_event("hi"), is_writer=boom),
                   res(False, reason="not a writer"))

    def test_comment_on_dante_issue(self):
        self.check(decide("issue_comment", comment_event("looks good")), res(True, "12"))

    def test_comment_slash_dante_start(self):
        self.check(decide("issue_comment", comment_event("/dante fix x", labels=())), res(True, "12"))

    def test_comment_slash_dante_not_line1(self):
        self.check(decide("issue_comment", comment_event("hi\n/dante approve", labels=())), res(False))

    def test_comment_quoted(self):
        self.check(decide("issue_comment", comment_event("> /dante approve", labels=())), res(False))

    def test_comment_slash_dantex_is_not_a_command(self):
        self.check(decide("issue_comment", comment_event("/dantex go", labels=())), res(False))

    def test_comment_indented_is_code_not_command(self):
        self.check(decide("issue_comment", comment_event("    /dante approve", labels=())), res(False))
        self.check(decide("issue_comment", comment_event("\t/dante", labels=())), res(False))

    def test_closed_issue(self):
        self.check(decide("issue_comment", comment_event("hi", state="closed")), res(False))

    def pr(self, ref="dante/7", repo=REPO, state="open", merged=False):
        return lambda n: {"ref": ref, "repo": repo, "state": state, "merged": merged}

    def test_pr_comment_dante_head(self):
        e = comment_event("please fix", number=30, labels=(), pr=True)
        self.check(decide("issue_comment", e, pr_head=self.pr()), res(True, "7"))

    def test_pr_comment_rerun_head(self):
        e = comment_event("please fix", number=30, labels=(), pr=True)
        self.check(decide("issue_comment", e, pr_head=self.pr("dante/7-r2")), res(False))

    def test_pr_local_head(self):
        e = comment_event("please fix", number=30, labels=(), pr=True)
        self.check(decide("issue_comment", e, pr_head=self.pr("dante/local-x")), res(False))

    def test_pr_fork_head(self):
        e = comment_event("please fix", number=30, labels=(), pr=True)
        self.check(decide("issue_comment", e, pr_head=self.pr(repo="evil/target")), res(False))

    def test_pr_merged(self):
        e = comment_event("please fix", number=30, labels=(), pr=True)
        self.check(decide("issue_comment", e, pr_head=self.pr(state="closed", merged=True)), res(False))

    def test_pr_head_lookup_error(self):
        def fail(n):
            raise RuntimeError("gh failed")

        e = comment_event("please fix", number=30, labels=(), pr=True)
        self.check(decide("issue_comment", e, pr_head=fail), res(False))

    def test_review_on_dante_pr(self):
        e = {"action": "submitted", "review": {"body": "x", "state": "commented"},
             "pull_request": {"number": 30, "state": "open", "merged": False,
                              "head": {"ref": "dante/7", "repo": {"full_name": REPO}}},
             "sender": sender()}
        self.check(decide("pull_request_review", e), res(True, "7"))

    def review_event(self, state, body):
        return {"action": "submitted", "review": {"body": body, "state": state},
                "pull_request": {"number": 30, "state": "open", "merged": False,
                                 "head": {"ref": "dante/7", "repo": {"full_name": REPO}}},
                "sender": sender()}

    def test_review_approve_only_ignored(self):
        for body in ("", None, "  \n"):
            self.check(decide("pull_request_review", self.review_event("approved", body)),
                       res(False, reason="approve-only review"))
        self.check(decide("pull_request_review", self.review_event("APPROVED", "")),
                   res(False, reason="approve-only review"))

    def test_review_approve_with_body_runs(self):
        self.check(decide("pull_request_review", self.review_event("approved", "nit: rename x")), res(True, "7"))

    def test_review_changes_requested_runs(self):
        self.check(decide("pull_request_review", self.review_event("changes_requested", "")), res(True, "7"))

    def test_pr_closed_merged_by_writer(self):
        self.check(decide("pull_request", closed_event()), res(False, "7", merged=True, pr="30", merge_sha=SHA))

    def test_pr_closed_merged_rerun_head(self):
        self.check(decide("pull_request", closed_event(ref="dante/12-r2")),
                   res(False, "12", merged=True, pr="30", merge_sha=SHA))

    def test_pr_closed_unmerged(self):
        self.check(decide("pull_request", closed_event(merged=False)), res(False))

    def test_pr_closed_merged_non_writer(self):
        self.check(decide("pull_request", closed_event(), is_writer=non_writer), res(False, reason="not a writer"))

    def test_pr_closed_merged_writer_check_error(self):
        self.check(decide("pull_request", closed_event(), is_writer=boom), res(False, reason="not a writer"))

    def test_pr_closed_fork_head(self):
        self.check(decide("pull_request", closed_event(repo="evil/target")), res(False))

    def test_pr_closed_local_head(self):
        self.check(decide("pull_request", closed_event(ref="dante/local-fix")), res(False))

    def test_pr_closed_bad_merge_sha(self):
        self.check(decide("pull_request", closed_event(sha="abc; rm -rf")), res(False))

    def test_pr_other_action(self):
        e = closed_event()
        e["action"] = "opened"
        self.check(decide("pull_request", e), res(False))

    def test_pr_closed_bot_sender(self):
        e = closed_event()
        e["sender"] = sender("dependabot[bot]", "Bot")
        self.check(decide("pull_request", e), res(False, reason="bot sender"))

    def test_unknown_event(self):
        self.check(decide("push", {"sender": sender()}), res(False))


class Cli(unittest.TestCase):
    def test_cli_writes_github_output(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            ev = d / "event.json"
            ev.write_text(json.dumps({"action": "labeled", "label": {"name": "dante"},
                                      "issue": issue(), "sender": sender()}))
            stub = d / "bin"
            stub.mkdir()
            gh = stub / "gh"
            gh.write_text("#!/bin/sh\necho write\n")
            gh.chmod(0o755)
            out = d / "out"
            env = dict(os.environ, PATH=f"{stub}:{os.environ['PATH']}", GITHUB_EVENT_NAME="issues",
                       GITHUB_EVENT_PATH=str(ev), GITHUB_REPOSITORY=REPO, GITHUB_OUTPUT=str(out))
            p = subprocess.run([sys.executable, "-I", str(HERE / "dante_resolve.py")], env=env,
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(out.read_text().splitlines(),
                             ["run=true", "id=12", "cleanup=false", "merged=false", "pr=", "merge_sha=", "disarm=false"])

    def test_cli_writes_merged_outputs(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            ev = d / "event.json"
            ev.write_text(json.dumps(closed_event()))
            stub = d / "bin"
            stub.mkdir()
            gh = stub / "gh"
            gh.write_text("#!/bin/sh\necho write\n")
            gh.chmod(0o755)
            out = d / "out"
            env = dict(os.environ, PATH=f"{stub}:{os.environ['PATH']}", GITHUB_EVENT_NAME="pull_request",
                       GITHUB_EVENT_PATH=str(ev), GITHUB_REPOSITORY=REPO, GITHUB_OUTPUT=str(out))
            p = subprocess.run([sys.executable, "-I", str(HERE / "dante_resolve.py")], env=env,
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(out.read_text().splitlines(),
                             ["run=false", "id=7", "cleanup=false", "merged=true", "pr=30", f"merge_sha={SHA}",
                              "disarm=false"])

    def test_cli_malformed_event(self):
        with tempfile.TemporaryDirectory() as d:
            ev = Path(d) / "event.json"
            ev.write_text("{not json")
            env = dict(os.environ, GITHUB_EVENT_NAME="issues", GITHUB_EVENT_PATH=str(ev),
                       GITHUB_REPOSITORY=REPO, GITHUB_OUTPUT=str(Path(d) / "out"))
            p = subprocess.run([sys.executable, "-I", str(HERE / "dante_resolve.py")], env=env,
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)

    def test_emu_login_reaches_gh(self):
        import unittest.mock as m
        with m.patch.object(r, "_gh", return_value="write") as gh:
            self.assertTrue(r.gh_is_writer(REPO, "jdoe_acme"))
        gh.assert_called_once()

    def test_bad_login_never_reaches_gh(self):
        self.assertFalse(r.gh_is_writer(REPO, "a/../../x"))


if __name__ == "__main__":
    unittest.main()
