# Project: dante-ai

## Stack

Python 3 (standard library only) scripts, Markdown skills/agents/commands for a Claude Code plugin, GitHub Actions, bash (evals runner).

## Layout

- `.claude-plugin/`: plugin and marketplace manifests. `commands/`, `agents/`, `skills/<name>/`: plugin content.
- `scripts/`: `check_repo.py`, `dante_resolve.py`, `dante_events.py`, `dante_init.py` with `test_*.py` tests.
- `templates/`: files `/dante:init` writes into targets. `evals/`: fixtures, cases, runner.
- `docs/superpowers/specs/`: design and decisions (active docs). `.github/workflows/`: CI and the dante caller.

## Commands

| what | command | tag |
|---|---|---|
| install | N/A | from-CI |
| test | `python3 -I -m unittest discover -s scripts -p 'test_*.py'` | from-CI |
| lint | `python3 -I scripts/check_repo.py` | from-CI |
| build | N/A | from-CI |
| run | N/A | from-CI |

## Conventions

CLAUDE.md: scripts run as `python3 -I`; Conventional-style subjects; active docs with a YAML header are updated when their `owner_area` changes.

## CI and setup

`ci.yml` job `checks` runs check_repo, both unittest discovers, and docs-garden checks. `evals.yml` runs behavior evals on PRs.

## Glossary

dante run, role (PO/BA/SA/DEV/QA/REVIEWER), plan gate, quick-fix pipeline.

## UI

N/A

## Gaps

Commands were not executed for this summary; taken from CLAUDE.md and CI.
