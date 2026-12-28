# Plan: 48

## Pipeline

`release`: the issue asks to cut a new release.

## Version

v0.5.0 (last tag v0.4.0). The release facts say `patch` from the commit subjects, but `[Unreleased]` in
`CHANGELOG.md` lists Added entries (`max_runs_per_issue`, `gh_ops.py intake`), so the minor level fits pre-1.0
practice here (v0.3.0, v0.4.0). Reply with another version to change it.

Commits going in since v0.4.0:
- dante-run: comment when claude-code-action skips the session
- Fix the implementation review's findings
- dante-run: fix the shellcheck notice in the run cap step
- fix: Orchestrator keeps status.md skipped on one flow-style line
- Orchestrator: every planning role gets its own commit, the last one included

## Skipped

- po, ba, uiux, sa: release
- qa: release

## Acceptance criteria

- AC-1 (G-1): the version files say 0.5.0
- AC-2 (G-1): CHANGELOG.md has a [0.5.0] section with the changes since v0.4.0
- AC-3 (G-1): docs/dante/48/release-notes.md has version: 0.5.0, Upgrade notes and Rollback

## Must / deferred

- Must: AC-1, AC-2, AC-3
- Deferred: none

## After the merge

a shell job tags v0.5.0 at the merge commit and creates the GitHub Release (Actions, with the
`pull_request: closed` trigger); dante never publishes

## Assumptions

- The version is 0.5.0 (see Version).

## Open questions (defaults)

- none

## Tasks

- [ ] T-1 Release files for v0.5.0 | owner: devops | files: .claude-plugin/plugin.json, .claude-plugin/marketplace.json, CHANGELOG.md, README.md, scripts/caller_contract.json, docs/dante/48/release-notes.md | tests: none | covers: AC-1, AC-2, AC-3 | done when: the files say 0.5.0

## Redactions and hidden text

- none

## Author write access

yes (deniotokiari; issue label `dante` set)

## Links

- intake: `intake.md` · project: `project.md` · status: `status.md`
