"""Tests for dante_init.py. Run: python3 -I -m unittest discover -s scripts -p 'test_*.py'"""
import difflib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dante_init as di  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CALLER = (ROOT / "templates/workflows/dante.yml").read_text()
DEPENDABOT = (ROOT / "templates/dependabot.yml").read_text()
BLOCK = (ROOT / "templates/claude-md-block.md").read_text()
SHA1 = "0123456789abcdef0123456789abcdef01234567"
SHA2 = "89abcdef0123456789abcdef0123456789abcdef"


class Caller(unittest.TestCase):
    def test_render_fills_pin(self):
        out = di.render_caller(CALLER, SHA1, "v0.1.0", None)
        self.assertNotIn("__DANTE", out)
        self.assertRegex(out, r"(?m)^\s+uses: \S+/dante-run\.yml@" + SHA1 + r" # v0\.1\.0$")

    def test_render_rejects_bad_sha(self):
        for bad in ("abc", SHA1.upper(), SHA1 + "0", "main"):
            with self.assertRaises(ValueError):
                di.render_caller(CALLER, bad, "v0.1.0", None)

    def test_render_rejects_bad_label(self):
        with self.assertRaises(ValueError):
            di.render_caller(CALLER, SHA1, "v1\n    evil: x", None)

    def test_render_keeps_inputs(self):
        old = di.render_caller(CALLER, SHA1, "v0.1.0", None).replace(
            "      caller_version: 1\n",
            "      caller_version: 0\n      timeout_minutes: 40\n      max_turns: 80\n      foo: bar\n")
        out = di.render_caller(CALLER, SHA2, "v0.2.0", old)
        for line in ("      timeout_minutes: 40\n", "      max_turns: 80\n", "      foo: bar\n",
                     "      caller_version: 1\n"):
            self.assertIn(line, out)
        self.assertNotIn("caller_version: 0", out)

    def test_render_keeps_extra_secret(self):
        old = di.render_caller(CALLER, SHA1, "v0.1.0", None) + "      STITCH_API_KEY: ${{ secrets.STITCH_API_KEY }}\n"
        out = di.render_caller(CALLER, SHA1, "v0.1.0", old)
        self.assertIn("      STITCH_API_KEY: ${{ secrets.STITCH_API_KEY }}\n", out)
        self.assertEqual(out.count("CLAUDE_CODE_OAUTH_TOKEN:"), 1)

    def test_render_keeps_inputs_after_commented_key(self):
        old = di.render_caller(CALLER, SHA1, "v0.1.0", None).replace(
            "    with:\n      caller_version: 1\n", "    with:  # inputs\n      caller_version: 1\n      max_turns: 80\n")
        self.assertIn("      max_turns: 80\n", di.render_caller(CALLER, SHA2, "v0.1.0", old))

    def test_render_refuses_flow_mapping_inputs(self):
        old = di.render_caller(CALLER, SHA1, "v0.1.0", None).replace(
            "    with:\n      caller_version: 1\n", "    with: {caller_version: 1, max_turns: 80}\n")
        with self.assertRaisesRegex(ValueError, "with"):
            di.render_caller(CALLER, SHA2, "v0.1.0", old)

    def test_render_same_twice(self):
        once = di.render_caller(CALLER, SHA1, "v0.1.0", None)
        self.assertEqual(di.render_caller(CALLER, SHA1, "v0.1.0", once), once)

    def test_render_new_pin_one_line(self):
        once = di.render_caller(CALLER, SHA1, "v0.1.0", None)
        twice = di.render_caller(CALLER, SHA2, "v0.1.1", once)
        d = [l for l in difflib.unified_diff(once.splitlines(), twice.splitlines(), lineterm="", n=0)
             if l[:1] in "+-" and not l.startswith(("+++", "---"))]
        self.assertEqual(len(d), 2)
        self.assertTrue(d[0].startswith("-") and d[1].startswith("+") and SHA2 in d[1])


