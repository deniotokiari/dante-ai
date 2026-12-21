---
name: sa-tasks
description: dante SA task breakdown (tasks.md). Use only inside a dante run, when the dante SA subagent is dispatched.
---

# sa-tasks

Write `<dir>tasks.md`: a short intro line, then one line per task, **exactly** in this format:

```
- [ ] T-n <title> | owner: dev|devops | files: <paths> | tests: <test files or "none"> | covers: AC-… | done when: <command, test or AC>
```

## Rules

- Small, ordered **vertical slices**: each task leaves the product working, with its tests.
- **Coverage, both ways:** every non-dropped `AC-n` is covered by ≥1 task; every task covers an `AC-n` or reads
  `covers: enabling` (setup a later task needs). Write the coverage check as a table under `## Coverage`.
- **Docs tasks:** add a task for each user-facing or active project doc the change makes wrong (README, docs
  site, API docs, any doc whose `owner_area` the change touches), `covers:` the `AC-n` it documents.
- `owner: devops` only for CI, build or release files; everything else is `owner: dev`.
- IDs are never renumbered or reused. On a re-run, keep existing `T-n`; a task that goes out of scope stays,
  with ` dropped: <reason>` at the end of its line.
- `## Slices` only when there are more than ~8 tasks or more than one independently releasable slice: each
  `S-n` lists its tasks and `depends on: S-…` (or none).
