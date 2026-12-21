---
name: po-intake
description: dante PO intake (intake.md). Use only inside a dante run, when the dante PO subagent is dispatched.
---

# po-intake

Write `<dir>intake.md` from `templates/intake.md` (this skill's directory).

## Modes

- **first-pass:** from the redacted intake text (given in the prompt) and any `attachments/`. `## Problem` keeps
  the intake text **verbatim** under `### As given`, then your restatement under `### Problem statement`.
- **update:** merge answers or plan-gate feedback in place. Keep `### As given` unchanged. Never renumber `G-n`:
  a goal that goes out of scope stays, marked `dropped: <reason>`, and moves its items to Out of scope.
- **answer:** another role asked you an intent question (given in the prompt). Answer it from the intake and
  `project.md`; update `intake.md` if the answer changes it. If the intake can't answer it, return
  `needs-input` with the question `to: human`.

## Sections (all present; `N/A` rather than dropped)

`Problem` · `Goals` (`G-n: <outcome> · success signal: <observable check>`) · `Users` · `In scope` ·
`Out of scope` · `Assumptions` · `Open questions` · `MoSCoW` (only for the `product` pipeline or >5 in-scope
items: Must / Should / Could / Won't, Musts first) · `User stories` (only for multi-outcome intakes:
"As a … I want … so that …").

## Rules

- **No acceptance criteria.** Those belong to BA.
- **Problem before solution:** keep the user's stated solution and constraints as given; offer alternatives
  only as a question.
- Ask only when a wrong guess would change scope or goals; otherwise write an Assumptions entry. Questions are
  closed, each with a default, ≤5.

## Checklist (walk before returning; applicable items produce output, the rest go on one `N/A: …` line)

- Each `G-n` has an observable success signal.
- Out of scope is as explicit as In scope.
- MoSCoW present if triggered.
- User stories present if triggered.
