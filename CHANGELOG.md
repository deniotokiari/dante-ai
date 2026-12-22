# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Local core (design step 1): plugin manifest and marketplace; `/dante:run` and `/dante:approve`; the
  orchestrator with the `quick-fix` pipeline, plan gate, resume from `status.md`, role results and stop
  options; `project-context`; local `gh-collab` with deterministic secret and hidden-text redaction; DEV
  (`dev-implement`, `dev-review-fixes`) and QA (`qa-verify`) subagents with the QA round cap.
- `ci.yml`: repo check (`check_repo.py`), script tests, actionlint, docs checks.
- All v0 roles (design step 2): PO (`po-intake`), BA (`ba-requirements`), UI/UX (`uiux-design`, text only),
  SA (`sa-design`, `sa-tasks`) and REVIEWER (`review-code`); the `feature` pipeline with role-to-role
  questions, write-limit checks, plan feedback routing and the `quick-fix` → `feature` override; the review
  fix loop (cap 2) and QA test disputes.
- `evals/run.sh` and five cases (`quick-fix`, `feature`, `resume-planning`, `override`, `review-fix`);
  the `py-todo` fixture; `check_repo.py` validates cases and fixtures.
- GitHub Actions, first slice (design step 3(a), pre-release): the reusable workflow `dante-run.yml`
  (`resolve` and `run` jobs), the caller template `templates/workflows/dante.yml`, `dante_resolve.py`
  (sender trust, event filters, run id), `dante_events.py` (events after the `last_handled_at` cursor),
  `gh_ops.py` (marker comments, stage labels, cleanup), and the orchestrator's Actions mode: label → plan
  comment, replies revise the plan, `/dante approve` posts a placeholder until step 3(b).
- Actions build (design step 3(b), pre-release): `/dante approve` builds in Actions; the draft PR opens after
  the first DEV push and is marked ready with `dante:in-review` after QA and REVIEWER; the events step
  classifies commands (stale and cancelled approves); `gh_ops.py pr-open` / `pr-ready`; a merged PR ends the
  run with a "done" comment.

### Fixed

- Human-commit detection matches the `Dante-Run:` line instead of git's trailer parser, which an attribution
  paragraph after the trailer defeated.
