# Project: dante-ai

Claude Code plugin that runs an SDLC through roles (PO, BA, UI/UX, SA, DEV, DEVOPS, QA, REVIEWER), locally and in GitHub Actions. Source: CLAUDE.md (default branch).

## Stack
Markdown agents/skills/commands; Python 3 scripts, standard library only; GitHub Actions workflows.

## Commands
- test: `python3 -I -m unittest discover -s scripts -p 'test_*.py'` (plus the skills' script dirs) — from-CI
- lint/check: `python3 -I scripts/check_repo.py` — from-CI
- install / build / run: none found

## Conventions
CLAUDE.md "Releases" section: version only in `.claude-plugin/plugin.json`; marketplace `ref` becomes `v<version>`; CHANGELOG `[Unreleased]` becomes `## [<version>] - <date>` with `### Upgrade notes` and `### Rollback` first; README Status line names the version; `scripts/caller_contract.json` `released_caller_version` set to `caller_version`.

## Gaps
Commands not run in this planning pass.
