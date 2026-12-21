---
name: dev-review-fixes
description: dante DEV handling of a findings list (QA-n, R-n or review threads). Use only inside a dante run, when the dante DEV subagent is given findings.
---

# dev-review-fixes

Input: a findings list from the orchestrator, either the blocking `QA-n` from `<dir>qa-report.md`, `R-n` from
`<dir>review.md`, or PR review threads.

For each item, choose one and record it in `replies:` as `<id>: <outcome>`:
- **fix**: reproduce the finding first (a failing test where possible), fix it, and run the tests. Commit
  with a follow-up commit (never amend or rebase); the body ends with the git trailer line `Dante-Run: <id>`, in one final block with any other trailers (e.g. `Co-Authored-By`; no blank line between them). Reply `fixed in <sha>`.
- **reply with a reason**: the finding is wrong or out of scope. Give the evidence.
- **escalate**: the fix would change an ADR, add a dependency, change data or API shape, or change an `AC-n`.

All `dev-implement` rules apply: never delete, skip or loosen tests or lint rules, never edit QA-authored
tests (listed under "Acceptance tests added" in `qa-report.md`), never write to GitHub, work only on
`dante/<id>`, and push only if `origin` exists. Leave the work tree clean.

Return `done` when every item has an outcome; `escalate` if any item escalates.
