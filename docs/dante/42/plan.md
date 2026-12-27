# Plan: 42

## Pipeline

`release`: the issue asks to cut a named release, v0.4.0 (last tag v0.3.0; named version, so no level inference).

## Skipped

- po, ba, uiux, sa, qa: release

## Acceptance criteria

- AC-1 (G-1): the version files say 0.4.0
- AC-2 (G-1): CHANGELOG.md has a [0.4.0] section with the changes since v0.3.0
- AC-3 (G-1): docs/dante/42/release-notes.md has version: 0.4.0, Upgrade notes and Rollback

## Release v0.4.0

Last tag: v0.3.0. Commits going in (9):
- evals: a usage limit is LIMIT (exit 4), skips the rest, and warns instead of failing
- orchestrator: re-ask a role once when its reply has no dante-result block
- gh-collab: download the issue body's images in Actions (SP-7)
- docs: SP-7 and SP-17 results (sandbox #75)
- Step 8: Stitch visual pass for UI/UX (off by default)
- evals: stitch-off case; run.sh uses --strict-mcp-config
- docs: step 8 done, SP-32 result, rev 22 decisions; ci runs the stitch_fetch tests
- init: --stitch sets up Stitch (block line, checked STITCH_API_KEY secret, local server)
- changelog: the result-block re-ask (#37)

Per the issue: no `caller_version` bump; Upgrade notes say "optional: re-run `/dante:init` to get it" (the optional `STITCH_API_KEY` caller line). Also per CLAUDE.md: marketplace `ref` -> `v0.4.0`, README Status line, `scripts/caller_contract.json` `released_caller_version`, a Rollback section, and no new job permission in `dante-run.yml` beyond the template's.

## Must / deferred

- Must: AC-1, AC-2, AC-3
- Deferred: none

## After the merge

a shell job tags v0.4.0 at the merge commit and creates the GitHub Release (Actions, with the `pull_request: closed` trigger); dante never publishes. Human canary check before merging (CLAUDE.md, design 5.11) is a human step.

## Assumptions

- none

## Open questions (defaults)

- none

## Tasks

- [x] T-1 Release files for v0.4.0 | owner: devops | files: .claude-plugin/plugin.json, .claude-plugin/marketplace.json, CHANGELOG.md, README.md, scripts/caller_contract.json, docs/dante/42/release-notes.md | tests: none | covers: AC-1, AC-2, AC-3 | done when: the files say 0.4.0

## Redactions and hidden text

- none

## Author write access

yes (admin)

## Links

- intake: `intake.md` · project: `project.md` · status: `status.md`
