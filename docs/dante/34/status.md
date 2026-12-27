---
dante_version: 0.2.1
pipeline: release
reason: the intake asks to cut the next dante-ai release (0.3.0)
stage: in-review
roles_done: [devops, reviewer]
skipped: [po, ba, uiux, sa, qa: release]
pr: 35
qa_round: 0
review_round: 1
last_handled_at: 2026-12-27T10:37:50Z 8118249171
parent:
runs: ["2026-12-27 plan", "2026-12-27 build"]
---

## Questions

| Q-n | from | to | question | answer | status |
|---|---|---|---|---|---|

## Deviations

- human-check: Canary (design 5.11), before merging: pin deniotokiari/dante-sandbox caller to the release PR head with `/dante:init --sha <head>` there, then run label -> plan -> `/dante approve` -> draft PR -> QA/REVIEWER -> COMMENT review -> one human review comment -> fix push; link the sandbox issue in the PR.
