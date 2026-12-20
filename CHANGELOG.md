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
