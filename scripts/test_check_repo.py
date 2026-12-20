"""Tests for check_repo.py. Run: python3 -I -m unittest discover -s scripts -p 'test_*.py'"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_repo import check, main, parse_frontmatter  # noqa: E402

BASE = {
    ".claude-plugin/plugin.json": json.dumps({"name": "dante", "version": "0.1.0"}),
    ".claude-plugin/marketplace.json": json.dumps(
        {"name": "dante-ai", "owner": {"name": "x"}, "plugins": [{"name": "dante", "source": "./"}]}),
    "skills/x/SKILL.md": "---\nname: x\ndescription: Use only in dante runs.\n---\nbody\n",
    "agents/dev.md": "---\nname: dev\ndescription: d\ntools: Read, Bash\nmodel: inherit\nskills: x\n---\nbody\n",
    "commands/run.md": "---\ndescription: run\n---\nbody\n",
}


def make_repo(files):
    root = Path(tempfile.mkdtemp())
    for rel, text in {**BASE, **files}.items():
        if text is None:
            continue
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return root


def kinds(findings):
    return [k for k, _, _ in findings]


AGENT = "---\nname: dev\ndescription: d\ntools: {tools}\nmodel: inherit\nskills: {skills}\n---\n"


class CheckRepoTest(unittest.TestCase):
    def test_valid_repo_has_no_findings(self):
        self.assertEqual(check(make_repo({}), None), [])

    def test_bad_json(self):
        f = check(make_repo({".claude-plugin/plugin.json": "{"}), None)
        self.assertIn(("BAD_JSON", ".claude-plugin/plugin.json"), [(k, p) for k, p, _ in f])

    def test_marketplace_plugin_name_mismatch(self):
        mk = json.dumps({"name": "dante-ai", "owner": {"name": "x"}, "plugins": [{"name": "other", "source": "./"}]})
        self.assertIn("NAME_MISMATCH", kinds(check(make_repo({".claude-plugin/marketplace.json": mk}), None)))

    def test_skill_without_description(self):
        f = check(make_repo({"skills/x/SKILL.md": "---\nname: x\n---\n"}), None)
        self.assertEqual(kinds(f), ["MISSING_FIELD"])

    def test_skill_name_not_dir(self):
        f = check(make_repo({"skills/x/SKILL.md": "---\nname: y\ndescription: d\n---\n"}), None)
        self.assertIn("NAME_NOT_DIR", kinds(f))

    def test_agent_missing_tools_or_model(self):
        f = check(make_repo({"agents/dev.md": "---\nname: dev\ndescription: d\n---\n"}), None)
        self.assertEqual(kinds(f), ["MISSING_FIELD", "MISSING_FIELD"])

    def test_agent_unknown_skill(self):
        f = check(make_repo({"agents/dev.md": AGENT.format(tools="Read", skills="nope")}), None)
        self.assertEqual(kinds(f), ["UNKNOWN_SKILL"])

    def test_agent_skill_with_plugin_prefix_ok(self):
        f = check(make_repo({"agents/dev.md": AGENT.format(tools="Read", skills="dante:x")}), None)
        self.assertEqual(f, [])

    def test_agent_skill_with_wrong_prefix(self):
        f = check(make_repo({"agents/dev.md": AGENT.format(tools="Read", skills="other:x")}), None)
        self.assertEqual(kinds(f), ["UNKNOWN_SKILL"])

    def test_agent_inline_skill_list(self):
        f = check(make_repo({"agents/dev.md": AGENT.format(tools="Read", skills="[x, dante:x]")}), None)
        self.assertEqual(f, [])

    def test_mcp_tool_outside_uiux(self):
        bad = AGENT.format(tools="Read, mcp__stitch__gen", skills="x")
        self.assertEqual(kinds(check(make_repo({"agents/dev.md": bad}), None)), ["MCP_TOOL"])
        ok = bad.replace("name: dev", "name: uiux")
        self.assertEqual(check(make_repo({"agents/dev.md": None, "agents/uiux.md": ok}), None), [])

    def test_agent_name_not_file(self):
        f = check(make_repo({"agents/dev.md": AGENT.format(tools="Read", skills="x").replace("name: dev", "name: qa")}), None)
        self.assertEqual(kinds(f), ["NAME_NOT_DIR"])

    def test_command_without_description(self):
        f = check(make_repo({"commands/run.md": "---\nargument-hint: x\n---\n"}), None)
        self.assertEqual(kinds(f), ["MISSING_FIELD"])

    def test_no_frontmatter(self):
        self.assertEqual(kinds(check(make_repo({"agents/dev.md": "plain text\n"}), None)), ["NO_FRONTMATTER"])

    def test_tag_version_mismatch(self):
        pinned = json.dumps({"name": "dante-ai", "owner": {"name": "x"}, "plugins": [
            {"name": "dante", "source": {"source": "url", "url": "u", "ref": "v0.2.0"}}]})
        f = check(make_repo({".claude-plugin/marketplace.json": pinned}), "v0.2.0")
        self.assertEqual(kinds(f), ["VERSION_TAG"])

    def test_tag_requires_marketplace_pin(self):
        self.assertEqual(kinds(check(make_repo({}), "v0.1.0")), ["PIN_TAG"])
        pinned = json.dumps({"name": "dante-ai", "owner": {"name": "x"}, "plugins": [
            {"name": "dante", "source": {"source": "url", "url": "u", "ref": "v0.1.0"}}]})
        self.assertEqual(check(make_repo({".claude-plugin/marketplace.json": pinned}), "v0.1.0"), [])

    def test_missing_dirs_are_fine(self):
        f = check(make_repo({"skills/x/SKILL.md": None, "agents/dev.md": None, "commands/run.md": None}), None)
        self.assertEqual(f, [])

    def test_parse_frontmatter(self):
        self.assertEqual(parse_frontmatter("---\na: b\nl: [x, y]\n---\n"), {"a": "b", "l": ["x", "y"]})
        self.assertIsNone(parse_frontmatter("no header"))
        self.assertIsNone(parse_frontmatter("---\na: b\n"))

    def test_main_exit_codes(self):
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(main(["--root", str(make_repo({}))]), 0)
            self.assertEqual(main(["--root", str(make_repo({"agents/dev.md": "x"}))]), 1)
        self.assertIn("NO_FRONTMATTER", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