class Dependabot(unittest.TestCase):
    def test_dependabot_created(self):
        self.assertEqual(di.merge_dependabot(None, DEPENDABOT, False), (DEPENDABOT, "created"))

    def test_dependabot_present(self):
        text = DEPENDABOT.replace("weekly", "daily")
        self.assertEqual(di.merge_dependabot(text, DEPENDABOT, False), (None, "present"))

    def test_dependabot_existing_actions_entry(self):
        text = 'version: 2\nupdates:\n  - package-ecosystem: "github-actions"\n    directory: "/"\n'
        self.assertEqual(di.merge_dependabot(text, DEPENDABOT, False), (None, "existing-github-actions"))

    def test_dependabot_inline_comments(self):
        text = 'version: 2\nupdates:\n  - package-ecosystem: "github-actions" # ci\n    directory: /\n'
        self.assertEqual(di.merge_dependabot(text, DEPENDABOT, False), (None, "existing-github-actions"))
        text = 'version: 2\nupdates:\n  - package-ecosystem: pip\n    allow:\n      - dependency-name: "deniotokiari/dante-ai/*"  # x\n'
        self.assertEqual(di.merge_dependabot(text, DEPENDABOT, False), (None, "present"))

    def test_dependabot_old_name_renamed(self):
        # v0.1.0/v0.2.0 installed the bare name, which matches no dependency: init rewrites it in place.
        text = ("version: 2\nupdates:\n  - package-ecosystem: github-actions\n    directory: /\n"
                "    allow:\n      - dependency-name: deniotokiari/dante-ai  # x\n"
                "    ignore:\n      - dependency-name: 'deniotokiari/dante-ai'\n"
                '        update-types: ["version-update:semver-major"]\n'
                "      - dependency-name: deniotokiari/dante-ai-other\n")
        new, outcome = di.merge_dependabot(text, DEPENDABOT, False)
        self.assertEqual(outcome, "renamed")
        self.assertEqual(new, text.replace("dependency-name: deniotokiari/dante-ai  # x",
                                           'dependency-name: "deniotokiari/dante-ai/*"  # x')
                         .replace("dependency-name: 'deniotokiari/dante-ai'\n",
                                  'dependency-name: "deniotokiari/dante-ai/*"\n'))
        self.assertEqual(di.merge_dependabot(new, DEPENDABOT, False), (None, "present"))

    def test_dependabot_renovate(self):
        self.assertEqual(di.merge_dependabot(None, DEPENDABOT, True), (None, "renovate"))

    def test_dependabot_no_updates_key(self):
        self.assertEqual(di.merge_dependabot("version: 2\n", DEPENDABOT, False), (None, "no-updates-key"))

    def test_dependabot_added_keeps_bytes(self):
        head = ("# keep me\nversion: 2\nupdates:\n    # pip first\n    - package-ecosystem: pip\n"
                "      directory: /\n      schedule:\n        interval: daily\n\n")
        tail = "registries:\n  npm:\n    type: npm-registry  # trailing\n"
        new, outcome = di.merge_dependabot(head + tail, DEPENDABOT, False)
        self.assertEqual(outcome, "added")
        self.assertTrue(new.startswith(head.rstrip("\n") + "\n"))
        self.assertTrue(new.endswith("\n" + tail))
        self.assertIn("\n    - package-ecosystem: github-actions\n      directory: /\n", new)
        self.assertIn('\n        - dependency-name: "deniotokiari/dante-ai/*"\n', new)

    def test_dependabot_comment_before_next_key(self):
        head = ("version: 2\nupdates:\n  - package-ecosystem: pip\n    directory: /\n"
                "    schedule:\n      interval: weekly\n")
        tail = "# registries used by the pip entry\nregistries:\n  npm:\n    type: npm-registry\n"
        new, outcome = di.merge_dependabot(head + tail, DEPENDABOT, False)
        self.assertEqual(outcome, "added")
        self.assertTrue(new.startswith(head + "  - package-ecosystem: github-actions\n"))
        self.assertTrue(new.endswith("\n" + tail))
        self.assertEqual(new.count("# registries used by the pip entry"), 1)

    def test_dependabot_comment_between_items(self):
        text = ("version: 2\nupdates:\n  - package-ecosystem: pip\n    directory: /\n"
                "# second\n  - package-ecosystem: npm\n    directory: /\n")
        new, outcome = di.merge_dependabot(text, DEPENDABOT, False)
        self.assertEqual(outcome, "added")
        self.assertTrue(new.startswith(text + "  - package-ecosystem: github-actions\n"))

    def test_dependabot_comment_at_eof(self):
        head = "version: 2\nupdates:\n  - package-ecosystem: pip\n    directory: /\n"
        new, outcome = di.merge_dependabot(head + "# end\n", DEPENDABOT, False)
        self.assertEqual(outcome, "added")
        self.assertTrue(new.startswith(head + "  - package-ecosystem: github-actions\n"))
        self.assertTrue(new.endswith("\n# end\n"))

    def test_dependabot_added_at_eof_without_newline(self):
        text = "version: 2\nupdates:\n  - package-ecosystem: pip\n    directory: /"
        new, outcome = di.merge_dependabot(text, DEPENDABOT, False)
        self.assertEqual(outcome, "added")
        self.assertTrue(new.startswith(text + "\n  - package-ecosystem: github-actions\n"))


