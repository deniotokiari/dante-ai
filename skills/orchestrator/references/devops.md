# DEVOPS work

Part of the `orchestrator` skill (`release`, `chore`, and tasks with `owner: devops`). Its Hard rules, Role results and Stop with options (`SKILL.md`) apply here.

## Release and chore facts

A `release` intake that also asks for other changes stays `release`: the other asks go to `plan.md` as
deferred ("needs its own issue") and are never built in the release PR. For `release`, run the **release
facts** now, on the default branch, before Step 3 creates anything:
`python3 -I <plugin>/skills/devops-release/scripts/release_facts.py --root .` (add `--version <v>`
when the intake names a version) and keep its JSON for Step 3 and the Plan gate. `nothing_to_release` →
**decline** "nothing to release since <last_tag>".

Upkeep mixed with a behavior change is `quick-fix` or `feature`, with the upkeep as `owner: devops` tasks
(they run as `chore` `ci` / `deps` tasks). For `chore`, pick the kind (`ci`, `deps` or `audit`) and run the
**chore facts** now: `python3 -I <plugin>/skills/devops-ci/scripts/chore_facts.py --root .
--artifacts-dir <root>`; keep its JSON for Step 3. A `deps` ask with no manifest in the facts → **decline**
"no dependency manifest found".

## Release and chore plans

Step 3, after `project-context`:
- **release:** write `<dir>intake.md` as for quick-fix. With the release facts from Step 2:
  - `named_error` → an orchestrator question "v<named> is <named_error>; release <proposed> instead?" with
    the proposed version (or the next patch) as default (Role results, `needs-input`);
  - `tag_exists` → the same kind of question, with the next free version as default;
  - else go to **Plan gate**.
- **chore:** write `<dir>intake.md` as for quick-fix. `ci` and `deps` → **Plan gate**; `audit` → **Chore
  audit**, with no plan gate.

Plan gate, what `plan.md` holds:
- **release:** the version and why (named in the intake; else the Conventional Commits level from the facts;
  `level: unknown` → propose a level yourself with a one-line reason from the commit subjects; `first: true`
  → the version already in the version file if no tag has it, else `0.1.0`), the last tag, the commits going
  in (subject list), these acceptance criteria verbatim with the version filled in:
  `AC-1 (G-1): the version files say <v>`; `AC-2 (G-1): CHANGELOG.md has a [<v>] section with the changes since <last tag or "the start">`;
  `AC-3 (G-1): <dir>release-notes.md has version: <v>, Upgrade notes and Rollback`; one task
  `- [ ] T-1 Release files for v<v> | owner: devops | files: <version files>, CHANGELOG.md, <dir>release-notes.md | tests: none | covers: AC-1, AC-2, AC-3 | done when: the files say <v>`;
  `Must / deferred` with any other ask of the intake as deferred; and an `## After the merge` line: "a shell
  job tags v<v> at the merge commit and creates the GitHub Release (Actions, with the `pull_request: closed`
  trigger); dante never publishes";
