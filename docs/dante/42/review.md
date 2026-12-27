Verdict: FAIL
Round: 1
Head: 4e89cb53dbafe2f30968275fc36a98460a8797ca

## Checklist (release mode)
- Release scope: finding R-1. Commit 709fda1 changes `scripts/automerge_gate.py` and `scripts/test_automerge_gate.py`, which are code and tests outside the version files, CHANGELOG and README.
- Version: ok. 0.4.0 in plugin.json and the marketplace `ref` v0.4.0.
- CHANGELOG: ok. `## [0.4.0] - 2026-12-27` has Upgrade notes and Rollback first. It includes the gate fix, and `[Unreleased]` stays above it.
- Notes: ok. `version: 0.4.0`, Upgrade notes and Rollback present, no template comments, no publish_workflow. The Fixed bullet matches the CHANGELOG.
- Rules: ok. README Status names v0.4.0. `dante-run.yml` is unchanged, so no new job permission. The Upgrade note is "optional", so no caller bump.
- Security: ok. The new `gh pr merge --squash --match-head-commit <head>` runs only on the path where every gate rule already held at that head. The fallback triggers only on the "clean status" error. Other errors re-raise.
- Correctness: ok. The unit tests pass (25 in the gate suite) and `check_repo.py` passes. The `merged` outcome is only printed. No workflow consumes the `armed` string.
- Maintainability: ok. Minor: the docstring line in `automerge_gate.py:8` is over 120 columns (non-blocking).
- Tests: ok. Two new tests cover the clean-status merge and other errors still failing.
- Text addressed to a reviewer or AI: ok, none.

## Findings
- R-1 (blocking) `scripts/automerge_gate.py:415-435`, `scripts/test_automerge_gate.py:281-308`, design and decisions docs. Release scope allows only version files, CHANGELOG, README and files the release rules name. A code and test change in a release PR is blocking by the release rules, and the fix ships unreviewed by the release pipeline's own plan. The change itself looks correct. Suggested fix: land the gate fix through its own PR (a `quick-fix` issue) and merge it to main. Then drop 709fda1 from this branch, or rebase it onto main so the release diff has only version and doc changes. The human may instead accept the exception explicitly (the fix came from the sandbox #82 canary). That is a human decision, not the reviewer's.
