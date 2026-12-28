---
dante_version: 0.4.0
pipeline: release
reason: the issue asks to cut a new release
chore_kind:
stage: in-review
roles_done: [devops, reviewer]
skipped: [po, ba, uiux, sa, qa]
pr: 49
automerge: off
qa_round: 0
review_round: 1
last_handled_at: 2026-12-28T21:16:17Z 8164559320
parent:
slice:
children:
split:
runs: ["2026-12-28 plan", "2026-12-28 build", "2026-12-28 review round"]
---

## Questions

| Q-n | from | to | question | answer | status |
|---|---|---|---|---|---|

## Deviations
- human-check: Canary (design 5.11): run `/dante:init --sha <release PR head>` in deniotokiari/dante-sandbox, then label -> plan -> `/dante approve` -> draft PR -> QA/REVIEWER -> COMMENT review -> one human review comment -> fix push; link the sandbox issue in the PR.
- human-check: Confirm dante-run.yml adds no job permission that templates/workflows/dante.yml does not grant.
