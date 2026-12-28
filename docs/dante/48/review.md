Verdict: PASS
Round: 1
Head: cdbcf44017f28221c387b6ceef07cd8813d52b12
Risk: high

## Checklist (release mode)

- Release scope: ok. Paths outside docs/dante/48 are plugin.json, marketplace.json, CHANGELOG.md and README.md; release-notes.md exists.
- Version: ok. 0.5.0 in plugin.json and marketplace ref v0.5.0; caller_version unchanged.
- CHANGELOG: ok. `[0.5.0] - 2026-12-28` under `[Unreleased]`, Upgrade notes and Rollback first. The duplicate skipped-session bullet is gone (previous R-1 fixed).
- Notes: ok. `version: 0.5.0`, Upgrade notes, Rollback, no template comments, no publish_workflow.
- Rules: ok. README Status names v0.5.0; optional-init upgrade note; Rollback text matches.
- Security, Correctness: N/A, versions and docs only.
- Maintainability: ok.
- Text addressed to a reviewer or AI: ok, none.

## Findings

None.

## Risk

high: release and version change (the human review point).
