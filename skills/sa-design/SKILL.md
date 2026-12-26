---
name: sa-design
description: dante SA design decisions (architecture.md and ADRs). Use only inside a dante run, when the dante SA subagent is dispatched.
---

# sa-design

Decide how the change is built **in this codebase**, then write `<dir>architecture.md`.

## When an ADR is required

Any of: a new or upgraded dependency; a data-model change; a public API change; a new component; a decision
that is hard to reverse. Otherwise `architecture.md` is one line: `No architectural change: follows <pattern> in <file>`.

## ADRs

One per decision: `## ADR-n: <title>` with **Context**, **Options** (at least two, with trade-offs),
**Decision**, **Consequences**. If `project.md` finds an existing ADR folder, the ADR goes there in the
project's format instead; in this build that is outside your write limit, so write it in `architecture.md`
and add a `docs` task (sa-tasks) to move it.

For an empty repo (the `product` pipeline: the orchestrator passes `chore_facts.py`'s JSON; no manifests and
no source), pick the stack in an ADR: language and version, package manager, test framework, layout; prefer
the standard library and the ecosystem's default tools, and say why in Options. It is confirmed by the human
at the plan gate.

## Checklist (applicable items produce output; the rest on one `N/A: …` line)

Fit the existing architecture (current patterns and libraries; a new dependency needs an ADR) · KISS / YAGNI ·
security (input validation, authz, secrets) · data migrations and backward compatibility · error handling ·
observability · performance hot spots · docs impact.
