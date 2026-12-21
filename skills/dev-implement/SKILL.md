---
name: dev-implement
description: dante DEV implementation of a run's tasks. Use only inside a dante run, when the dante DEV subagent is given task IDs.
---

# dev-implement

Execute the given tasks **in order**. Tasks live in `<dir>tasks.md` if it exists, else in `<dir>plan.md`
`## Tasks`. Acceptance criteria live in `<dir>requirements.md` if it exists, else in `plan.md`.

## Per task

1. Read the task line: files, tests, `covers: AC-…`, `done when: …`.
2. **Test first** where the project has tests (`project.md` Commands): write or extend a test that fails for
   the right reason, watch it fail, then implement until it passes. Every behavior change gets a test.
   No test framework → note "no tests available" in the summary, unless a task adds one.
3. Run the `done when` check and the project's test command. Read the output.
4. Tick the task: change its `- [ ]` to `- [x]` (the only edit you may make under `<dir>`).
5. Commit the code, tests and tick together. Follow the project's commit convention (`project.md`
   Conventions; Conventional Commits if used). The body ends with the git trailer line `Dante-Run: <id>`, in one final block with any other trailers (e.g. `Co-Authored-By`; no blank line between them).
   Push only if remote `origin` exists: `git push origin HEAD`.
6. Check that `git status --porcelain` is empty. Remove caches your test runs created if they are untracked.

## When something fails

Reproduce → state one hypothesis → fix → verify. After **3 failed hypotheses** on the same problem, stop and
return `escalate` with what you tried.

## Rules

- Small local deviations from a task are allowed: name each in `summary`. Anything that changes an ADR, adds
  a dependency, changes data or API shape, or changes an `AC-n` → return `escalate` instead.
- Never delete, skip or loosen tests or lint rules. Never edit QA-authored tests (files QA added, named in `qa-report.md`).
- Work only on the current `dante/<id>` branch. Never push to the default branch, force-push, rebase or merge.
- Never write to GitHub (no `gh` writes). Never commit secrets. No unrelated changes, dead or commented-out code.
- Before returning, self-review `git diff <default branch>...HEAD` against the tasks and `AC-n`.
- Return `done` only when every given task is ticked and the tests pass.
