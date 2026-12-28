# Build

Part of the `orchestrator` skill (from the approve to `in-review`). Its Hard rules, Role results and Stop with options (`SKILL.md`) apply here.

### Start (on approve)

1. Set `stage: building`; set every open orchestrator `Q-n` row that holds a `default:` to `default-accepted`;
   add a `runs` line ("build"); commit (`dante(<id>): approved`). In Actions mode, push and run `gh-collab`
   `label --stage building` now, before any DEV dispatch.
2. **Sync:** `git merge <default> -m "dante(<id>): sync <default>" -m "Dante-Run: <id>"` into `dante/<id>`
   (merge, never rebase; the message keeps the commit rule). In a child run, conflicts only under
   `<root>/<parent>/` take the parent branch's copy (`git checkout origin/dante/<parent> -- <root>/<parent>/`,
   then commit the merge) without DEV. On any other conflict outside
   `<dir>`, dispatch DEV with the conflict list; if DEV doesn't return `done`, handle it as a role result.
3. **Context refresh**.
4. Go to **Walk tasks**.

In **Actions mode**, when `plan.md` has a `## Slices` section with two or more slices and `parent:` is empty, step
1 also sets `split: pending` in the same commit, and steps 2–4 are replaced by **Split**.

### Walk tasks

Tasks come from `<dir>tasks.md` if it exists, else `plan.md` `## Tasks`. Skip tasks whose line ends with
`dropped: <reason>`. For each other unticked task, in order:
- `owner: dev` → dispatch the `dante:dev` subagent (Agent tool) with: run id, `<dir>`, the default branch,
  the task ID, and the artifact paths (`project.md`, `plan.md`, `intake.md`, plus `requirements.md`/`tasks.md` if present).
- `owner: devops` → **DEVOPS dispatch** with the task ID (`release`: and the approved version from
  `plan.md`; any other pipeline: mode `chore_kind`, or `ci` / `deps` from the task in `quick-fix`,
  `feature` and `product`), subject `dante(<id>): devops`. On success, tick the task where Walk tasks read it
  (`tasks.md` if it exists, else `plan.md`) and commit that tick in the
  same commit; open the **Draft PR** in Actions mode (title: the project's convention, else
  `chore(release): v<v>` for `release`, `ci: <task title>` or `chore(deps): <task title>` for a chore); take
  the next task.
- Then read DEV's result. On `done`: check that the task is ticked, add `dev` to `roles_done` (once),
  commit any status change, push if `origin` exists, open the **Draft PR** in Actions mode (Actions mode
  section), and take the next task.

- In `product`, after each task is done (DEV or DEVOPS) and before the next task or QA, run **Context refresh**
  and commit its result: the stack and commands the skeleton creates must reach `project.md` before the
  next role. Skipping it leaves `project.md` saying "stack to be decided". Locally, a plan with slices is walked in `T-n`
order, which is the slice order (`sa-tasks`), with one QA and one review at the end.

When every task is ticked, go to **QA** (`release`: go to **Review**; it has no QA).

