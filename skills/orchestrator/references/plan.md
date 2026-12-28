# From intake to the plan gate

Part of the `orchestrator` skill (new intakes, planning and plan feedback). Its Hard rules, Role results and Stop with options (`SKILL.md`) apply here.

## Step 2: Classify a new intake

Pick the **smallest pipeline that safely fits**; when unsure between two, pick the larger and say why in `reason`.

| pipeline | fits | planning before the gate |
|---|---|---|
| `quick-fix` | typo, small bug, config tweak: 1–3 acceptance criteria, 1–3 tasks, no new dependency, no data or API shape change | the orchestrator writes `intake.md` and `plan.md` (Step 3, quick-fix) |
| `feature` | new behavior in an existing product: a new command, endpoint, screen or option; several outcomes | PO → BA → UI/UX (if UI) → SA (Planning roles) |
| `product` | a new app, service, CLI or library from scratch: the repo has no source yet, or the intake asks for a new standalone component | as `feature`, with the chore facts (Planning roles) |
| `release` | cut, prepare or publish a release, or a named version ("release v1.2") | the orchestrator writes `intake.md` and `plan.md` (Step 3, release) |
| `chore` | upkeep only, of one kind: `ci` (add or repair CI or a quality check: tests in CI, lint, format, type check, caching, pinning actions), `deps` (upgrade named dependencies, or "the outdated ones"), `audit` (a health report; nothing changes) | `ci`, `deps`: the orchestrator writes `intake.md` and `plan.md` (Step 3, chore); `audit`: no plan (Chore audit) |

For a `release` or `chore` intake, or upkeep mixed with a behavior change, read `devops.md` (**Release and chore
facts**) now, before Step 3 creates anything.

For `product`, run the **chore facts** now
(`python3 -I <plugin>/skills/devops-ci/scripts/chore_facts.py --root . --artifacts-dir <root>`) and keep its JSON for SA. An intake that is not a change request for this
repo (a question, a duplicate, out of scope, still unclear after one question batch) → **decline** with that reason.

A decline prints the reason and ends. It creates no branch, folder or `status.md`.

## Step 3: New run, up to the plan gate

