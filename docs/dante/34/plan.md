# Plan: 34

## Pipeline

`release`: the intake asks to cut the next dante-ai release; v0.3.0 (minor: both changes are additions).

## Skipped

- po, ba, uiux, sa, qa: release

## Release

- Version: 0.3.0 (named in the intake; the Conventional Commits level from the facts is `minor`, proposed 0.3.0). Last tag: v0.2.1.
- Commits going in (since v0.2.1, 39): chore pipeline (5(b)), `product` pipeline and splitting (5(c)), self-improvement: judge, `weekly`, `dante-audit` (step 6), auto-merge gate, disarm and push disarm (step 7), and `/dante:init --automerge` with `--merge-token-file` / `--merge-token-env`, plus docs, evals and fixes.
- Release rules: CLAUDE.md "Releases" (version in `plugin.json`, marketplace `ref` `v0.3.0`, CHANGELOG section with Upgrade notes and Rollback, README Status line, `caller_contract.json`).

## Acceptance criteria

- AC-1 (G-1): the version files say 0.3.0
- AC-2 (G-1): CHANGELOG.md has a [0.3.0] section with the changes since v0.2.1
- AC-3 (G-1): docs/dante/34/release-notes.md has version: 0.3.0, Upgrade notes and Rollback

## Must / deferred

- Must: AC-1, AC-2, AC-3
- Deferred: none

## Assumptions

- The Upgrade notes say "optional: re-run `/dante:init`" (the auto-merge inputs, `synchronize` trigger and secret line are optional caller additions; no `caller_version` bump).
- The human canary check (sandbox pin to the release PR head) happens before merge, as CLAUDE.md says.

## Open questions (defaults)

- none

## Tasks

- [ ] T-1 Release files for v0.3.0 | owner: devops | files: .claude-plugin/plugin.json, .claude-plugin/marketplace.json, CHANGELOG.md, README.md, scripts/caller_contract.json, docs/dante/34/release-notes.md | tests: none | covers: AC-1, AC-2, AC-3 | done when: the files say 0.3.0

## After the merge

a shell job tags v0.3.0 at the merge commit and creates the GitHub Release (Actions, with the `pull_request: closed` trigger); dante never publishes.

## Redactions and hidden text

- none

## Author write access

yes (deniotokiari, issue author; no events from writers yet, to be confirmed by the events file at approval)

## Links

- intake: `intake.md` · project: `project.md` · status: `status.md`
