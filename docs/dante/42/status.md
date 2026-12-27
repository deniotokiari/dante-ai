---
dante_version: 0.3.0
pipeline: release
reason: the issue asks to cut a named release (0.4.0) of dante-ai
stage: in-review
roles_done: [devops, reviewer]
skipped: [po, ba, uiux, sa, qa]
pr: 43
qa_round: 0
review_round: 1
last_handled_at: 2026-12-27T14:11:57Z 8122300988
parent:
runs: [2026-12-27 plan, 2026-12-27 build]
---

## Questions

| Q-n | from | to | question | answer | status |
|---|---|---|---|---|---|

## Deviations


- human-check: Canary (CLAUDE.md, design 5.11): pin deniotokiari/dante-sandbox caller to this PR head with /dante:init --sha <head>, run label -> plan -> approve -> draft PR -> review -> human comment -> fix push; link the sandbox issue in the PR.
