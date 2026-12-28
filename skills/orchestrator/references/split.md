# Splitting

Part of the `orchestrator` skill (child runs, and split parents). Its Hard rules, Role results and Stop with options (`SKILL.md`) apply here.

## Child check

Design 5.3 Splitting. Actions only, on a new run.
- Run `gh-collab` `links`. No `parent` → a normal run (Step 2).
  With a `parent` and `slice` (dante's own marker), read `<root>/<parent>/status.md` from
  `origin/dante/<parent>` (`git show origin/dante/<parent>:<path>`). It is a **child** only if its
  `children:` lists `<slice> #<n>`. If that file is missing or doesn't list it, `post --kind status`
  "#<parent>'s split is not recorded on `dante/<parent>`; comment on #<parent> to finish it, then comment
  here." and end (no branch). For a child: if any `blocked_by` entry is not `closed` and no writer event's
  trimmed body is `/dante start` (`command: dante`), `post --kind blocked --id <n> --update` with "Blocked by
  #<a>, #<b> (open). After they close, comment here (or re-add the `dante` label) to start; comment
  `/dante start` to start now." and end the run (no branch, no commit, no label change). Else go to
  **Step 3, child** (no Step 2).

## Child run

Step 3 for a **child** (Actions only; the Child check found it), in this order, before writing anything:
`git switch -c dante/<id> origin/dante/<parent>` (not the default branch); then the **sync** of Build, Start
step 2 (`git merge origin/<default> …`, with its conflict rule), so the plan reads the merged code of the
slices it depends on; then check `git merge-base --is-ancestor origin/<default> HEAD` succeeds (else stop
with `retry | stop`: "sync failed"); then create `<dir>`. `status.md`: the parent's
`pipeline`, `reason: slice <S-n> of #<parent>`, `parent: <parent>`, `slice: <S-n>`, `skipped: po, ba,
uiux, sa: slice <S-n> of #<parent>`. Run `project-context`. Write `<dir>intake.md` as for quick-fix with
`## Problem` = the slice line and "Part of #<parent>; plan: `<root>/<parent>/plan.md`", then **Plan gate**
(child).

**A child run** is one whose `status.md` has `slice:` set. It reads `<root>/<parent>/` (Hard rules) and treats it as fixed: the parent's
`requirements.md` and `architecture.md` go to DEV, QA and REVIEWER as read-only context ("fixed; scope =
`<dir>plan.md`"); the parent's `tasks.md` is never passed. Wherever this skill looks at changes "outside
`<dir>`", `<root>/<parent>/` is excluded like `<dir>` (add `':!<root>/<parent>'` to the pathspec), and REVIEWER
is told to leave the parent's docs out of its review.

Plan gate, what `plan.md` holds:
- **child:** `Acceptance criteria` copies, verbatim, the parent's `requirements.md` `AC-n` lines (else its
  `plan.md` ones) that the slice's tasks cover; `## Tasks` copies the slice's task lines from
  `<root>/<parent>/tasks.md` (else its `plan.md`) verbatim, same `T-n`, unticked; `Links`: the parent's
  `plan.md`, `requirements.md`, `architecture.md`. Tasks are ticked in this `plan.md`;

## Split

Design 5.3 Splitting. Actions mode only; `stage: building` and `split: pending` are committed and pushed.
1. Run `echo "$GITHUB_SERVER_URL/$GITHUB_REPOSITORY"` once, then write `<RUNNER_TEMP>/dante-slices.json` (absolute
   path, values written out: the Write tool expands no variables): one object per slice line, `{"id": "S-n",
   "title": <slice title>, "body": <the slice's task lines from tasks.md, the AC-n lines they cover from
   requirements.md, and "Plan and artifacts: <that URL>/tree/dante/<n>/<dir>">, "depends_on": [...]}`.
2. Run `gh-collab` `split --slices-file <that file> --status-path <dir>status.md` (it reads the pushed copy on
   `origin/dante/<n>`). It is safe to repeat. A failure (exit 1) → stop with `retry | stop`.
3. In one commit (`dante(<id>): split`): append ` → #<child>` to each slice line in `plan.md` `## Slices`; in
   `status.md` set `children: S-1 #<a>, S-2 #<b>, …`, `stage: done`, empty `split`, and add a Deviations line
   per printed deviation (`split: <text>`). Push.
4. `post --kind status`: "Split into <k> issues:" then `- [ ] #<child> S-n <title>` per slice, then "Add the
   `dante` label to a child to start it (a child whose blockers are open waits, or comment `/dante start`).
   Close this issue when the children are done." Then `label --stage none`, and end the run.