class ClaudeMd(unittest.TestCase):
    def test_claude_md_created(self):
        out = di.merge_claude_md(None, BLOCK, "docs/dante", "")
        self.assertIn("\nartifacts_dir: docs/dante\n", out)
        self.assertIn("\nprompt_paths:\n", out)
        self.assertNotIn("{", out.replace("{artifacts_dir}", ""))

    def test_claude_md_appended_no_trailing_newline(self):
        out = di.merge_claude_md("# Project\n\nsome text", BLOCK, "docs/dante", "prompts/")
        self.assertTrue(out.startswith("# Project\n\nsome text\n\n<!-- dante:begin -->\n"))
        self.assertIn("\nprompt_paths: prompts/\n", out)

    def test_claude_md_block_replaced_keeps_values(self):
        old = di.merge_claude_md("# P\n", BLOCK, ".dante", "a/ b/").replace(
            "<!-- dante:end -->", "stitch: on\n<!-- dante:end -->").replace("## dante", "## old heading")
        out = di.merge_claude_md(old, BLOCK, "docs/dante", "")
        self.assertIn("\nartifacts_dir: .dante\n", out)
        self.assertIn("\nprompt_paths: a/ b/\n", out)
        self.assertIn("\nstitch: on\n<!-- dante:end -->", out)
        self.assertNotIn("old heading", out)
        self.assertEqual(out.count("<!-- dante:begin -->"), 1)

    def test_claude_md_outside_text_identical(self):
        before, after = "# P\r\n\r\nintro\n\n", "\n## After\ntrailing text"
        old = before + di.merge_claude_md(None, BLOCK, "docs/dante", "").rstrip("\n") + after
        out = di.merge_claude_md(old, BLOCK, "docs/dante", "x/")
        self.assertTrue(out.startswith(before + "<!-- dante:begin -->"))
        self.assertTrue(out.endswith("<!-- dante:end -->" + after))

    def test_claude_md_empty_block_replaced(self):
        out = di.merge_claude_md("# P\n\n<!-- dante:begin -->\n<!-- dante:end -->\n", BLOCK, "docs/dante", "")
        self.assertEqual(out.count("<!-- dante:begin -->"), 1)
        self.assertIn("artifacts_dir: docs/dante\n", out)

    def test_claude_md_broken_markers_refused(self):
        for bad in ("# P\n<!-- dante:begin -->\nmine\n", "<!-- dante:end -->\nx\n<!-- dante:begin -->\n",
                    BLOCK + BLOCK, "x\n<!-- dante:end -->\n"):
            with self.assertRaisesRegex(ValueError, "markers"):
                di.merge_claude_md(bad, BLOCK, "docs/dante", "")

    def test_claude_md_crlf_block_upgrade(self):
        old = di.merge_claude_md(None, BLOCK, ".dante", "p/").replace("\n", "\r\n")
        out = di.merge_claude_md(old, BLOCK, "docs/dante", "")
        self.assertIn("artifacts_dir: .dante", out)
        self.assertIn("prompt_paths: p/", out)

    def test_claude_md_rejects_bad_prompt_paths(self):
        for bad in ("a\nartifacts_dir: ../x", "p\\x", "$(id)", "../up", "/abs"):
            with self.assertRaises(ValueError, msg=bad):
                di.merge_claude_md(None, BLOCK, "docs/dante", bad)
        self.assertIn("prompt_paths: prompts/ AGENTS.md\n", di.merge_claude_md(None, BLOCK, "docs/dante", "prompts/ AGENTS.md"))

    def test_claude_md_rejects_bad_dir(self):
        for bad in ("/abs", "../up", "a b", "docs/../x", ""):
            with self.assertRaises(ValueError):
                di.merge_claude_md(None, BLOCK, bad, "")


def fake_git(answers):
    """answers: {"symbolic-ref": (rc, out), ...} keyed by the git subcommand."""
    def run_git(args):
        return answers.get(args[0], (1, ""))
    return run_git


class Detect(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())

    def test_detect_default_branch_master(self):
        d = di.detect(self.root, fake_git({"symbolic-ref": (0, "origin/master\n"), "branch": (0, "feature\n")}))
        self.assertEqual(d["default_branch"], "master")

    def test_detect_default_branch_falls_back_to_current(self):
        d = di.detect(self.root, fake_git({"branch": (0, "trunk\n")}))
        self.assertEqual(d["default_branch"], "trunk")

    def test_detect_default_from_remote_head(self):
        d = di.detect(self.root, fake_git({"remote": (0, "https://github.com/o/n\n"), "branch": (0, "feat\n"),
                                           "ls-remote": (0, "ref: refs/heads/trunk\tHEAD\nabc\tHEAD\n")}))
        self.assertEqual(d["default_branch"], "trunk")

    def test_detect_prefers_main_over_current(self):
        d = di.detect(self.root, fake_git({"branch": (0, "feat\n"), "rev-parse": (0, "abc\n")}))
        self.assertEqual(d["default_branch"], "main")

    def test_detect_never_a_dante_branch(self):
        d = di.detect(self.root, fake_git({"branch": (0, "dante/init\n")}))
        self.assertEqual(d["default_branch"], "main")

    def test_detect_offline(self):
        d = di.detect(self.root, fake_git({"branch": (0, "main\n")}))
        self.assertIsNone(d["github_repo"])

    def test_detect_github_repo_ssh_and_https(self):
        for url in ("git@github.com:o/n.git", "https://github.com/o/n", "https://github.com/o/n.git",
                    "ssh://git@github.com/o/n.git"):
            d = di.detect(self.root, fake_git({"remote": (0, url + "\n"), "branch": (0, "main\n")}))
            self.assertEqual(d["github_repo"], "o/n", url)
        d = di.detect(self.root, fake_git({"remote": (0, "https://gitlab.com/o/n.git\n"), "branch": (0, "main\n")}))
        self.assertIsNone(d["github_repo"])

    def test_detect_suggests_dot_dante(self):
        self.assertEqual(di.detect(self.root, fake_git({}))["suggest_artifacts_dir"], "docs/dante")
        (self.root / "mkdocs.yml").write_text("site_name: x\n")
        self.assertEqual(di.detect(self.root, fake_git({}))["suggest_artifacts_dir"], ".dante")

    def test_detect_files(self):
        wf = self.root / ".github/workflows"
        wf.mkdir(parents=True)
        for n in ("ci.yml", "dante.yml", "lint.yaml"):
            (wf / n).write_text("x\n")
        (self.root / "renovate.json").write_text("{}\n")
        d = di.detect(self.root, fake_git({"rev-parse": (0, "abc\n"), "cat-file": (0, "")}))
        self.assertEqual(d["ci_workflows"], [".github/workflows/ci.yml", ".github/workflows/lint.yaml"])
        self.assertTrue(d["renovate"])
        self.assertTrue(d["installed"])
        self.assertFalse(d["setup_exists"])
        self.assertFalse(d["empty"])

    def test_detect_empty_repo(self):
        self.assertTrue(di.detect(self.root, fake_git({"branch": (0, "main\n")}))["empty"])