**Fix routing** (QA fixes, review fixes, human review rounds): `release` → all findings to **DEVOPS dispatch**.
Otherwise a finding goes to **DEVOPS dispatch** (mode: its task's `ci` / `deps`) when its path, or the task
it cites, belongs to an `owner: devops` task: a path in that task's `files:`, anything under `<dir>ci/` or
`.github/`, a manifest or lockfile of a `deps` task. Every other finding goes to `dante:dev`. With both,
DEVOPS runs first, then DEV, each with only its own findings; a finding one of them answers "<role> makes it"
goes to the other once.

**`<dir>ci/` is code** (design 5.3): wherever this skill looks at changes "outside `<dir>`" (the Draft PR
check, QA and review staleness), a change under `<dir>ci/` counts as outside: use
`git diff --name-only <A>..<B> -- . ':!<dir>'` **and** `git diff --name-only <A>..<B> -- '<dir>ci/'`, and
treat the union as the changes outside `<dir>`.

### Context refresh

Design 5.3 (gaps A2, A3), in every pipeline. Let `<P>` = `git log -1 --format=%H -- <dir>project.md`. Run
`python3 -I <plugin>/skills/devops-ci/scripts/chore_facts.py --root . --artifacts-dir <root>
--since <P>`. `stale: false` → nothing. `stale: true` → run `dante:project-context` in mode `refresh` with the
`changed` paths, check that only `<dir>project.md` changed (revert anything else), and commit it
(`dante(<id>): project refresh`); push if `origin` exists.

### QA

**Stale report:** let `<R>` = `git log -1 --format=%H -- <dir>qa-report.md` (QA's own commit of the report,
which also holds its acceptance tests). The report is stale if the changes outside `<dir>` in `<R>..HEAD` are
non-empty (a later commit touches files outside `<dir>`, or under `<dir>ci/`: Walk tasks). Commits that change only `<dir>`, and QA's own test
files, never make it stale.

1. Dispatch the `dante:qa` subagent with: run id, `<dir>`, the default branch, round `qa_round + 1`, and any
   open DEV disputes of QA tests.
2. Read its result (Role results). Then read line 1 of `<dir>qa-report.md`:
   - `Verdict: BLOCKED` → stop with `retry | re-plan | stop` (does not count as a round).
   - `Verdict: PASS` or `Verdict: FAIL` → `qa_round += 1`; add `qa` to `roles_done` (once); commit; push if
     `origin` exists (QA's own commit goes with it).
3. `PASS` → **Review**.
4. `FAIL` with `qa_round < 3` → dispatch the fixer by **Fix routing** (Walk tasks) with the blocking `QA-n`
   list (DEV uses `dev-review-fixes`; DEVOPS subject `dante(<id>): devops fixes`), read its result, then go to
   step 1.
   **Disputes (design §8 A7):** a DEV reply `QA-n: dispute: <reason>` is about a test QA wrote. DEV never edits
   it. Add the Deviations line `dispute: QA-n: <reason>` and pass the dispute to QA in step 1; QA corrects its test
   or keeps it with its reason in `qa-report.md`. A dispute counts as an outcome, not a fix.
5. `FAIL` with `qa_round >= 3` → stop with options `more | re-plan | stop` ("QA cap reached").

### Review

**Stale review:** let `<V>` = `git log -1 --format=%H -- <dir>review.md`. The review is stale if the changes
outside `<dir>` in `<V>..HEAD` are non-empty (`<dir>ci/` counts as outside: Walk tasks).

REVIEWER runs only after a QA `PASS` that is not stale (`release`: after DEVOPS, with no QA).
1. Dispatch the `dante:reviewer` subagent with: run id, `<dir>`, the default branch, and round `review_round + 1`
   (`release`: also "mode: release" and the release facts JSON).
2. **HEAD check:** before the dispatch, commit any pending `status.md` change and note `<before>` =
     `git rev-parse HEAD`. If HEAD has moved when the
     role returns (the role committed, which it must never do), run `git reset --hard <before>` and add the
     Deviations line `write-limit: reviewer committed, reset to <before>`; then handle the role as `failed`
     ("committed outside its write limit"). Otherwise, the **write-limit check:** every path in `git status --porcelain` must be `<dir>review.md`. Revert any other path
   (`git checkout -- <path>` if tracked, else delete it), and add the Deviations line
   `write-limit: reviewer wrote <paths>, reverted`.
3. Read its result (Role results), then line 1 of `<dir>review.md` (`Verdict: PASS` or `Verdict: FAIL`; anything
   else is a `failed` result). `review_round += 1`; add `reviewer` to `roles_done` (once); commit `<dir>` with
   subject `dante(<id>): reviewer round <n>` and the trailer; push if `origin` exists.
4. `FAIL` with `review_round < 2` → dispatch the fixer by **Fix routing** (Walk tasks) with the blocking `R-n`
   list (DEV uses `dev-review-fixes`; DEVOPS subject `dante(<id>): devops fixes`) and read its result. DEV's fixes make QA stale: go to **QA**, which runs again and then
   comes back here (staleness drives the order). `release`: **DEVOPS dispatch** with the blocking `R-n`
   instead (subject `dante(<id>): devops fixes`), then Review again.
5. `FAIL` with `review_round >= 2` → add the Deviations line `review cap: open R-<n>, …` and go to **Done (local)**
   anyway; the open blocking `R-n` are listed in the final post for the human.
6. `PASS` → **Done (local)**.

### Done (local)

In Actions mode go to **Done (Actions)** (Actions mode section) instead. Locally: set `stage: in-review`,
commit, and post: "ready: QA passed in round <q>, review <PASS | FAIL with open R-…> in
round <r>. Open a PR if you want one." No PR is opened unless the user asks (local).
`release` locally: "ready: release v<v>, review <…> in round <r>." Never tag, release or publish. On a
`dante/local-*` branch add: "After the merge, tag it by hand: `gh release create v<v> --target <merge commit>
--notes-file <dir>release-notes.md` (remove its front-matter first)"; on `dante/<n>` add: "After the merge,
the Actions release-tag job tags it."
