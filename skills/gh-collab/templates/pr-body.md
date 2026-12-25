<!-- dante PR body (design 5.4). Fill every section; write "none" or "pending" rather than dropping one.
     With a target PR template (.github/pull_request_template.md), its text comes first, then these sections. -->
## Summary

<what changed and why, 1–3 sentences>

Closes #<n>

## Plan and artifacts

- [plan.md](<dir>plan.md)
- <each other artifact on the branch: intake.md, requirements.md, design.md, architecture.md, tasks.md, qa-report.md, review.md>

## Acceptance criteria

- AC-1: <PASS | FAIL | pending> — <one line> (from qa-report.md; `release`: from review.md)

## Human check

<human-check items from qa-report.md and the `human-check:` Deviations lines from DEVOPS (`release`: only those), or "none">

## Deviations

<the Deviations log from status.md, or "none">

## Open review findings

<open blocking R-n when the review cap was hit, or "none">

## CI files to move

<each file under <dir>ci/ as "`<dir>ci/<p>` → `.github/<p>`": move it and delete the copy in the same commit, then comment on the PR so dante re-runs QA and the review; or "none">

## Risk

auto-merge: off (not in this dante version)