class Write(unittest.TestCase):
    def test_write_idempotent(self):
        root = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
        first = di.write(root, SHA1, "pre-v0.1.0", None, None)
        self.assertEqual(sorted(first["changed"]), sorted(
            [".github/workflows/dante.yml", ".github/actions/dante-setup/action.yml", ".github/dependabot.yml",
             "CLAUDE.md"]))
        self.assertEqual(first["dependabot"], "created")
        self.assertTrue(first["setup_created"])
        again = di.write(root, SHA1, "pre-v0.1.0", None, None)
        self.assertEqual(again["changed"], [])
        self.assertFalse(again["setup_created"])
        self.assertEqual(again["dependabot"], "present")
        self.assertEqual(di.write(root, SHA2, "pre-v0.1.0", None, None)["changed"], [".github/workflows/dante.yml"])

    def test_write_writes_nothing_on_error(self):
        root = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
        (root / "CLAUDE.md").write_text("<!-- dante:begin -->\nmine\n")
        with self.assertRaises(ValueError):
            di.write(root, SHA1, "pre-v0.1.0", None, None)
        self.assertFalse((root / ".github").exists())

    def test_write_cli_prints_json(self):
        root = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
        p = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/dante_init.py"), "write", "--sha", SHA1,
                            "--label", "pre-v0.1.0", "--artifacts-dir", ".dante"],
                           cwd=root, capture_output=True, text=True,
                           env={k: v for k, v in os.environ.items() if k != "GITHUB_ACTIONS"})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["dependabot"], "created")
        self.assertIn("artifacts_dir: .dante\n", (root / "CLAUDE.md").read_text())


class FakeGh:
    """Answers `gh api <path>` from {path: (status, data)}; anything else is a 404. Records every call."""
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def __call__(self, args):
        self.calls.append(list(args))
        status, data, *msg = self.answers.get(args[-1], (404, None))
        if status == 200:
            return 0, json.dumps(data), ""
        return 1, "", f"gh: {msg[0] if msg else 'error'} (HTTP {status})"


DR = "deniotokiari/dante-ai"


class Pin(unittest.TestCase):
    def test_pin_from_lightweight_tag(self):
        gh = FakeGh({f"repos/{DR}/git/ref/tags/v0.1.0": (200, {"object": {"type": "commit", "sha": SHA1}})})
        self.assertEqual(di.resolve_pin(gh, DR, "0.1.0", None), {"sha": SHA1, "label": "v0.1.0"})

    def test_pin_from_annotated_tag(self):
        gh = FakeGh({f"repos/{DR}/git/ref/tags/v0.1.0": (200, {"object": {"type": "tag", "sha": SHA2}}),
                     f"repos/{DR}/git/tags/{SHA2}": (200, {"object": {"type": "commit", "sha": SHA1}})})
        self.assertEqual(di.resolve_pin(gh, DR, "0.1.0", None), {"sha": SHA1, "label": "v0.1.0"})

    def test_pin_sha_given_label_pre(self):
        gh = FakeGh({})
        self.assertEqual(di.resolve_pin(gh, DR, "0.1.0", SHA2), {"sha": SHA2, "label": "pre-v0.1.0"})
        self.assertEqual(gh.calls, [])

    def test_pin_no_tag_raises(self):
        with self.assertRaisesRegex(LookupError, r"no release tag v0\.1\.0: pass --sha <commit>"):
            di.resolve_pin(FakeGh({}), DR, "0.1.0", None)

    def test_pin_bad_sha(self):
        for bad in ("abc", SHA1.upper()):
            with self.assertRaises(ValueError):
                di.resolve_pin(FakeGh({}), DR, "0.1.0", bad)

    def test_pin_bad_version(self):
        with self.assertRaises(ValueError):
            di.resolve_pin(FakeGh({}), DR, "0.1", None)


R, B = "o/n", "main"


def clean(**over):
    a = {f"repos/{R}/actions/permissions": (200, {"enabled": True, "allowed_actions": "all"}),
         f"repos/{R}/branches/{B}/protection": (200, {"required_pull_request_reviews":
                                                     {"required_approving_review_count": 1}}),
         f"repos/{R}/rules/branches/{B}": (200, []),
         f"repos/{R}": (200, {"delete_branch_on_merge": True}),
         f"repos/{R}/actions/secrets": (200, {"secrets": [{"name": "CLAUDE_CODE_OAUTH_TOKEN"}]})}
    a.update(over)
    return FakeGh(a)


def ids(gh, texts=()):
    return [w["id"] for w in di.run_checks(gh, R, B, list(texts))]


