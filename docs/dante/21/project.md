# Project: dante-ai

## Stack

Claude Code plugin (markdown agents, skills, commands) plus Python 3 scripts using only the standard library.

## Layout

- `.claude-plugin/`: `plugin.json` (version lives only here), `marketplace.json`.
- `commands/`, `agents/`, `skills/<name>/`: plugin content. `scripts/`: repo checks, resolve/events/init scripts with tests.
- `.github/workflows/`: `ci.yml`, `evals.yml`, `dante-run.yml` (reusable), `dante.yml` (own caller). `templates/`: files `/dante:init` writes.
- `evals/`: fixtures, cases, runner. `docs/`: design and decisions; `docs/dante/<id>/` are run records.

## Commands

| what | command | tag |
|---|---|---|
| install | N/A | from-CI |
| test | `python3 -I -m unittest discover -s scripts -p 'test_*.py'` (also skills/gh-collab/scripts, skills/devops-release/scripts) | from-CI |
| lint | `python3 -I scripts/check_repo.py` | from-CI |
| build | N/A | guessed |
| run | N/A | guessed |

## Conventions

CLAUDE.md first: Conventional Commits; version only in `plugin.json`; release rules in CLAUDE.md "Releases"; docs under `docs/` have a YAML header.

## CI and setup

`ci.yml` job `checks` runs check_repo, the three unittest discovers and the docs-garden checks. `evals.yml` runs behavior evals on PRs.

## Glossary

Run, role, pipeline, plan gate, caller (the target's `dante.yml`), pin.

## UI

N/A

## Gaps

Test and lint commands were not run during planning (taken from CI config).
