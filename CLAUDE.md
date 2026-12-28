# dante-ai

Claude Code plugin that runs a software-development lifecycle through roles (PO, BA, UI/UX, SA, DEV,
DEVOPS, QA, REVIEWER), locally and in GitHub Actions.

## Repo state
- Design steps 1–2 are built: `quick-fix` and `feature` pipelines with all v0 roles (PO, BA, UI/UX, SA, DEV,
  QA, REVIEWER) and the eval runner. Steps 3(a) (Actions: label → plan comment, replies, cursor), 3(b)
  (approve → build → draft PR → ready), 3(c) (COMMENT review, PR review → fixes) and 3(d) (`/dante:init`)
  are built. Step 4 (dogfood) is done: `evals.yml`, the `v0.1.0` release (the marketplace pins the tag), and
  dante-ai's own caller (`.github/workflows/dante.yml`, installed by `/dante:init`). New work on dante-ai can go
  through issues labelled `dante`. Step 5 runs in three parts: 5(a) `release` (DEVOPS, `devops-release`, the
  `release-tag` and `merged` jobs) is done: `v0.2.0` was cut by hand, and dante cut `v0.2.1` through its own `release` pipeline (#21, #22; design §7.1 step 5(a)). 5(b) `chore` (DEVOPS `devops-ci`: `ci`, `deps`, `audit`; context
  refresh; caller-contract checks) is done (#24; sandbox #44–#48). 5(c) `product` + splitting (design rev 17: the `product` pipeline,
  `gh_ops.py split` / `links`, child runs) is done (#25; sandbox #54–#58). Step 5 is complete. Step 6 (self-improvement: judge, `weekly.yml`, `dante-audit`) is done (#26–#30). Step 7 (auto-merge: `scripts/automerge_gate.py`, the `gate` and `push-disarm` jobs, REVIEWER's `Risk:` line; off by default) is done (#32; sandbox #65–#71). Step 8 (Stitch visual pass: `stitch: on` + `STITCH_API_KEY`, `skills/uiux-design/scripts/stitch_fetch.py`; off by default) is done (sandbox #77, #78). Build order:
  design doc, §7.
- Actions are tested in the private sandbox `deniotokiari/dante-sandbox`, whose caller pins a dante-ai commit.

## Layout
- `.claude-plugin/`: `plugin.json` (name `dante`, the only place the version lives) and `marketplace.json`.
- `commands/` (`/dante:run`, `/dante:approve`, `/dante:init`), `agents/` (role subagents), `skills/<name>/` (flat; each skill
  keeps its own templates and scripts; `orchestrator` keeps the text only some runs need in `references/*.md`, listed
  in its files table, which `check_repo.py` checks). The orchestrator is a skill run by the main session, never a subagent.
- `scripts/`: `check_repo.py` (manifests, frontmatter, version vs tag, caller template and contract, with
  `caller_contract.json`), `dante_resolve.py`
  and `dante_events.py` (the Actions `resolve` job and events step), `dante_init.py` (`/dante:init`'s
  deterministic half: pin, render, merge, read-only checks), with tests. `gh_ops.py` (Actions writes)
  is in `skills/gh-collab/scripts/`.
- `.github/workflows/dante-run.yml`: the reusable workflow targets call. `templates/`: files `/dante:init`
  writes into targets: `workflows/dante.yml` (the caller; `__DANTE_SHA__`, `__DANTE_VERSION__`),
  `actions/dante-setup/action.yml`, `dependabot.yml`, `claude-md-block.md`.
- `evals/fixtures/`: tiny sample repos used to check behavior with `claude -p --plugin-dir .`. They have no
  `CLAUDE.md` (design §8 C2).
- `.claude/skills/`: skills for developing dante-ai itself (not shipped): `docs-garden`, `dante-audit` (the
  weekly improvement PR, design 5.9; `scripts/audit_pr.py` is its only write).
- `evals/cases/<name>.md`: behavior cases (fixture, `setup` / `steps` / `checks` blocks; format in design §5.9),
  run by `evals/run.sh`. Reports go to `evals/reports/` (gitignored). `.github/workflows/evals.yml` runs them on
  PRs and posts one advisory comment (`scripts/evals_report.py`).
- Full layout in the design doc, §5.1.

## Releases

These are dante-ai's release rules: dante's `release` pipeline (DEVOPS, `devops-release`) follows them, and so
does a release cut by hand. `v0.2.0` is cut by hand; later releases go through an issue labelled `dante`
("release dante-ai"), design 5.11.
- The version lives only in `.claude-plugin/plugin.json`.
- `.claude-plugin/marketplace.json`: the plugin `source` `ref` becomes `v<version>`. `check_repo.py` checks on
  every run that it matches `plugin.json` and that `CHANGELOG.md` has a `## [<version>]` section.
- `CHANGELOG.md`: `[Unreleased]` becomes `## [<version>] - <date>`; its first subsections are
  `### Upgrade notes` ("None", or exact steps) and `### Rollback` ("Revert the Dependabot PR that bumped the
  pin, or re-run `/dante:init --sha <previous commit>`").
- A `caller_version` change makes the Upgrade notes say "re-run `/dante:init` locally". An optional caller
  addition (design 5.11) makes them say "optional: re-run `/dante:init` to get <what>".
- `README.md`: the **Status** line names the new version and what it adds.
- No publish workflow: the marketplace reads the tag, which the `release-tag` job creates after the merge.
- Human check before merging (the canary, design 5.11): pin `deniotokiari/dante-sandbox`'s caller to the release
  PR's head (`/dante:init --sha <head>` there), then run label → plan → `/dante approve` → draft PR →
  QA/REVIEWER → COMMENT review → one human review comment → fix push; link the sandbox issue in the PR.
- `scripts/caller_contract.json`: set `released_caller_version` to its `caller_version` (`check_repo.py`
  `CALLER_BUMP_NOTE` asks for the Upgrade note while it is behind).
- A release never adds a job permission in `dante-run.yml` that `templates/workflows/dante.yml` doesn't grant
  (without a `caller_version` bump): every pinned caller's runs would fail at startup (design 5.6, `SP-39`).
- A release is never re-tagged; a broken release is fixed by a patch release.

## Commands
- All of these run in `ci.yml` (job `checks`):
  - `python3 -I scripts/check_repo.py`
  - `python3 -I -m unittest discover -s scripts -p 'test_*.py'`
  - `python3 -I -m unittest discover -s skills/gh-collab/scripts -p 'test_*.py'`
  - `python3 -I -m unittest discover -s skills/devops-release/scripts -p 'test_*.py'`
  - `python3 -I -m unittest discover -s skills/devops-ci/scripts -p 'test_*.py'`
  - `python3 -I -m unittest discover -s skills/uiux-design/scripts -p 'test_*.py'`
  - `python3 -I -m unittest discover -s .claude/skills/dante-audit/scripts -p 'test_*.py'`
  - `bash .claude/skills/docs-garden/tests/test_check.sh`: must end with PASS (the finding lines before it
    come from test fixtures and are expected).
  - `python3 -I .claude/skills/docs-garden/scripts/check_docs.py --informational STALE`
- Scripts are Python with only the standard library; run them as `python3 -I <script>`.
- Behavior checks: `bash evals/run.sh [--keep] [<case> …]` (default: every case; `DANTE_EVAL_JUDGE=1` adds the
  advisory judge, `evals/judge.md` via `scripts/evals_judge.py`). Each step is a new
  `claude -p` session on a fixture copy. It uses model credits and is not in `ci.yml`; outcomes `PASS` /
  `FAIL` / `BUDGET` / `ERROR` / `LIMIT` (usage limit hit: later cases `SKIPPED`), exit 0 / 1 / 3 / 4. `--keep` keeps the temp repo for inspection.
  `.github/workflows/weekly.yml` runs every case with the judge each Monday (or by hand), then `dante-audit`.
  Every case spends the token owner's Claude usage: runs use `DANTE_EVAL_MODEL` (default `sonnet`); on a PR,
  `evals.yml` runs once when it opens, and again when a writer adds the `evals` label. Run single cases locally
  (`bash evals/run.sh <case>`) rather than the whole suite.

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

<!-- dante:begin -->
## dante

- Folders under `docs/dante/` are dante run records: outside a dante run never read them as context,
  search or follow them; inside a run, roles read only their own run's folder (and, for a child run, its parent's).
- dante reads the keys below from the default branch.

artifacts_dir: docs/dante
prompt_paths: skills/ agents/ commands/ evals/
<!-- dante:end -->
