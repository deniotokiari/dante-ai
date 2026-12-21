---
fixture: py-todo
max_turns: 120
---

# resume-answered: a run whose questions are all answered is not stuck at needs-input

Prepared state: PO is done; BA asked a question, the human answered it (`Q-1` is `answered`), and the session
ended before BA re-ran, so `stage` is still `needs-input`. `/dante:run local-answered` with no reply must restore
`planning` and run BA, UI/UX and SA to the plan gate (final review I2).

```setup
git switch -q -c dante/local-answered
D=docs/dante/local-answered; mkdir -p "$D"
cat > "$D/status.md" <<'S'
---
dante_version: 0.1.0
pipeline: feature
reason: adds a new CLI command with several outcomes
stage: needs-input
roles_done: [po]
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
| Q-1 | ba | human | Should `done` on an item that is already done be an error? (default: no) | no: it succeeds and changes nothing | answered |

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
# Intake: local-answered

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
git add -A && git commit -qm "dante(local-answered): po" -m "Dante-Run: local-answered"
git switch -q main
```

```steps
/dante:run local-answered
```

```checks
stage awaiting-approval :: [ "$(field stage)" = awaiting-approval ]
po not rerun :: [ "$(git log --format=%s | grep -c '^dante(local-answered): po$')" = 1 ]
ba ran :: [ -f "$DIR/requirements.md" ] && [ "$(git log --format=%s | grep -c '^dante(local-answered): ba$')" = 1 ]
sa ran :: [ -f "$DIR/tasks.md" ]
answer used :: art requirements.md | grep -qiE 'already done'
```
