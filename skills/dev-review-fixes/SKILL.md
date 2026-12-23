---
name: dev-review-fixes
description: dante DEV handling of a findings list (QA-n, R-n or review threads). Use only inside a dante run, when the dante DEV subagent is given findings.
---

# dev-review-fixes

Input: a findings list from the orchestrator, either the blocking `QA-n` from `<dir>qa-report.md`, `R-n` from
`<dir>review.md`, or PR review threads.

For PR review events the `<item>` is the one given at the start of each line (a review comment's thread
root, or the event id); several comments in one thread share one `replies:` entry. (`<item>` is never the run
id: the `Dante-Run:` trailer always carries the run id.)

For each item, choose one and record it in `replies:` as `<item>: <outcome>`:
- **fix**: reproduce the finding first (a failing test where possible), fix it, and run the tests. Commit
  with a follow-up commit (never amend or rebase); the body ends with the git trailer line `Dante-Run: <id>`, in one final block with any other trailers (e.g. `Co-Authored-By`; no blank line between them). Reply `fixed in <sha>`.
- **reply with a reason**: the finding is wrong or out of scope. Give the evidence.
- **escalate**: the fix would change an ADR, add a dependency, change data or API shape, or change an `AC-n`.
- **dispute** (only for a finding about a QA-authored test): the test is wrong, e.g. it asserts behavior no
  `AC-n` asks for. Reply `QA-n: dispute: <reason with evidence>`. Never edit the test: the orchestrator re-runs
  QA with your dispute, and QA corrects its test or keeps it with its reason.

All `dev-implement` rules apply: never delete, skip or loosen tests or lint rules, never edit QA-authored
tests (listed under "Acceptance tests added" in `qa-report.md`), never write to GitHub, work only on
`dante/<id>`, and never push (the orchestrator pushes after you return). Leave the work tree clean.

Return `done` when every item has an outcome (a dispute is an outcome); `escalate` if any item escalates.
