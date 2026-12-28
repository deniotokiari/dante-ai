"""Tests for check_repo.py. Run: python3 -I -m unittest discover -s scripts -p 'test_*.py'"""
import contextlib
import io
import os
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_repo import check, main, parse_frontmatter  # noqa: E402

RESULT = ("Your final message must end with this block.\n\n```dante-result\nresult: done\n```\n\n"
          "If you hand back through a tool, its message is that block, never a placeholder.\n")
BASE = {
    ".claude-plugin/plugin.json": json.dumps({"name": "dante", "version": "0.1.0"}),
    ".claude-plugin/marketplace.json": json.dumps({"name": "dante-ai", "owner": {"name": "x"}, "plugins": [
        {"name": "dante", "source": {"source": "github", "repo": "o/dante-ai", "ref": "v0.1.0"}}]}),
    "CHANGELOG.md": "# Changelog\n\n## [Unreleased]\n\n## [0.1.0] - 2026-12-24\n",
    "skills/x/SKILL.md": "---\nname: x\ndescription: Use only in dante runs.\n---\nbody\n",
    "agents/dev.md": "---\nname: dev\ndescription: d\ntools: Read, Bash\nmodel: inherit\nskills: x\n---\n" + RESULT,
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


EMPTY_CONTRACT = json.dumps({"caller_version": 1, "released_caller_version": 1, "inputs": {}, "secrets": {}})


def kinds(findings):
    return [k for k, _, _ in findings]


AGENT = "---\nname: dev\ndescription: d\ntools: {tools}\nmodel: inherit\nskills: {skills}\n---\n" + RESULT.replace("{", "{{").replace("}", "}}")


class CheckRepoTest(unittest.TestCase):
    def test_valid_repo_has_no_findings(self):
        self.assertEqual(check(make_repo({}), None), [])

    def test_skill_references(self):
        skill = "---\nname: x\ndescription: d\n---\n| file | when |\n|---|---|\n| `a.md` | always |\n"
        ok = {"skills/x/SKILL.md": skill, "skills/x/references/a.md": "run <plugin>/x.py\n"}
        self.assertEqual(check(make_repo(ok), None), [])
        for bad in ({"skills/x/references/b.md": "x\n"}, {"skills/x/SKILL.md": skill + "| `gone.md` | never |\n"},
                    {"skills/x/references/a.md": "run ${CLAUDE_PLUGIN_ROOT}/x.py\n"}):
            self.assertEqual(kinds(check(make_repo({**ok, **bad}), None)), ["SKILL_REFERENCE"], bad)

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
        f = check(make_repo({"agents/dev.md": "---\nname: dev\ndescription: d\n---\n" + RESULT}), None)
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

    def test_agent_without_result_block(self):
        bad = AGENT.format(tools="Read", skills="x").replace("```dante-result", "```text")
        self.assertEqual(kinds(check(make_repo({"agents/dev.md": bad}), None)), ["AGENT_RESULT"])

    def test_agent_without_handback_rule(self):
        bad = AGENT.format(tools="Read", skills="x").replace("never a placeholder", "if you like")
        self.assertEqual(kinds(check(make_repo({"agents/dev.md": bad}), None)), ["AGENT_RESULT"])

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
        self.assertEqual(kinds(f), ["PIN_VERSION", "VERSION_TAG"])

    def test_tag_requires_marketplace_pin(self):
        local = json.dumps({"name": "dante-ai", "owner": {"name": "x"}, "plugins": [{"name": "dante", "source": "./"}]})
        self.assertEqual(kinds(check(make_repo({".claude-plugin/marketplace.json": local}), "v0.1.0")),
                         ["PIN_VERSION", "PIN_TAG"])
        pinned = json.dumps({"name": "dante-ai", "owner": {"name": "x"}, "plugins": [
            {"name": "dante", "source": {"source": "url", "url": "u", "ref": "v0.1.0"}}]})
        self.assertEqual(check(make_repo({".claude-plugin/marketplace.json": pinned}), "v0.1.0"), [])

    def test_pin_version_mismatch(self):
        f = check(make_repo({".claude-plugin/plugin.json": json.dumps({"name": "dante", "version": "0.2.0"}),
                             "CHANGELOG.md": "## [0.2.0] - 2026-12-24\n"}), None)
        self.assertEqual(kinds(f), ["PIN_VERSION"])

    def test_changelog_missing_section(self):
        f = check(make_repo({"CHANGELOG.md": "# Changelog\n\n## [Unreleased]\n\n## [0.0.9] - 2026-12-01\n"}), None)
        self.assertEqual(kinds(f), ["CHANGELOG_VERSION"])

    def test_changelog_absent(self):
        self.assertEqual(kinds(check(make_repo({"CHANGELOG.md": None}), None)), ["CHANGELOG_VERSION"])

    def test_changelog_prefix_is_not_a_match(self):
        f = check(make_repo({"CHANGELOG.md": "## [0.1.0-rc.1] - 2026-12-01\n## [0.1.01]\n"}), None)
        self.assertEqual(kinds(f), ["CHANGELOG_VERSION"])

    def test_version_pair_ok(self):
        pinned = json.dumps({"name": "dante-ai", "owner": {"name": "x"}, "plugins": [
            {"name": "dante", "source": {"source": "github", "repo": "o/d", "ref": "v0.2.0"}}]})
        f = check(make_repo({".claude-plugin/plugin.json": json.dumps({"name": "dante", "version": "0.2.0"}),
                             ".claude-plugin/marketplace.json": pinned,
                             "CHANGELOG.md": "## [0.2.0] - 2026-12-24\n"}), None)
        self.assertEqual(f, [])

    def test_missing_dirs_are_fine(self):
        f = check(make_repo({"skills/x/SKILL.md": None, "agents/dev.md": None, "commands/run.md": None}), None)
        self.assertEqual(f, [])

    def test_parse_frontmatter(self):
        self.assertEqual(parse_frontmatter("---\na: b\nl: [x, y]\n---\n"), {"a": "b", "l": ["x", "y"]})
        self.assertIsNone(parse_frontmatter("no header"))
        self.assertIsNone(parse_frontmatter("---\na: b\n"))

    def test_main_exit_codes(self):
        # On a tag, ci.yml sets GITHUB_REF=refs/tags/…, which main() reads; these fixtures are not pinned to it.
        with mock.patch.dict(os.environ, {"GITHUB_REF": "refs/heads/main"}), \
                contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(main(["--root", str(make_repo({}))]), 0)
            self.assertEqual(main(["--root", str(make_repo({"agents/dev.md": "x"}))]), 1)
        self.assertIn("NO_FRONTMATTER", buf.getvalue())

    # Step 2: eval cases, fixtures, hardening.
    CASE = ("---\nfixture: f\nmax_turns: 5\n---\n# c\n\n```steps\n/dante:run \"x\"\n```\n\n"
            "```checks\nok :: true\n```\n")

    def test_case_valid(self):
        self.assertEqual(check(make_repo({"evals/cases/a.md": self.CASE, "evals/fixtures/f/x": "1"}), None), [])

    def test_case_missing_blocks(self):
        bad = self.CASE.split("```checks")[0]
        f = check(make_repo({"evals/cases/a.md": bad, "evals/fixtures/f/x": "1"}), None)
        self.assertEqual(kinds(f), ["BAD_CASE"])

    def test_case_bad_check_line(self):
        bad = self.CASE.replace("ok :: true", "ok true")
        f = check(make_repo({"evals/cases/a.md": bad, "evals/fixtures/f/x": "1"}), None)
        self.assertEqual(kinds(f), ["BAD_CASE"])

    def test_case_missing_frontmatter_key(self):
        bad = self.CASE.replace("max_turns: 5\n", "")
        f = check(make_repo({"evals/cases/a.md": bad, "evals/fixtures/f/x": "1"}), None)
        self.assertEqual(kinds(f), ["BAD_CASE"])

    def test_case_unknown_fixture(self):
        self.assertEqual(kinds(check(make_repo({"evals/cases/a.md": self.CASE}), None)), ["NO_FIXTURE"])

    def test_fixture_bare_claude_md(self):
        base = {"evals/cases/a.md": self.CASE, "evals/fixtures/f/x": "1"}
        self.assertEqual(kinds(check(make_repo({**base, "evals/fixtures/f/CLAUDE.md": "x"}), None)), ["FIXTURE_CONFIG"])
        self.assertEqual(kinds(check(make_repo({**base, "evals/fixtures/f/.claude/s.json": "{}"}), None)), ["FIXTURE_CONFIG"])
        self.assertEqual(check(make_repo({**base, "evals/fixtures/f/CLAUDE.md.fixture": "x"}), None), [])

    def test_plugins_not_list(self):
        mk = json.dumps({"name": "dante-ai", "owner": {"name": "x"}, "plugins": {}})
        self.assertEqual(kinds(check(make_repo({".claude-plugin/marketplace.json": mk}), None)), ["BAD_JSON"])
        mk2 = json.dumps({"name": "dante-ai", "owner": {"name": "x"}, "plugins": ["dante"]})
        self.assertEqual(kinds(check(make_repo({".claude-plugin/marketplace.json": mk2}), None)), ["BAD_JSON"])

    def test_bom_frontmatter(self):
        f = check(make_repo({"skills/x/SKILL.md": "\ufeff---\nname: x\ndescription: d\n---\n"}), None)
        self.assertEqual(f, [])

    def test_block_list_skills(self):
        ok = "---\nname: dev\ndescription: d\ntools: Read\nmodel: inherit\nskills:\n  - x\n---\n" + RESULT
        self.assertEqual(check(make_repo({"agents/dev.md": ok}), None), [])
        bad = ok.replace("  - x", "  - nope")
        self.assertEqual(kinds(check(make_repo({"agents/dev.md": bad}), None)), ["UNKNOWN_SKILL"])

    RUN_YML = "on:\n  workflow_call:\nenv:\n  CALLER_VERSION: 1\njobs: {}\n"
    USES = "    uses: o/dante-ai/.github/workflows/dante-run.yml@__DANTE_SHA__ # __DANTE_VERSION__\n"
    TEMPLATE = "jobs:\n  dante:\n" + USES + "    with:\n      caller_version: 1\n"

    def tpl(self, template, run=None):
        return check(make_repo({".github/workflows/dante-run.yml": run or self.RUN_YML,
                                "templates/workflows/dante.yml": template,
                                "scripts/caller_contract.json": EMPTY_CONTRACT}), None)

    def test_template_valid(self):
        self.assertEqual(self.tpl(self.TEMPLATE), [])

    def test_template_missing_placeholder(self):
        self.assertEqual(kinds(self.tpl(self.TEMPLATE.replace(" # __DANTE_VERSION__", ""))), ["BAD_TEMPLATE"])
        self.assertEqual(kinds(self.tpl(self.TEMPLATE.replace("__DANTE_SHA__", "abc"))), ["BAD_TEMPLATE"])
        self.assertEqual(kinds(self.tpl(self.TEMPLATE + self.USES)), ["BAD_TEMPLATE"])

    def test_template_caller_version_mismatch(self):
        self.assertEqual(kinds(self.tpl(self.TEMPLATE.replace("caller_version: 1", "caller_version: 2"))),
                         ["BAD_TEMPLATE"])
        self.assertEqual(kinds(self.tpl(self.TEMPLATE, self.RUN_YML.replace("CALLER_VERSION: 1\n", ""))),
                         ["BAD_TEMPLATE"])

    def test_template_version_with_comments(self):
        run = self.RUN_YML.replace("CALLER_VERSION: 1", "CALLER_VERSION: 1 # bump when the caller changes")
        self.assertEqual(self.tpl(self.TEMPLATE.replace("caller_version: 1", "caller_version: 1 # v"), run), [])

    def test_template_absent_ok(self):
        self.assertEqual(check(make_repo({".github/workflows/dante-run.yml": self.RUN_YML}), None), [])


    SETUP = "name: dante-setup\nruns:\n  using: composite\n  steps:\n    - shell: bash\n      run: \"true\"\n"
    DEPENDABOT = ("version: 2\nupdates:\n  - package-ecosystem: github-actions\n    directory: /\n"
                  "    allow:\n      - dependency-name: \"o/dante-ai/*\"\n")
    BLOCK = "<!-- dante:begin -->\n## dante\nartifacts_dir: {artifacts_dir}\nprompt_paths: {prompt_paths}\n<!-- dante:end -->\n"

    def inst(self, **over):
        files = {".github/workflows/dante-run.yml": self.RUN_YML, "templates/workflows/dante.yml": self.TEMPLATE,
                 "templates/actions/dante-setup/action.yml": self.SETUP,
                 "templates/dependabot.yml": self.DEPENDABOT, "templates/claude-md-block.md": self.BLOCK,
                 "scripts/caller_contract.json": EMPTY_CONTRACT}
        files.update(over)
        return check(make_repo(files), None)

    def test_install_templates_ok(self):
        self.assertEqual(self.inst(), [])

    def test_install_template_missing(self):
        f = self.inst(**{"templates/dependabot.yml": None})
        self.assertEqual(kinds(f), ["BAD_INSTALL_TEMPLATE"])
        self.assertEqual(f[0][1], "templates/dependabot.yml")

    def test_setup_template_not_composite(self):
        bad = self.SETUP.replace("using: composite", "using: node20")
        self.assertEqual(kinds(self.inst(**{"templates/actions/dante-setup/action.yml": bad})), ["BAD_INSTALL_TEMPLATE"])

    def test_dependabot_template_repo_mismatch(self):
        bad = self.DEPENDABOT.replace("o/dante-ai", "other/dante-ai")
        self.assertEqual(kinds(self.inst(**{"templates/dependabot.yml": bad})), ["BAD_INSTALL_TEMPLATE"])

    def test_dependabot_template_bare_repo_name(self):
        # Dependabot names the caller's dependency o/dante-ai/.github/workflows/dante-run.yml: a bare repo name
        # matches nothing (sandbox, 2026-12-25), so the template must use the o/dante-ai/* pattern.
        bare = self.DEPENDABOT.replace('"o/dante-ai/*"', "o/dante-ai")
        self.assertEqual(kinds(self.inst(**{"templates/dependabot.yml": bare})), ["BAD_INSTALL_TEMPLATE"])

    def test_block_template_markers(self):
        for bad in (self.BLOCK.replace("<!-- dante:end -->\n", ""), self.BLOCK + "<!-- dante:begin -->\n",
                    self.BLOCK.replace("artifacts_dir: {artifacts_dir}", "artifacts_dir: docs/dante")):
            self.assertEqual(kinds(self.inst(**{"templates/claude-md-block.md": bad})), ["BAD_INSTALL_TEMPLATE"])



class Contract(unittest.TestCase):
    """Design 5.11 Contract checks (gap C5): job permissions within the caller's, a recorded contract per
    caller_version, and the Upgrade note that marks a bump."""
    RUN = """on:
  workflow_call:
    inputs:
      caller_version:
        description: Version of the caller template.
        type: number
        required: true
      max_turns:
        type: number
        default: 150
    secrets:
      TOKEN:
        required: false

env:
  CALLER_VERSION: 1 # bump only when the caller changes

permissions: {}

jobs:
  resolve:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      pull-requests: read # comment
    steps:
      - run: |
          permissions:
            actions: write
  run:
    needs: resolve
    permissions:
      contents: write
      issues: write
  noop:
    permissions: {}
"""
    TEMPLATE = """on:
  issues:
    types: [labeled]

permissions:
  contents: write
  issues: write
  pull-requests: write

jobs:
  dante:
    uses: o/dante-ai/.github/workflows/dante-run.yml@__DANTE_SHA__ # __DANTE_VERSION__
    with:
      caller_version: 1
"""
    CONTRACT = {"caller_version": 1, "released_caller_version": 1,
                "inputs": {"caller_version": {"type": "number", "required": True},
                           "max_turns": {"type": "number", "required": False}},
                "secrets": {"TOKEN": {"required": False}}}

    def run_check(self, run=None, template=None, contract=None, changelog=None):
        files = {".github/workflows/dante-run.yml": run or self.RUN, "templates/workflows/dante.yml": template or self.TEMPLATE,
                 "scripts/caller_contract.json": json.dumps(self.CONTRACT if contract is None else contract)
                 if contract != "missing" else None}
        if changelog is not None:
            files["CHANGELOG.md"] = changelog
        return check(make_repo(files), None)

    def contract(self, **over):
        c = json.loads(json.dumps(self.CONTRACT))
        c.update(over)
        return c

    def test_contract_ok(self):
        self.assertEqual(self.run_check(), [])

    def test_job_permission_not_granted(self):
        f = self.run_check(run=self.RUN.replace("      issues: write\n", "      issues: write\n      actions: write\n"))
        self.assertEqual(kinds(f), ["CALLER_PERMISSIONS"])
        self.assertIn("actions", f[0][2])

    def test_job_permission_higher_level(self):
        f = self.run_check(template=self.TEMPLATE.replace("  contents: write\n", "  contents: read\n"))
        self.assertEqual(kinds(f), ["CALLER_PERMISSIONS"])
        self.assertIn("contents: write", f[0][2])

    def test_permission_all_shorthand(self):
        f = self.run_check(run=self.RUN.replace("    permissions: {}\n", "    permissions: write-all\n"))
        self.assertEqual(kinds(f), ["CALLER_PERMISSIONS"])

    def test_contract_breaking_needs_bump(self):
        cases = {
            "input removed": self.RUN.replace("      max_turns:\n        type: number\n        default: 150\n", ""),
            "new required": self.RUN.replace("    secrets:\n", "      mode:\n        type: string\n        required: true\n    secrets:\n"),
            "made required": self.RUN.replace("        default: 150\n", "        required: true\n"),
            "type changed": self.RUN.replace("        type: number\n        default: 150", "        type: string\n        default: x"),
            "secret removed": self.RUN.replace("      TOKEN:\n        required: false\n", ""),
        }
        for name, run in cases.items():
            with self.subTest(name):
                f = self.run_check(run=run)
                self.assertEqual(kinds(f), ["CALLER_CONTRACT"])
                self.assertIn("caller_version bump", f[0][2])

    def test_contract_compatible_addition_needs_json_update(self):
        run = self.RUN.replace("    secrets:\n", "      extra:\n        type: string\n        default: ''\n    secrets:\n")
        f = self.run_check(run=run)
        self.assertEqual(kinds(f), ["CALLER_CONTRACT"])
        self.assertIn("update scripts/caller_contract.json", f[0][2])

    def test_contract_version_mismatch(self):
        run = self.RUN.replace("CALLER_VERSION: 1", "CALLER_VERSION: 2")
        f = self.run_check(run=run, template=self.TEMPLATE.replace("caller_version: 1", "caller_version: 2"))
        self.assertEqual(kinds(f), ["CALLER_CONTRACT"])

    def test_contract_json_missing(self):
        self.assertEqual(kinds(self.run_check(contract="missing")), ["CALLER_CONTRACT"])

    def test_contract_json_malformed(self):
        f = check(make_repo({".github/workflows/dante-run.yml": self.RUN, "templates/workflows/dante.yml": self.TEMPLATE,
                             "scripts/caller_contract.json": "{not json"}), None)
        self.assertEqual(kinds(f), ["CALLER_CONTRACT"])

    def test_bump_note_required(self):
        f = self.run_check(contract=self.contract(released_caller_version=0))
        self.assertEqual(kinds(f), ["CALLER_BUMP_NOTE"])

    def test_bump_note_present_in_release_section(self):
        cl = ("# Changelog\n\n## [0.1.0] - 2026-12-24\n\n### Upgrade notes\n\n- Re-run `/dante:init` locally.\n\n"
              "## [0.0.9] - 2026-12-01\n")
        self.assertEqual(self.run_check(contract=self.contract(released_caller_version=0), changelog=cl), [])

    def test_bump_note_outside_upgrade_notes(self):
        cl = "# Changelog\n\n## [Unreleased]\n\n### Added\n\n- `/dante:init` does more.\n\n## [0.1.0] - 2026-12-24\n"
        f = self.run_check(contract=self.contract(released_caller_version=0), changelog=cl)
        self.assertEqual(kinds(f), ["CALLER_BUMP_NOTE"])


if __name__ == "__main__":
    unittest.main()
