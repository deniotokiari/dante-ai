# dante-ai

Claude Code plugin that runs a software-development lifecycle through roles (PO, BA, UI/UX, SA, DEV,
DEVOPS, QA, REVIEWER), locally and in GitHub Actions.

## Repo state
- Design step 1 (local core) is built: `quick-fix` pipeline with DEV and QA, local only. Next is step 2
  (PO, BA, UI/UX, SA, REVIEWER, `feature`, evals). Build order: design doc, §7.

## Layout
- `.claude-plugin/`: `plugin.json` (name `dante`, the only place the version lives) and `marketplace.json`.
- `commands/` (`/dante:run`, `/dante:approve`), `agents/` (role subagents), `skills/<name>/` (flat; each skill
  keeps its own templates and scripts). The orchestrator is a skill run by the main session, never a subagent.
- `scripts/`: `check_repo.py` (manifests, frontmatter, version vs tag) and its test.
- `evals/fixtures/`: tiny sample repos used to check behavior with `claude -p --plugin-dir .`. They have no
  `CLAUDE.md` (design §8 C2).
- `.claude/skills/`: skills for developing dante-ai itself (not shipped): `docs-garden`.
- Planned, not built yet: `templates/`, `evals/cases/`, `.github/workflows/dante-run.yml`; full layout in the design doc, §5.1.

## Commands
- All of these run in `ci.yml` (job `checks`):
  - `python3 -I scripts/check_repo.py`
  - `python3 -I -m unittest discover -s scripts -p 'test_*.py'`
  - `python3 -I -m unittest discover -s skills/gh-collab/scripts -p 'test_*.py'`
  - `bash .claude/skills/docs-garden/tests/test_check.sh`: must end with PASS (the finding lines before it
    come from test fixtures and are expected).
  - `python3 -I .claude/skills/docs-garden/scripts/check_docs.py --informational STALE`
- Scripts are Python with only the standard library; run them as `python3 -I <script>`.
- Behavior check: copy a fixture to a temp dir, `git init` and commit it, then run
  `claude -p --plugin-dir <this repo> --max-turns 80 '/dante:run "<intake>"'` there. Each `claude -p` is a new session.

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
  CI passes `--informational STALE`, so a stale doc doesn't fail the build; the rule above still applies.
