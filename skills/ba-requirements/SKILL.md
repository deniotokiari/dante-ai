---
name: ba-requirements
description: dante BA requirements and acceptance criteria (requirements.md). Use only inside a dante run, when the dante BA subagent is dispatched.
---

# ba-requirements

Write `<dir>requirements.md` from `templates/requirements.md` (this skill's directory). You are the **sole
author** of acceptance criteria.

## Steps

1. Read `intake.md` (goals, scope) and `project.md` (glossary, current behavior). For an existing product,
   read the code paths the change touches, to describe current behavior correctly.
2. **Flows:** main, alternative and error flows, at the behavior level (no screens: those belong to UI/UX).
3. **Edge cases** — walk this list and note each that applies: empty or missing input; limits and boundaries;
   invalid input; permissions and roles; concurrency; failure of external dependencies; first run vs existing data.
4. **Acceptance criteria:** one list item each, exactly
   `- AC-n (G-m): Given <context>, when <action>, then <observable result with concrete data>.`
   One observable behavior per `AC-n`. Non-functional requirements (performance, security, privacy,
   accessibility, compatibility) are `AC-n` with a measurable threshold, or an open question.
5. **Impact** (existing products only): affected behavior, data and users; each impact risk becomes a
   regression `AC-n`.
6. **Traceability check:** every in-scope `G-n` has ≥1 `AC-n`, and every `AC-n` cites a `G-n`.

## Rules

- **IDs are never renumbered or reused.** On a re-run, keep existing IDs. A criterion that goes out of scope
  stays in the list with ` dropped: <reason>` at the end of its line. New criteria take the next free number.
- An `AC-n` may refine an in-scope goal (edge case, error flow, NFR). Anything that **widens** scope becomes a
  question `to: po` instead.
- Use the project's domain terms (`project.md` glossary); define new ones under `## Glossary`.
- Ask only when a wrong guess would change scope or the plan; otherwise add an Assumptions entry.

## Checklist (applicable items produce output; the rest on one `N/A: …` line)

BDD criteria with concrete data · edge-case list walked · NFRs considered · traceability both ways · glossary terms.
