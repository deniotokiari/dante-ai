---
name: docs-garden
description: Use when docs in this repo may be stale, duplicated, unlinked or missing headers; when asked to clean up, retire, archive or audit markdown docs; after a change to code an active doc describes; or when a scheduled or CI docs-hygiene run starts.
---

# docs-garden

## Overview

Keeps `docs/` true to the code. A script finds the mechanical problems; you make the judgment calls
(what a stale doc should now say, whether a doc should be retired), propose them, and apply only what
the user approves. Doc rules and statuses are defined in the repo's `CLAUDE.md`.

## Steps

1. Run the checker from the repo root:
   `python3 -I .claude/skills/docs-garden/scripts/check_docs.py`
   Exit 0 = no failing findings (`NOTE_*` lines are informational). Exit 1 = findings to handle.
   CI runs it with `--informational STALE`: a stale doc is a prompt for judgment (the change may not make the
   doc wrong), so there it prints as `NOTE_STALE` and does not fail the build. Handle `NOTE_STALE` lines
   like `STALE` when you run this skill.
2. For each finding, work out the proposal from the table below. Read the doc and the relevant code or
   git history before proposing; never propose from the finding line alone.
3. Then do the judgment checks the script cannot (see below).
4. Present **one** list of proposals, grouped by action, each with file, reason and the exact change.
   Ask the user which to apply.
5. Apply the approved changes. Bump `updated:` on every doc you edit.
6. Re-run the checker; report what changed and anything still open.

## Findings → proposals

| Finding | What to do |
|---|---|
| `STALE` | `git log --since=<updated> -- <owner_area>` and read the diffs. Find the doc sections they make wrong, propose the edits. If nothing in the doc is affected, propose only bumping `updated` and say why. |
| `NO_HEADER` | Decide status: describes current/planned system → `active` (+ `owner_area`); original input or decision record → `frozen`; replaced → `superseded` (+ `superseded_by`); outdated, kept for history → `archived`. Unsure → ask. |
| `BAD_STATUS` / `BAD_DATE` | Fix the value; pick status as for `NO_HEADER`. |
| `BROKEN_SUPERSEDED` | Find the replacement doc and set `superseded_by`; if none exists, propose `archived`. |
| `FROZEN_EDITED` | Show the diff. Propose reverting it, or, if the doc is really living, re-classify as `active`. Frozen docs are never edited silently. |
| `NO_OWNER_AREA` | Propose the code paths the doc describes. |
| `UNLINKED` | Active doc nobody points to: add it to the source-of-truth table in `CLAUDE.md`, or, if it no longer matters, propose `archived`. |
| `STRAY` | Markdown outside `docs/`: move into `docs/` with a header, fold into an existing active doc, or (if it is Claude scratch) move to `claude-output/`. |
| `NOTE_MISSING_OWNER_PATH` | Usually code not built yet: no action. If the code was moved or renamed, fix `owner_area`. |

## Judgment checks (no script can do these)

- **Overlap:** two active docs covering the same topic → propose merging into one; mark the other
  `superseded`.
- **Contradiction:** an active doc says something the code or another active doc contradicts → propose
  the fix to the doc (or flag that the code may be wrong; do not change code here).
- **Scratch worth keeping:** findings in `claude-output/` that are not yet in an active doc → propose
  folding them in. `claude-output/` itself is disposable and never gets headers.

## Hard rules

- Deleting a file is always a separate, explicit question to the user, naming each file. Retiring
  means `archived` or `superseded`, not deletion.
- Out of scope: `docs/dante/**` (dante run artifacts), plugin source (`skills/`, `agents/`,
  `commands/`, `templates/`, `evals/`, `.claude/`), and gitignored files.
- Unattended (CI or scheduled run, no user to ask): apply only header fixes and `STALE` content
  edits, on a branch, and open a PR listing every change and every proposal left for a human.
  Never archive, supersede or delete unattended.

## Testing the checker

`bash .claude/skills/docs-garden/tests/test_check.sh` builds a fixture repo with one planted problem per
finding and must print `PASS`. Add a fixture case whenever you add a finding kind or flag.