- **chore** (`ci`, `deps`): 1–3 `AC-n` from the intake (Given/When/Then, citing `G-1`; `ci`: "the <check> runs
  in <CI system from the facts> on push and pull request and passes on this branch"; `deps`: "<dep> is at
  <the named version, or the newest within its current major> in <manifest> and <lockfile>, and the test suite
  passes"), a `## Facts` list (CI files, manifests and lockfiles, `dante_setup`), and the tasks:
  - `ci`: `- [ ] T-1 <title> | owner: devops | files: <the CI files to change; the dante-setup composite when
    setup steps change> | tests: <the check's command> | covers: AC-… | done when: the check passes locally`;
  - `deps`: `- [ ] T-1 Bump <deps> | owner: devops | files: <manifests>, <lockfiles> | tests: <test command> |
    covers: AC-… | done when: the versions are bumped by the package manager` and `- [ ] T-2 Fix breakage from
    the bump | owner: dev | files: as needed | tests: <test command> | covers: AC-… | done when: the test suite
    passes (no change when nothing broke)`;
  - `Must / deferred`: majors only when the intake names them; every other ask as deferred. In Actions mode a
    `.github/<p>` file in `files:` is listed as `<dir>ci/<p>` (Actions never writes under `.github/`);

## DEVOPS dispatch

DEVOPS never commits; you check its files and commit them. Used by Walk tasks, Review step 4 and the human
review round, each giving the findings (if any) and the commit subject.
1. Commit any pending `status.md` (or cursor) change first, then note `<before>` = `git rev-parse HEAD`.
2. Dispatch the `dante:devops` subagent with: run id, `<dir>`, the default branch, the pipeline (`release` or
   `chore`), `release`: the approved version from `plan.md`; otherwise the mode (`ci`, `deps` or `audit`) and
   whether this is Actions mode; the artifact paths, and the task ID or the findings.
3. **HEAD check:** if HEAD moved (DEVOPS committed, which it must never do), `git reset --hard <before>`, add
   the Deviations line `write-limit: devops committed, reset to <before>`, and handle it as `failed`.
4. Read its result (Role results). Only on `done`:
5. **Write-limit check:** the allowed paths are the `files:` of the task line (in `tasks.md` if it exists, else `plan.md`; for `release`, plus
   the files the project's release rules name, which DEVOPS lists in `artifacts`; for an audit, only
   `<dir>health.md`). In Actions mode nothing under `.github/` is allowed, and a `.github/<p>` in `files:`
   allows `<dir>ci/<p>` instead. Every path in `git status --porcelain` must be allowed; otherwise revert each other path
   (`git checkout -- <path>` if tracked, else delete it), add the Deviations line
   `write-limit: devops wrote <paths>, reverted`, and handle it as `failed` (nothing below runs).
6. Otherwise add each new `human-check:` item as a Deviations line `human-check: <item>` (once), add each
   `deferred:` item to `plan.md` `## Must / deferred` as a deferred line (once), add `devops` to `roles_done`
   (once), commit everything with the given subject and the trailer, and push if `origin` exists. With no
   change at all, commit nothing and say so in the summary.
7. **Context refresh**.

**A check with findings** (`ci`, design 5.2): DEVOPS returns `needs-input` with "fix them in this PR, or add
the check later?". It goes out as any `needs-input` batch. When the answer is "fix them" (or the default is
accepted), insert before the DEVOPS task, in `plan.md`, `- [ ] T-<next> Fix the <check> findings | owner: dev |
files: as needed | tests: <the check's command> | covers: <the task's AC> | done when: <check> passes` (no new
plan gate: the human chose the wider scope in that answer); Walk tasks then runs DEV first and DEVOPS again.
"Later" → mark the DEVOPS task `dropped: <check> deferred by human (Q-n)` and add it to `## Must / deferred`.

## Chore audit

No plan gate, no QA, no review, no PR (design 5.3, gap A10). `stage` is `building` while it runs.
1. Set `stage: building` (a new run: already `planning` from Step 3; set it now) and commit it with every file
   Step 3 wrote (`status.md`, `intake.md`, `project.md`), subject `dante(<id>): plan`, before DEVOPS runs, so the
   audit commit holds only `health.md` and `status.md`; in Actions mode push and `label --stage building`. On a re-run (the stage was `done`), first **sync** (Build, Start step 2)
   and **Context refresh**, so the audit reads today's default branch.
2. **DEVOPS dispatch** with mode `audit` and no task, subject `dante(<id>): audit`. Its write limit is
   `<dir>health.md` only. A `needs-input`, `escalate` or `failed` result is handled as Role results say.
3. Set `stage: done`, add `devops` to `roles_done`, commit (`dante(<id>): audit done`), push if `origin` exists.
4. **Actions mode:** `post --kind status` with the first line of `health.md`, its checks table and its findings
   (`F-n` lines; at most 20, then "… and <k> more"), a link to
   `$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/blob/dante/<n>/<dir>health.md`, and "Open an issue for each finding you
   want fixed."; then `label --stage none`; then `gh-collab` `close`. **Locally:** print the same summary and the
   path of `health.md`.
5. End the run (Ending every run). The final label rewrite of Actions mode uses `none` for stage `done`.
