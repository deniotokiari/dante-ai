# dante-ai

Claude Code plugin that runs a software-development lifecycle through roles (PO, BA, UI/UX, SA, DEV,
DEVOPS, QA, REVIEWER), locally and in GitHub Actions.

## Repo state
- Design only: no plugin code yet. Build order is in the design doc, §7 "Build order (v0)".

## Layout
- `.claude/skills/`: skills for developing dante-ai itself (not shipped). Only `docs-garden` exists so far.
- Planned plugin folders (`skills/`, `agents/`, `commands/`, `templates/`, `evals/`) don't exist yet; the full layout is in the design doc, §5.1.

## Commands
- `bash .claude/skills/docs-garden/tests/test_check.sh`: test for the docs checker; must end with PASS
  (the finding lines before it come from test fixtures and are expected).
- Scripts are Python with only the standard library; run them as `python3 -I <script>`.

## Source-of-truth docs

| Doc | Status | Role |
|---|---|---|
| `docs/superpowers/specs/dante-ai-design.md` | active | The design. Read it before changing plugin structure, roles, pipelines or gates. |
| `docs/superpowers/specs/dante-ai-decisions.md` | active | Decision log by revision (why, what was rejected). A design change that takes a decision adds a row. |
## Doc rules

- Every doc under `docs/` (except `docs/dante/**`) starts with a YAML header:
  ```yaml
  ---
  status: active | frozen | superseded | archived
  superseded_by: <path>      # when superseded
  owner_area: [<paths>]      # code this doc describes (active docs)
  updated: YYYY-MM-DD
  ---
  ```
  - `active`: kept current. `frozen`: historical input, never edited. `superseded`: replaced, points to
    `superseded_by`. `archived`: kept for the record only.
- When a change touches a path in an active doc's `owner_area` and changes what the doc says, update
  that doc in the same change and bump `updated`.
- A doc that is replaced is marked `superseded` with `superseded_by`. Never delete a doc without asking.
- Do not create new docs when an active one covers the topic: update it instead.
- `docs/dante/<id>/**` are run artifacts written by dante itself (dogfooding). They are managed by the
  pipeline, not by these rules.
- Claude scratch output (reviews, research, plans) goes to `claude-output/`, which is gitignored and
  disposable. Anything worth keeping from it must be folded into an active doc.
- To audit docs, use the `docs-garden` skill (`.claude/skills/docs-garden/`). Quick check:
  `python3 -I .claude/skills/docs-garden/scripts/check_docs.py` (exit 1 = findings; `NOTE_*` lines are informational).