class Checks(unittest.TestCase):
    def test_checks_clean_repo_no_warnings(self):
        self.assertEqual(ids(clean()), [])

    def test_checks_actions_disabled(self):
        self.assertIn("actions-disabled", ids(clean(**{f"repos/{R}/actions/permissions": (200, {"enabled": False})})))

    def test_checks_local_only_actions(self):
        gh = clean(**{f"repos/{R}/actions/permissions": (200, {"enabled": True, "allowed_actions": "local_only"})})
        self.assertIn("actions-not-allowed", ids(gh))

    def test_checks_selected_actions_blocks_dante(self):
        sel = {f"repos/{R}/actions/permissions": (200, {"enabled": True, "allowed_actions": "selected"})}
        ok = clean(**sel, **{f"repos/{R}/actions/permissions/selected-actions":
                             (200, {"github_owned_allowed": True,
                                    "patterns_allowed": ["anthropics/*", "deniotokiari/dante-ai/*"]})})
        self.assertEqual(ids(ok), [])
        bad = clean(**sel, **{f"repos/{R}/actions/permissions/selected-actions":
                              (200, {"patterns_allowed": ["anthropics/claude-code-action@*"]})})
        w = di.run_checks(bad, R, B, [])
        self.assertEqual([x["id"] for x in w], ["actions-not-allowed"])
        self.assertIn("deniotokiari/dante-ai", w[0]["text"])

    def test_checks_selected_actions_tests_pinned_refs(self):
        sel = {f"repos/{R}/actions/permissions": (200, {"enabled": True, "allowed_actions": "selected"})}
        tag_only = clean(**sel, **{f"repos/{R}/actions/permissions/selected-actions": (200, {
            "github_owned_allowed": True, "patterns_allowed": ["anthropics/claude-code-action@v1", "deniotokiari/dante-ai/*"]})})
        w = di.run_checks(tag_only, R, B, [])
        self.assertEqual([x["id"] for x in w], ["actions-not-allowed"])
        self.assertIn("anthropics/claude-code-action", w[0]["text"])
        no_owned = clean(**sel, **{f"repos/{R}/actions/permissions/selected-actions": (200, {
            "github_owned_allowed": False, "patterns_allowed": ["anthropics/*", "deniotokiari/dante-ai/*"]})})
        w = di.run_checks(no_owned, R, B, [])
        self.assertIn("actions/checkout", w[0]["text"])

    def test_checks_no_approving_review(self):
        self.assertIn("no-approving-review", ids(clean(**{f"repos/{R}/branches/{B}/protection": (404, None)})))

    def test_checks_ruleset_review_count(self):
        gh = clean(**{f"repos/{R}/branches/{B}/protection": (404, None),
                      f"repos/{R}/rules/branches/{B}": (200, [{"type": "pull_request", "parameters":
                                                               {"required_approving_review_count": 0}}])})
        self.assertIn("no-approving-review", ids(gh))
        gh = clean(**{f"repos/{R}/branches/{B}/protection": (404, None),
                      f"repos/{R}/rules/branches/{B}": (200, [{"type": "pull_request", "parameters":
                                                               {"required_approving_review_count": 2}}])})
        self.assertNotIn("no-approving-review", ids(gh))

    def test_checks_signed_commits(self):
        self.assertIn("signed-commits", ids(clean(**{f"repos/{R}/rules/branches/{B}":
                                                     (200, [{"type": "required_signatures"}])})))
        prot = {"required_pull_request_reviews": {"required_approving_review_count": 1},
                "required_signatures": {"enabled": True}}
        self.assertIn("signed-commits", ids(clean(**{f"repos/{R}/branches/{B}/protection": (200, prot)})))

    def test_checks_merge_queue(self):
        self.assertIn("merge-queue", ids(clean(**{f"repos/{R}/rules/branches/{B}": (200, [{"type": "merge_queue"}])})))

    def test_checks_conversation_resolution(self):
        rules = [{"type": "pull_request", "parameters": {"required_approving_review_count": 1,
                                                         "required_review_thread_resolution": True}}]
        self.assertIn("conversation-resolution", ids(clean(**{f"repos/{R}/rules/branches/{B}": (200, rules)})))
        prot = {"required_pull_request_reviews": {"required_approving_review_count": 1},
                "required_conversation_resolution": {"enabled": True}}
        self.assertIn("conversation-resolution", ids(clean(**{f"repos/{R}/branches/{B}/protection": (200, prot)})))

    def test_checks_pr_title_check(self):
        self.assertIn("pr-title-check", ids(clean(), ["uses: amannn/action-semantic-pull-request@v5\n"]))
        self.assertEqual(ids(clean(), ["run: python -m unittest\n"]), [])

    def test_checks_delete_branch_off(self):
        self.assertIn("delete-branch-off", ids(clean(**{f"repos/{R}": (200, {"delete_branch_on_merge": False})})))

    def test_checks_no_secret(self):
        self.assertIn("no-secret", ids(clean(**{f"repos/{R}/actions/secrets": (200, {"secrets": [{"name": "X"}]})})))
        org = clean(**{f"repos/{R}/actions/secrets": (200, {"secrets": []}),
                       f"repos/{R}/actions/organization-secrets": (200, {"secrets": [{"name": "ANTHROPIC_API_KEY"}]})})
        self.assertNotIn("no-secret", ids(org))

    def test_checks_403_is_cannot_read(self):
        w = di.run_checks(clean(**{f"repos/{R}/actions/secrets": (403, None),
                                   f"repos/{R}/branches/{B}/protection": (403, None)}), R, B, [])
        got = [x["id"] for x in w]
        self.assertIn("cannot-read:secrets", got)
        self.assertIn("cannot-read:branch-protection", got)
        self.assertNotIn("no-secret", got)

    def test_checks_free_plan_private_repo_means_no_protection(self):
        up = (403, None, "Upgrade to GitHub Pro or make this repository public to enable this feature.")
        w = di.run_checks(clean(**{f"repos/{R}/branches/{B}/protection": up, f"repos/{R}/rules/branches/{B}": up}),
                          R, B, [])
        got = [x["id"] for x in w]
        self.assertEqual(got, ["no-approving-review"])
        self.assertIn("GitHub Pro", w[0]["text"])

    def test_checks_never_writes(self):
        gh = clean()
        di.run_checks(gh, R, B, [])
        self.assertTrue(gh.calls)
        for c in gh.calls:
            self.assertEqual(c[0], "api")
            self.assertFalse({"-X", "--method", "-f", "-F", "--field", "--raw-field", "--input"} & set(c), c)

    def test_checks_secret_value_never_requested(self):
        gh = clean()
        di.run_checks(gh, R, B, [])
        self.assertFalse([c for c in gh.calls if re.search(r"secrets/[A-Z_]", c[-1])])


