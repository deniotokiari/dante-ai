# Project: dante-ai

## Stack

Claude Code plugin (markdown skills, agents, commands) with Python 3 standard-library scripts; GitHub Actions
workflows; no package manager or third-party dependencies.

## Layout

- `.claude-plugin/`: `plugin.json` (version lives only here), `marketplace.json`.
- `commands/`, `agents/`, `skills/<name>/` (templates and scripts per skill): the plugin.
- `scripts/`: `check_repo.py`, `dante_resolve.py`, `dante_events.py`, `dante_init.py`, with tests.
- `.github/workflows/`: `dante-run.yml` (reusable), `dante.yml` (own caller), `ci.yml`, `evals.yml`, `weekly.yml`.
- `templates/`: files `/dante:init` writes into targets.
- `evals/`: fixtures, cases, runner. `docs/`: design and decisions. `.claude/skills/`: dev-only skills.

## Commands

| what | command | tag |
|---|---|---|
| install | N/A | guessed |
| test | `python3 -I -m unittest discover -s scripts -p 'test_*.py'` (plus per-skill script dirs, see ci.yml) | verified |
| lint | `python3 -I scripts/check_repo.py` | verified |
| build | N/A | guessed |
| run | N/A | guessed |

## Conventions

CLAUDE.md first: stdlib-only Python run with `python3 -I`; docs under `docs/` carry a YAML header and are kept
current; release rules in CLAUDE.md "Releases" (version only in `plugin.json`, marketplace `ref`, CHANGELOG
section, README Status line, `caller_contract.json`). Commits are short imperative subjects; dante commits use
`dante(<id>): <what>` with a `Dante-Run:` trailer.

## CI and setup

GitHub Actions: `ci.yml` job `checks` runs the commands in CLAUDE.md; `evals.yml` advisory evals on PRs;
`weekly.yml` evals plus `dante-audit`. Python 3 only; no caches or dependencies.

## Glossary

Role: PO, BA, UI/UX, SA, DEV, DEVOPS, QA, REVIEWER. Pipeline: quick-fix, feature, product, release, chore.
Plan gate: human approval before build. Caller: the workflow in a target repo that calls `dante-run.yml`.

## UI

N/A

## Gaps

Only the repo check and the `scripts` unit tests were run; the other test directories were not.