1. Create `dante/<id>` from the default branch, then `<dir>`.
2. Write `<dir>status.md` from `<plugin>/skills/orchestrator/templates/status.md`: `pipeline`, `reason`, `stage: planning`, one `runs`
   line (date, "plan"), and `skipped` (quick-fix: `po, ba, uiux, sa: quick-fix`; release:
   `po, ba, uiux, sa, qa: release`; chore: `po, ba, uiux, sa: chore`, and `chore_kind: <ci|deps|audit>`; an
   audit's `runs` line says "audit").
3. Run `dante:project-context` for `<id>`. It writes `<dir>project.md`.
4. Use the redacted intake and its kinds (Step 1.5; for an issue, what `intake` printed). **Issue intake in Actions mode:** run `dante:gh-collab` `attachments`
   (the issue body's images, into `$RUNNER_TEMP/dante-attachments/`), then `save-attachment` on each saved file.
   Each `failed` entry becomes an open question in `intake.md` ("image <n> of the issue could not be read:
   <reason>; describe it or attach it again?"); a run with no images skips this.
5. **quick-fix:** write `<dir>intake.md` from `<plugin>/skills/orchestrator/templates/intake-quick-fix.md`:
   `## Problem` holds the redacted text verbatim, and `G-1` restates the requested outcome from that text only.
   Then go to **Plan gate**.
6. **feature** and **product:** go to **Planning roles**, with PO in mode `first-pass`.
7. **release** and **chore:** as `devops.md` says (**Release and chore plans**). A **child:** `split.md`, **Child run**.

If a question blocks the plan (yours or a role's), record it as described in Role results, `needs-input`.

## Plan gate

Write `<dir>plan.md` from `<plugin>/skills/orchestrator/templates/plan.md`:
- `Pipeline`, `Skipped` (every entry of `skipped`, with its reason);
- **quick-fix:** 1–3 `AC-n` (Given/When/Then, concrete data, each citing `G-1`) and 1–3 tasks in the exact
  line format `- [ ] T-n <title> | owner: dev | files: … | tests: … | covers: AC-… | done when: …`, both taken
  from the intake text, never invented;
- **slices** (`feature`, `product`: `tasks.md` has `## Slices` with two or more lines): a `## Slices` section
  copying each slice line; in Actions mode, when `parent:` is empty, add "Approving creates one issue per slice
  (no `dante` label); each child then gets its own plan and PR." Otherwise: "Approving builds every slice on
  this branch.";
- **feature** and **product:** `Acceptance criteria` copies every non-dropped `AC-n` line from `requirements.md` inline (same
  IDs, same text); `Tasks` links `tasks.md` and lists each non-dropped `T-n` with its title; `Must / deferred`
  comes from the intake's MoSCoW, else "all Must"; `Links` lists every artifact in `<dir>`. Tasks stay in
  `tasks.md` (DEV ticks them there);
- **release**, **chore:** `devops.md` (**Release and chore plans**); **child:** `split.md` (**Child run**);
- the redactions and hidden text (kinds and counts);
- `Author write access`: `n/a (local)` for text intake, else `author_writer` from `intake`;
- every assumption and every open question with its default. Each open question is also a `Q-n` row in
  `status.md` (`from: orchestrator`, `to: human`, the default in `answer` as `default: <x>`, status `open`).

Set `stage: awaiting-approval`, commit `<dir>` (subject `dante(<id>): plan`) with the trailer, push if `origin`
exists, and post the plan with `dante:gh-collab` `post`: pipeline, reason, the `AC-n`, the tasks, assumptions,
open questions with defaults, and "approve with `/dante:approve <id>`, or reply with `/dante:run <id> \"<feedback>\"`".

## Plan feedback and override

**Plan feedback** (a reply at `awaiting-approval`, redacted in Step 1.5). Record it as a Deviations line
`plan feedback: <text>` (that line is how a later session finds it). Then:
- **quick-fix**, **release**, **chore** and a **child run:** revise `plan.md` (and `intake.md` only by appending to Assumptions); go to
  Plan gate. A release version change re-runs the facts with `--version`. A child's feedback that changes its
  scope or an `AC-n` → the child → `feature` override instead.
- **feature** and **product:** route it to the **earliest affected role**: scope or goals → `po` (mode `update`); behavior or
  acceptance criteria → `ba`; screens, output or copy → `uiux`; technical approach or tasks → `sa`. **Before
  dispatching anything**, remove that role and **every later role** of the planning sequence from
  `roles_done`, set `stage: planning`, and commit (`dante(<id>): plan feedback`). Then run Planning roles from
  that role on (skipped ones stay skipped unless the feedback makes them apply), each with the feedback and the
  updated artifacts. Then Plan gate. An interrupted session resumes through the `planning` row, which runs
  exactly the roles still owed.

**Override** (a reply asking for another pipeline). Only `quick-fix` → `feature`, `chore` → `feature`,
`feature` ↔ `product` and a child → `feature` exist in this build. `feature` ↔ `product`: set `pipeline`,
remove `sa` from `roles_done`, commit (`dante(<id>): override to <pipeline>`), and re-run SA (it adds or drops
the setup tasks), then Plan gate. A child → `feature`: set `pipeline: feature`, empty `slice:`
(it is no longer a child run; `parent:` stays), remove the slice entry from `skipped`, set `stage: planning`,
commit (`dante(<id>): override to feature`), then run Planning roles in `<dir>` from PO (mode `first-pass`, with
the parent's artifacts as input). A run with `parent:` set never splits again: its slices, if SA writes any,
are built on its own branch. Any other target (to or from `release` included) → reply "that pipeline is not in this
build" and re-post the plan. For `feature` (from `quick-fix` or `chore`): set `pipeline: feature`, remove `chore_kind`
and a new `reason` ("human override at the plan gate"); remove `po, ba, uiux, sa` from `skipped`; keep every
artifact; set `stage: planning` and commit (`dante(<id>): override to feature`) before dispatching anything.
Run Planning roles with PO in mode `update`: PO rewrites `intake.md` into the PO sections but keeps the
existing `## Problem` text verbatim (as `### As given`). Then Plan gate (re-posted as `feature`).