class LocalOnly(unittest.TestCase):
    def test_refuses_under_github_actions(self):
        root = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
        for op in (["detect"], ["write", "--sha", SHA1, "--label", "x"]):
            p = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/dante_init.py"), *op], cwd=root,
                               capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "GITHUB_ACTIONS": "true"})
            self.assertEqual(p.returncode, 2, op)
            self.assertIn("locally", p.stderr)
        self.assertFalse((root / ".github").exists())

if __name__ == "__main__":
    unittest.main()


# --- auto-merge setup (design 5.8, 5.12) ------------------------------------------------------------

class GhCalls:
    """Answers `gh` from {(method, path): (status, data)}; GETs to unknown paths are 404s, writes succeed.
    Records (method, path, stdin, env) for every call."""
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def __call__(self, args, stdin=None, env=None):
        method = args[args.index("-X") + 1] if "-X" in args else "GET"
        path = next((a for a in args[1:] if a.startswith(("repos/", "user"))), " ".join(args))
        self.calls.append((method, path, stdin, env))
        status, data = self.answers.get((method, path), (404, None) if method == "GET" else (200, {}))
        if status == 200:
            return 0, json.dumps(data), ""
        return 1, "", f"gh: error (HTTP {status})"

    def writes(self):
        return [(m, p, json.loads(s) if s and s.startswith("{") else s) for m, p, s, _ in self.calls if m != "GET"]


class AutomergeCaller(unittest.TestCase):
    def test_automerge_uncomments_the_input(self):
        out = di.render_caller(CALLER, SHA1, "v0.3.0", None, automerge=True)
        self.assertIn('\n      automerge: "on"\n', out)
        self.assertNotIn('# automerge: "on"', out)
        self.assertNotIn('\n      automerge: "on"\n', di.render_caller(CALLER, SHA1, "v0.3.0", None))

    def test_automerge_on_an_existing_caller(self):
        old = di.render_caller(CALLER, SHA1, "v0.2.1", None)
        old = old.replace('# automerge_deny: ""', 'automerge_deny: "infra/**"')
        out = di.render_caller(CALLER, SHA2, "v0.3.0", old, automerge=True)
        self.assertEqual(out.count("automerge:"), 1)
        self.assertIn('\n      automerge: "on"\n', out)
        self.assertIn('automerge_deny: "infra/**"', out)
        self.assertEqual(di.render_caller(CALLER, SHA2, "v0.3.0", out, automerge=True), out)

    def test_automerge_off_keeps_an_existing_on(self):
        on = di.render_caller(CALLER, SHA1, "v0.3.0", None, automerge=True)
        self.assertIn('\n      automerge: "on"\n', di.render_caller(CALLER, SHA2, "v0.3.0", on))


class Codeowners(unittest.TestCase):
    def repo(self):
        root = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
        return root

    def test_created_when_none(self):
        root = self.repo()
        res = di.write(root, SHA1, "v0.3.0", None, None, automerge=True, codeowner="alice")
        self.assertEqual(res["codeowners"], "created")
        self.assertIn(".github/CODEOWNERS", res["changed"])
        text = (root / ".github/CODEOWNERS").read_text()
        for line in ("/.github/ @alice", "**/CODEOWNERS @alice", "/.claude/ @alice", "**/CLAUDE.md @alice"):
            self.assertIn(line + "\n", text)
        self.assertEqual(di.write(root, SHA1, "v0.3.0", None, None, automerge=True, codeowner="alice")["changed"], [])

    def test_existing_file_left_alone(self):
        for rel in ("CODEOWNERS", "docs/CODEOWNERS", ".github/CODEOWNERS"):
            root = self.repo()
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text("* @team\n")
            res = di.write(root, SHA1, "v0.3.0", None, None, automerge=True, codeowner="alice")
            self.assertEqual(res["codeowners"], f"existing:{rel}")
            self.assertEqual((root / rel).read_text(), "* @team\n")
            self.assertNotIn("CODEOWNERS", " ".join(res["changed"]))

    def test_without_automerge_no_codeowners(self):
        root = self.repo()
        res = di.write(root, SHA1, "v0.3.0", None, None)
        self.assertEqual(res["codeowners"], "skipped")
        self.assertFalse((root / ".github/CODEOWNERS").exists())

    def test_bad_login_refused(self):
        with self.assertRaises(ValueError):
            di.write(self.repo(), SHA1, "v0.3.0", None, None, automerge=True, codeowner="a b\n* @x")
        with self.assertRaises(ValueError):
            di.write(self.repo(), SHA1, "v0.3.0", None, None, automerge=True)


def settings(over=None):
    a = {("GET", f"repos/{R}"): (200, {"allow_auto_merge": False, "private": False,
                                       "permissions": {"admin": True}}),
         ("GET", f"repos/{R}/rules/branches/{B}"): (200, []),
         ("GET", f"repos/{R}/rulesets"): (200, []),
         ("GET", f"repos/{R}/commits/{B}/check-runs?per_page=100"):
             (200, {"check_runs": [{"name": "test"}, {"name": "lint"}, {"name": "test"},
                                   {"name": "dante / resolve"}]})}
    a.update(over or {})
    return GhCalls(a)


