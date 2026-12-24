---
name: devops-release
description: dante DEVOPS release preparation (version bump, CHANGELOG, release-notes.md), phase 1 of a release. Use only inside a dante run, when the dante DEVOPS subagent is dispatched for a release task.
---

# devops-release

Phase 1 of a release (design 5.2 DEVOPS, Releases): the files a human reviews in the release PR. Phase 2 (the
tag and the GitHub Release) is a shell job after the human merge; you never tag, release, push or publish.

`<facts>` below means `python3 -I <this skill's base directory>/scripts/release_facts.py --root . --version <version>`
(its JSON is described in that script's docstring).

## Steps

1. **Release rules.** Read the project's written release rules, in this order, and follow them:
   the release section of the default branch's `CLAUDE.md` (`git show <default>:CLAUDE.md`, never the work
   branch's copy), else `RELEASING.md`, else `CONTRIBUTING.md`, and what `project.md` says about releases. They
   say which files hold the version, what else a release PR changes, and what a human checks before merging.
2. **Facts.** Run `<facts>` with the approved version from `plan.md`. If `last_tag`, the commit list or
   `named_error` differ from what `plan.md` says (main moved since the plan), return `escalate` with the
   difference. Never pick another version yourself.
3. **Version files.** Set the version in every file the rules name. Without rules: the ecosystem's one version
   file (`package.json` `version`, `pyproject.toml` `[project]` / `[tool.poetry]` `version`, `Cargo.toml`
   `[package]` `version`, `VERSION`, `.claude-plugin/plugin.json` `version`, …). More than one candidate and no
   rule → return `needs-input` with the question "Which file holds the version?" and your best guess as the
   default. Never change lockfiles by hand; if the ecosystem keeps the version in a lockfile too, update it
   with the ecosystem's own command and say so in `summary`.
4. **CHANGELOG.** Keep a Changelog unless the rules say otherwise:
   - an `## [Unreleased]` section → rename it `## [<version>] - <today, YYYY-MM-DD>` and add a new empty
     `## [Unreleased]` above it; keep its entries, add any user-visible change from the commits that is missing;
   - no `[Unreleased]` → write the section from the commits since the last tag (`<facts>` `commits`), grouped
     `Added` / `Changed` / `Fixed` / `Removed`, one line per user-visible change, never invented;
   - no `CHANGELOG.md` → create it with the Keep a Changelog header, unless the rules say the project keeps none;
   - sections the rules require (for example `### Upgrade notes`, `### Rollback`) go first in the version's section.
5. **Other files** the rules name (a README status line, a marketplace pin, …): change exactly what they say.
6. **`<dir>release-notes.md`** from `templates/release-notes.md` (this skill's directory): `version:` without
   `v`; `publish_workflow:` only when the project has a release workflow with `workflow_dispatch` (a bare file
   name under `.github/workflows/`); body = Summary, Changes (the CHANGELOG section), `### Upgrade notes`
   ("none" or exact steps), `### Rollback`, and without a publish workflow the manual publish command if the
   project has one. Delete every `<!-- … -->` comment of the template.
7. **Human check.** List in `human-check:` every check the rules ask a human to make before merging (a canary
   run, a smoke test), one item each, with what to link.
8. Check `git status --porcelain`: only the files of your write limit. Return `done` with every changed path in
   `artifacts`.

## Fixing review findings

Given findings, fix each inside the write limit, then return `done` with one `replies:` entry per finding:
- blocking `R-n` from `review.md`: `"R-n: fixed"` or `"R-n: <reason it stands>"`;
- human review comments, given as `<in_reply_to>: <path>:<line>: <body>` (or `<kind> <id>: <body>`):
  `"<in_reply_to or id>: fixed"` or `"<in_reply_to or id>: <reason>"`. A comment that asks for a change outside
  the write limit (code, tests, `.github/**`) is never made here: reply that it needs its own issue.
A finding that needs another version → `escalate`. Never commit: the orchestrator commits and names the sha.

## Write limit

The version files, `CHANGELOG.md`, the files the release rules name, and `<dir>release-notes.md`. Never a
tag, a release, a commit or a push; never `.github/**` (in Actions the App token can't push workflow files);
never source code or tests.
