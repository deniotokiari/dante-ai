# Plan: 21

## Pipeline

`release`: intake asks to cut the next release of dante-ai following the CLAUDE.md release rules.

Version: **0.2.1** (patch; Conventional Commits since v0.2.0 hold a `fix(init)`, `ci` and `test` change and no breaking change). Last tag: v0.2.0.

Commits going in:
- ci(dependabot): no cooldown for dante-ai's own caller
- chore(deps): Bump deniotokiari/dante-ai/.github/workflows/dante-run.yml
- fix(init): Dependabot entry names deniotokiari/dante-ai/* (SP-15, F7)
- test(evals): init check takes the quoted dante-ai/* name; feature ids check counts AC definitions only
- dante(init): upgrade dante to v0.2.0

## Skipped

- po, ba, uiux, sa, qa: release

## Acceptance criteria

- AC-1 (G-1): the version files say 0.2.1
- AC-2 (G-1): CHANGELOG.md has a [0.2.1] section with the changes since v0.2.0
- AC-3 (G-1): docs/dante/21/release-notes.md has version: 0.2.1, Upgrade notes and Rollback

## Must / deferred

- Must: AC-1, AC-2, AC-3
- Deferred: none

## Assumptions

- Version 0.2.1 as proposed from commit levels; reply to change it.
- Release rules from CLAUDE.md apply (plugin.json, marketplace.json ref, CHANGELOG, README Status line).

## Open questions (defaults)

- none

## Tasks

- [ ] T-1 Release files for v0.2.1 | owner: devops | files: .claude-plugin/plugin.json, .claude-plugin/marketplace.json, CHANGELOG.md, README.md, docs/dante/21/release-notes.md | tests: none | covers: AC-1, AC-2, AC-3 | done when: the files say 0.2.1

## After the merge

A shell job tags v0.2.1 at the merge commit and creates the GitHub Release (Actions, with the `pull_request: closed` trigger); dante never publishes.

## Redactions and hidden text

- none

## Author write access

yes (issue author is the repository owner; no non-writer text used)

## Links

- intake: `intake.md` · project: `project.md` · status: `status.md`