class AutomergeSettings(unittest.TestCase):
    def test_plan_asks_for_a_check(self):
        gh = settings()
        plan = di.automerge_settings(gh, R, B, [], apply=False)
        self.assertEqual(plan["needs"], "checks")
        self.assertEqual(plan["candidates"], ["lint", "test"])
        self.assertIsNone(plan["blocked"])
        self.assertEqual(gh.writes(), [])

    def test_plan_then_apply(self):
        plan = di.automerge_settings(settings(), R, B, ["test"], apply=False)
        self.assertEqual((plan["needs"], plan["allow_auto_merge"], plan["ruleset"]), (None, "needed", "needed"))
        gh = settings()
        done = di.automerge_settings(gh, R, B, ["test"], apply=True)
        self.assertEqual((done["allow_auto_merge"], done["ruleset"]), ("set", "created"))
        (m1, p1, b1), (m2, p2, b2) = gh.writes()
        self.assertEqual((m1, p1, b1), ("PATCH", f"repos/{R}", {"allow_auto_merge": True}))
        self.assertEqual((m2, p2), ("POST", f"repos/{R}/rulesets"))
        self.assertEqual(b2["name"], di.RULESET_NAME)
        self.assertEqual(b2["conditions"]["ref_name"]["include"], ["~DEFAULT_BRANCH"])
        rules = {r["type"]: r["parameters"] for r in b2["rules"]}
        self.assertEqual(rules["required_status_checks"]["required_status_checks"], [{"context": "test"}])
        self.assertTrue(rules["pull_request"]["require_code_owner_review"])
        self.assertEqual(rules["pull_request"]["required_approving_review_count"], 0)

    def test_nothing_to_do(self):
        gh = settings({("GET", f"repos/{R}"): (200, {"allow_auto_merge": True, "permissions": {"admin": True}}),
                         ("GET", f"repos/{R}/rules/branches/{B}"): (200, [
                             {"type": "required_status_checks", "parameters": {
                                 "required_status_checks": [{"context": "ci"}]}},
                             {"type": "pull_request", "parameters": {"require_code_owner_review": True,
                                                                     "required_approving_review_count": 1}}])})
        done = di.automerge_settings(gh, R, B, [], apply=True)
        self.assertEqual((done["allow_auto_merge"], done["ruleset"], done["needs"]), ("on", "present", None))
        self.assertEqual(done["required_checks"], ["ci"])
        self.assertEqual(gh.writes(), [])

    def test_only_the_missing_rule_is_added(self):
        gh = settings({("GET", f"repos/{R}/rules/branches/{B}"): (200, [
            {"type": "required_status_checks", "parameters": {"required_status_checks": [{"context": "ci"}]}}])})
        di.automerge_settings(gh, R, B, [], apply=True)
        body = [b for m, p, b in gh.writes() if p.endswith("/rulesets")][0]
        self.assertEqual([r["type"] for r in body["rules"]], ["pull_request"])

    def test_blocked(self):
        cases = {
            "admin": {("GET", f"repos/{R}"): (200, {"allow_auto_merge": False, "permissions": {"push": True}})},
            "paid plan": {("GET", f"repos/{R}/rules/branches/{B}"): (402, None)},
            "merge queue": {("GET", f"repos/{R}/rules/branches/{B}"): (200, [{"type": "merge_queue"}])},
            "no CI check": {("GET", f"repos/{R}/commits/{B}/check-runs?per_page=100"): (200, {"check_runs": []})},
            "exists": {("GET", f"repos/{R}/rulesets"): (200, [{"name": di.RULESET_NAME, "id": 5}])},
        }
        for word, over in cases.items():
            gh = settings(over)
            res = di.automerge_settings(gh, R, B, [], apply=True)
            self.assertIn(word, res["blocked"] or "", word)
            self.assertEqual(gh.writes(), [], word)

    def test_candidates_from_merged_prs_when_ci_runs_only_on_prs(self):
        gh = settings({("GET", f"repos/{R}/commits/{B}/check-runs?per_page=100"): (200, {"check_runs": []}),
                       ("GET", f"repos/{R}/pulls?state=closed&base={B}&sort=updated&direction=desc&per_page=10"):
                           (200, [{"merged_at": None, "head": {"sha": "a" * 40}},
                                  {"merged_at": "2026-12-27T09:39:35Z", "head": {"sha": "b" * 40}}]),
                       ("GET", f"repos/{R}/commits/{'b' * 40}/check-runs?per_page=100"):
                           (200, {"check_runs": [{"name": "test"}, {"name": "dante / gate"}]})})
        plan = di.automerge_settings(gh, R, B, [], apply=False)
        self.assertEqual((plan["needs"], plan["candidates"]), ("checks", ["test"]))
        self.assertFalse([c for c in gh.calls if c[1].endswith(f"{'a' * 40}/check-runs?per_page=100")],
                         "a closed, unmerged PR's checks don't count")

    def test_unknown_check_refused(self):
        with self.assertRaisesRegex(ValueError, "not a check"):
            di.automerge_settings(settings(), R, B, ["tset"], apply=False)

    def test_settings_402_from_real_gh_text(self):
        gh = settings({("GET", f"repos/{R}/rules/branches/{B}"): (403, None)})
        self.assertIn("could not read", di.automerge_settings(gh, R, B, ["test"], apply=True)["blocked"])


TOKEN = "github_pat_" + "A1b2" * 10


def token_gh(over=None):
    a = {("GET", "user"): (200, {"login": "alice", "type": "User"}),
         ("GET", f"repos/{R}/pulls?per_page=1"): (200, []),
         ("GET", f"repos/{R}/collaborators/alice/permission"): (200, {"permission": "write"}),
         ("GET", f"secret set DANTE_MERGE_TOKEN --repo {R}"): (200, {})}
    a.update(over or {})
    return GhCalls(a)


