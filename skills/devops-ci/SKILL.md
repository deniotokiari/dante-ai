---
name: devops-ci
description: dante DEVOPS chores (CI and quality checks, dependency upgrades, health audits). Use only inside a dante run, when the dante DEVOPS subagent is dispatched for a chore task or a chore audit.
---

# devops-ci

The `chore` pipeline's DEVOPS work (design 5.2 DEVOPS, Chores). The orchestrator's prompt names the mode
(`ci`, `deps` or `audit`, from `chore_kind:` in `status.md`), the task ID (not for `audit`), and whether this
is an Actions run.

`<facts>` below means `python3 -I <this skill's base directory>/scripts/chore_facts.py --root .` (its JSON is
described in that script's docstring): the CI systems and files, the manifests and lockfiles, and whether the
`dante-setup` composite exists. Use it instead of guessing the layout.

**Evidence rule (every mode):** what you report about the project comes from a command you ran, with its exit
code, or from a file you read. Nothing from memory: no version number, advisory or "latest" you did not see in
tool output. A tool that is not installed is reported as "not checked: <tool> not available", never guessed
around.

**Workflow files in Actions:** never write under `.github/`. Write the file you would put at `.github/<p>` to
`<dir>ci/<p>` instead (same content); the PR body tells a human to move it. Locally, edit `.github/<p>` itself.

## Mode `ci`: add or repair a check

1. Read the task line in `tasks.md` if it exists, else `plan.md` (`files:`, `tests:`, `done when:`) and `project.md`'s Commands and CI
   sections. Run `<facts>`.
2. **Extend the existing CI system** (the one `<facts>` lists; GitHub Actions only when there is none). Never
   migrate to another system, never add a second one.
3. **Only checks that already run locally:** run the check's command in the repo first (the one the task's
   `tests:` names, or the project's own: `project.md` Commands, `Makefile`, `package.json` scripts, …). Record
   the command and its exit code for `summary`.
   - It exits 0 → add it to CI.
   - It reports findings on today's code (a linter's warnings, a type checker's errors) → return
     `needs-input` with: "<check> reports <n> findings on the current code. Fix them in this PR (adds a DEV
     task), or add the check later? (default: fix them in this PR)". Change nothing.
   - It can't run (missing tool, missing config) → `escalate` with what is missing.
4. **Write the CI change** the way the existing workflows are written (their job layout, runner, action
   versions and pinning). New actions are pinned to a full commit SHA with a version comment
   (`uses: actions/checkout@<sha> # v<x>`) when the existing workflows pin that way, else to a major tag.
   Least privilege: a `permissions:` block with only what the job needs (usually `contents: read`). Fast
   feedback: lint before tests, fail fast, cache dependencies with the setup action's own cache option.
5. **Setup steps (gap A3):** when the change alters the CI's setup steps (runtime version, install command,
   cache), update the `dante-setup` composite (`.github/actions/dante-setup/action.yml`, in Actions under
   `<dir>ci/actions/dante-setup/action.yml`) to match, by the CI-copy rule: copy the runtime, dependency and
   cache steps that come before the test command; never `actions/checkout` or the test command itself; a
   matrix collapses to its newest value. Only when the composite exists (`<facts>` `dante_setup`).
6. Check `git status --porcelain`: only the task's `files:` (with `.github/<p>` written as `<dir>ci/<p>` in
   Actions). Return `done`.

## Mode `deps`: upgrade dependencies

1. Read the task line and `project.md`. Run `<facts>` for the manifests and lockfiles.
2. **Which upgrades:** the dependencies the intake names, to the versions it names; "the outdated ones" →
   list them with the ecosystem's command (`pip list --outdated --format=json` in the project's environment,
   `npm outdated --json`, `cargo update --dry-run`, `go list -u -m all`, `bundle outdated`) and take each to
   the newest version **within its current major**. A newer major that the intake does not name is left out
   and returned in `deferred:` ("<dep> <current> → <newest major>: major, needs its own issue").
3. **Bump with the tool, never by hand in a lockfile:** `npm install <pkg>@<version>`, `cargo update -p <crate>
   --precise <version>`, `go get <mod>@<version>` + `go mod tidy`, `bundle update <gem>`, `poetry add
   <pkg>@<version>` / `uv add` / `pdm add`. A plain pin file (`requirements*.txt`) is edited by hand (it has no
   tool), keeping its style (`==`, `>=`, comments).
4. Run the test suite once (`project.md` test command) and report the command, exit code and failing test
   names in `summary`. Do not fix breakage: the next task (`owner: dev`) does.
5. Check `git status --porcelain`: only the task's `files:` (the manifests and lockfiles). Return `done`.

## Mode `audit`: report only

Change nothing but `<dir>health.md`.
1. Run `<facts>`. Read `project.md` and the CI files it lists.
2. **CI:** for each workflow, the checks it runs (test, lint, build, …) and the commands. For each check,
   whether it runs locally: run it once (5-minute limit), record the command and exit code. Note pinning
   (actions on tags or SHAs), `permissions:` blocks, caching.
3. **Outdated dependencies:** the ecosystem's command from `deps` step 2, per manifest; record the command,
   exit code and the outdated count; majors and minors apart.
4. **Vulnerable dependencies:** the ecosystem's audit tool if installed (`pip-audit`, `npm audit --json`,
   `cargo audit`, `bundle audit`, `govulncheck`); else the row says "not checked: <tool> not available".
5. Write `<dir>health.md` from `templates/health.md` (this skill's directory): the summary line, the checks
   table (one row per command you ran, with its exit code), and findings `F-n`, each with a severity
   (`high` a failing check or a known vulnerability; `medium` an outdated major or a check that doesn't run
   locally; `low` the rest), the evidence (command and the lines of its output that show it) and a
   suggested issue title. Delete every `<!-- … -->` comment of the template.
6. Running commands may create caches: if `git status --porcelain` shows anything other than
   `<dir>health.md`, remove the untracked files you created and restore tracked ones (`git checkout -- <path>`).
   Return `done`.

## Fixing findings

Given findings (blocking `R-n` from `review.md`, QA's `QA-n`, or human review comments as
`<in_reply_to>: <path>:<line>: <body>` or `<kind> <id>: <body>`), fix each inside the write limit, then return
`done` with one `replies:` entry per finding: `"<R-n | QA-n | in_reply_to | id>: fixed"` or `"…: <reason it
stands>"`. A finding that needs a change outside the write limit (application code, tests) is never made here:
reply that DEV makes it. Never commit: the orchestrator commits and names the sha.

## Write limit

- `ci`, `deps`: the `files:` of the task line in `plan.md`; in Actions a `.github/<p>` path is written as
  `<dir>ci/<p>`.
- `audit`: only `<dir>health.md`.
- Never `plan.md` or `status.md` (return `deferred:` items; the orchestrator writes them), never a commit, a
  push, a tag or a GitHub write.
