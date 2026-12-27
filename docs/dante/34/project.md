# Project: dante-ai

## Stack

Claude Code plugin: Markdown (commands, agents, skills), Python 3 standard library only (scripts, tests with `unittest`), Bash (evals), GitHub Actions workflows.

## Layout

- `.claude-plugin/`: `plugin.json` (version), `marketplace.json`.
- `commands/`, `agents/`, `skills/<name>/`: plugin surface; skills keep their own templates and scripts.
- `scripts/`: `check_repo.py`, `dante_resolve.py`, `dante_events.py`, `dante_init.py`, `automerge_gate.py`, `caller_contract.json`, tests.
- `.github/workflows/`: `dante-run.yml` (reusable), `ci.yml`, `evals.yml`, `weekly.yml`, `dante.yml`. `templates/`: files `/dante:init` writes.
- `evals/`: fixtures, cases, runner. `.claude/skills/`: dev-only skills. `docs/superpowers/specs/`: design and decision log.
- `CHANGELOG.md`, `README.md` (Status line).

## Commands

| what | command | tag |
|---|---|---|
| install | N/A | guessed |
| test | `python3 -I -m unittest discover -s scripts -p 'test_*.py'` (plus the other discover dirs in CLAUDE.md) | from-CI |
| lint | `python3 -I scripts/check_repo.py` | from-CI |
| build | N/A | guessed |
| run | N/A | guessed |

## Conventions

Conventional Commits; dante commits `dante(<id>): <what>` with a `Dante-Run: <id>` trailer. Release rules in CLAUDE.md (version only in `plugin.json`, marketplace `ref`, CHANGELOG sections, README Status line, `caller_contract.json`). Stdlib-only Python run as `python3 -I`.

## CI and setup

`ci.yml` job `checks` runs `check_repo.py`, the unittest discover dirs and the docs-garden checks. `evals.yml` runs eval cases (advisory). Setup: Python 3 only.

## Glossary

PO, BA, UI/UX, SA, DEV, DEVOPS, QA, REVIEWER: dante roles. Caller: the workflow a target repo installs. Gate: plan approval.

## UI

N/A

## Gaps

Test and lint were not run while writing this file (tags are from-CI).
