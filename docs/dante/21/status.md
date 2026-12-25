---
dante_version: 0.2.0
pipeline: release
reason: intake asks to cut the next release of dante-ai following the CLAUDE.md release rules
stage: in-review
roles_done: [devops, reviewer]
skipped: [po: release, ba: release, uiux: release, sa: release, qa: release]
pr: 22
qa_round: 0
review_round: 1
last_handled_at: 2026-12-25T14:46:14Z 8069059315
parent:
runs: ["2026-12-25 plan", "2026-12-25 build"]
---

## Questions

| Q-n | from | to | question | answer | status |
|---|---|---|---|---|---|

## Deviations
- human-check: canary (design 5.11): pin deniotokiari/dante-sandbox's caller to the release PR head (`/dante:init --sha <head>`), run label -> plan -> approve -> draft PR -> QA/REVIEWER -> COMMENT review -> one human review comment -> fix push; link the sandbox issue in the PR.

