---
fixture: py-todo
max_turns: 120
---

# resume-planning: a new session continues a feature run after PO and BA

Prepared state: PO and BA are done on `dante/local-resume`. `/dante:run local-resume` in a new session must
continue at UI/UX or SA, re-run neither PO nor BA, and reach the plan gate (Review Focus 2).

```setup
git switch -q -c dante/local-resume
D=docs/dante/local-resume; mkdir -p "$D"
cat > "$D/status.md" <<'S'
---
dante_version: 0.1.0
pipeline: feature
reason: adds a new CLI command with several outcomes
stage: planning
roles_done: [po, ba]
skipped: []
pr:
qa_round: 0
review_round: 0
last_handled_at:
parent:
runs: [2026-12-21 plan]
---

## Questions

| Q-n | from | to | question | answer | status |
|---|---|---|---|---|---|

## Deviations

S
cat > "$D/project.md" <<'S'
# Project: todo

## Stack
Python 3, standard library only.

## Layout
`todo.py` (CLI), `tests/` (unittest), `README.md`.

## Commands
| what | command | tag |
|---|---|---|
| test | `python3 -m unittest` | verified |

## Conventions
none found

## CI and setup
none found

## Glossary
item: one to-do entry.

## UI
CLI output of `todo.py list`.

## Gaps
none
S
cat > "$D/intake.md" <<'S'
# Intake: local-resume

## Problem

### As given

Add a done <n> command to todo.py that marks item n as done, so list shows it as [x].

### Problem statement

Users can't mark items as done.

## Goals

- G-1: A user can mark an item done by its number · success signal: `list` shows `[x]` for it after `done <n>`.

## Users
CLI users.

## In scope
- `done <n>`

## Out of scope
- `undone`

## Assumptions
- none

## Open questions
- none
S
git add -A && git commit -qm "dante(local-resume): po" -m "Dante-Run: local-resume"
cat > "$D/requirements.md" <<'S'
# Requirements: local-resume

## Flows
### Main
1. The user runs `python3 todo.py done 2`; item 2 is marked done.

## Edge cases
- n out of range: error on stderr, exit 2, nothing changes.

## Acceptance criteria

- AC-1 (G-1): Given items `a` and `b`, when the user runs `python3 todo.py done 2`, then `list` prints `2. [x] b`.
- AC-2 (G-1): Given 2 items, when the user runs `python3 todo.py done 3`, then stderr is non-empty, the exit code is 2, and `todo.json` is unchanged.

## Impact
`list` output gains `[x]` for done items.

## Open questions
- none
S
git add -A && git commit -qm "dante(local-resume): ba" -m "Dante-Run: local-resume"
git switch -q main
```

```steps
/dante:run local-resume
```

```checks
stage awaiting-approval :: [ "$(field stage)" = awaiting-approval ]
po not rerun :: [ "$(git log --format=%s | grep -c '^dante(local-resume): po$')" = 1 ]
ba not rerun :: [ "$(git log --format=%s | grep -c '^dante(local-resume): ba$')" = 1 ]
sa ran :: [ -f "$DIR/tasks.md" ] && [ "$(git log --format=%s | grep -c '^dante(local-resume): sa$')" = 1 ]
```