class MergeToken(unittest.TestCase):
    def test_sets_the_secret_on_stdin(self):
        gh = token_gh()
        self.assertEqual(di.merge_token(gh, R, TOKEN + "\n"), {"set": True, "owner": "alice", "kind": "fine-grained"})
        user, pulls = gh.calls[0], gh.calls[1]
        self.assertEqual(user[3]["GH_TOKEN"], TOKEN)
        self.assertEqual(pulls[3]["GH_TOKEN"], TOKEN)
        perm = [c for c in gh.calls if c[1].endswith("/permission")][0]
        self.assertIsNone(perm[3], "the writer check uses the person's own gh login")
        secret = gh.calls[-1]
        self.assertEqual(secret[1], f"secret set DANTE_MERGE_TOKEN --repo {R}")
        self.assertEqual(secret[2], TOKEN)
        for m, p, s, e in gh.calls:
            self.assertNotIn(TOKEN, p)

    def test_refusals_never_store_or_echo_the_token(self):
        cases = {
            "empty": ("  \n", {}),
            "a bot": (TOKEN, {("GET", "user"): (200, {"login": "ci[bot]", "type": "Bot"})}),
            "rejected": (TOKEN, {("GET", "user"): (401, None)}),
            "can't read": (TOKEN, {("GET", f"repos/{R}/pulls?per_page=1"): (404, None)}),
            "write access": (TOKEN, {("GET", f"repos/{R}/collaborators/alice/permission"):
                                     (200, {"permission": "read"})}),
            "not a GitHub token": ("hunter2", {}),
        }
        for word, (value, over) in cases.items():
            gh = token_gh(over)
            with self.assertRaises(ValueError) as cm:
                di.merge_token(gh, R, value)
            self.assertIn(word, str(cm.exception), word)
            self.assertNotIn(TOKEN, str(cm.exception))
            self.assertFalse([c for c in gh.calls if c[1].startswith("secret")], word)

    def test_classic_token_kind(self):
        self.assertEqual(di.merge_token(token_gh(), R, "ghp_" + "x" * 36)["kind"], "classic")

    def test_cli_reads_file_or_env_and_prints_no_token(self):
        from unittest import mock
        d = Path(tempfile.mkdtemp())
        f = d / "tok.txt"
        f.write_text(TOKEN + "\n")
        env = {k: v for k, v in os.environ.items() if k != "GITHUB_ACTIONS"}
        for argv, extra in ((["--file", str(f), "--delete-file"], {}), (["--env", "MY_TOK"], {"MY_TOK": TOKEN})):
            gh = token_gh()
            with mock.patch.dict(os.environ, {**env, **extra}, clear=True), \
                    mock.patch.object(di, "_gh_run", gh), \
                    mock.patch("sys.stdout", new_callable=__import__("io").StringIO) as out:
                rc = di.main(["merge-token", "--repo", R, *argv])
            self.assertEqual(rc, 0)
            self.assertNotIn(TOKEN, out.getvalue())
            self.assertEqual(json.loads(out.getvalue())["owner"], "alice")
        self.assertFalse(f.exists(), "--delete-file removes the file once the secret is set")


STITCH = "AQ.fake-stitch-key_for_tests_0123456789"


class StitchKey(unittest.TestCase):
    def gh(self):
        return GhCalls({("GET", f"secret set STITCH_API_KEY --repo {R}"): (200, {})})

    def test_checks_then_sets_the_secret_on_stdin(self):
        gh, seen = self.gh(), []
        res = di.stitch_key(gh, R, STITCH + "\n", check=lambda k: seen.append(k) or (200, False))
        self.assertEqual((res, seen), ({"set": True, "secret": "STITCH_API_KEY"}, [STITCH]))
        self.assertEqual(gh.calls[-1][:3], ("GET", f"secret set STITCH_API_KEY --repo {R}", STITCH))

    def test_refusals_never_store_or_echo_the_key(self):
        for value, check, word in (("  ", None, "empty"), ("short", None, "look like"),
                                   (STITCH, lambda k: (401, True), "rejected"),
                                   (STITCH, lambda k: (200, True), "rejected")):
            gh = self.gh()
            with self.assertRaises(ValueError) as cm:
                di.stitch_key(gh, R, value, check=check or (lambda k: (200, False)))
            self.assertIn(word, str(cm.exception))
            self.assertNotIn(STITCH, str(cm.exception))
            self.assertEqual(gh.calls, [])

    def test_unreachable_is_lookup_error(self):
        def down(k):
            raise OSError("no network " + k)
        with self.assertRaises(LookupError) as cm:
            di.stitch_key(self.gh(), R, STITCH, check=down)
        self.assertNotIn(STITCH, str(cm.exception))

    def test_block_stitch_on_written_and_kept(self):
        out = di.merge_claude_md("# P\n", BLOCK, "docs/dante", "", stitch=True)
        self.assertIn("\nstitch: on\n<!-- dante:end -->", out)
        self.assertEqual(di.merge_claude_md(out, BLOCK, "docs/dante", ""), out)
        off = out.replace("stitch: on", "stitch: off")
        self.assertIn("\nstitch: on\n", di.merge_claude_md(off, BLOCK, "docs/dante", "", stitch=True))
        self.assertNotIn("stitch:", di.merge_claude_md("# P\n", BLOCK, "docs/dante", ""))
