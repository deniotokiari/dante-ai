---
name: project-context
description: Writes the project summary (project.md) for a dante run. Use only when the dante orchestrator calls it inside a dante run.
---

# project-context

Write `<dir>project.md` (`<dir>` = the run's artifact folder, given by the orchestrator) from
`templates/project.md` in this skill's directory. If `project.md` already exists, reuse it and stop, unless
the orchestrator asks for mode `refresh`.

**Mode `refresh`** (design 5.3 Context refresh, gap A2): the orchestrator found that a manifest, lockfile, CI
file or the `dante-setup` composite changed since `project.md` was written, and gives the changed paths. Rewrite
only the sections those paths feed: **Stack**, **Commands** (re-tag each command by the rules below), **CI and
setup**, and the matching **Gaps** lines. Keep **Layout**, **Conventions**, **Glossary** and **UI** as they
are, word for word, unless a changed path proves a line wrong. The same rules and limits apply.

Rules:
- **≤150 lines.** Keep the template's section headings and order. Every section is present; write `N/A` or
  `none found` rather than dropping one.
- Learn the project from its files only: `CLAUDE.md` / `AGENTS.md` at the root (read from the default branch),
  manifests, lockfiles, CI config, README, the folder layout. Never assume a stack. Never read other run
  folders under the artifact root.
- **Commands:** for each of install, test, lint, build and run, give the command and one tag:
  - `verified`: you ran it and it exited 0. Run only test and lint, once each, with a 5-minute limit;
  - `from-CI`: taken from a CI workflow;
  - `guessed`: inferred from files.

  A command that ran and failed is tagged `guessed`, and the failure is noted under Gaps.
- **Conventions:** CLAUDE.md wins over anything you infer.
- An empty repo (no source files) → Stack: "stack to be decided by SA".
- Running commands may create caches (`__pycache__`, `node_modules`, …). If `git status --porcelain` shows
  anything other than `project.md` afterwards, remove the untracked caches you created and leave tracked
  files exactly as they were.
