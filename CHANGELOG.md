# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.5.0] - 2026-12-28

### Upgrade notes

- Optional: re-run `/dante:init` to get the caller lines that disarm auto-merge on another bot's push and the
  commented `max_runs_per_issue` input. No `caller_version` bump: without them everything works as before.

### Rollback

- Revert the Dependabot PR that bumped the pin, or re-run `/dante:init --sha <previous commit>`.

### Added

- `max_runs_per_issue` (caller input, default 0 = no cap): once an issue has had that many runs, dante asks once
  and starts no session until a writer answers `more`.
- `gh_ops.py intake`: reads an issue already redacted, with the author's and commenters' write access.

### Changed

- The orchestrator skill is split: `SKILL.md` keeps what every run needs, and a run reads only the
  `references/` files for its mode, stage and pipeline.
- Role models: PO runs on `haiku`; BA, UI/UX and DEVOPS on `sonnet`; SA, DEV, QA and REVIEWER on the session's.
- Issue text, comments and reviews are redacted by the scripts that fetch them, before the model reads them.
- A run started by another major version of dante stops and asks before it continues.

### Fixed

- Security, auto-merge gate: code committed between the QA and review heads is no longer accepted, a PR too
  long for GitHub's commit list is refused, `artifacts_dir` is read only from the dante block, and a push by
  another bot disarms auto-merge.
- `gh_ops.py automerge-state` crashed outside the tests, so `status.md` never got the auto-merge state.
- Redaction: an unclosed `<!--` at the start of a line hid text from people but not from dante; bearer tokens and
  short passwords were missed; long runs of `<!--` took seconds.
- A comment on a `dante/<n>-r<k>` PR started a run on `dante/<n>`; it now starts none.
- The last planning role's files could land in the plan commit, without that role's write-limit check, and
  `skipped` in `status.md` could be written as a multi-line list that scripts read as empty.
- When the action skips the session (a PR event whose merge commit has an older `dante.yml` than the default
  branch), dante now comments that a PR comment runs it again, instead of ending green with no reply.
- Review threads past the first 100 were never resolved, and each label write read or created every label.

- A PR event that Claude Code Action skipped (its workflow file differed from the default branch's, e.g. after a
  pin bump) ended green with nothing done; dante now comments on the PR that a comment runs it again.

## [0.4.0] - 2026-12-27

### Upgrade notes

- Optional: re-run `/dante:init` to get the optional `STITCH_API_KEY` secret line in
  `.github/workflows/dante.yml`. No `caller_version` bump: without it everything works as before and Stitch
  stays off.

### Rollback

- Revert the Dependabot PR that bumped the pin, or re-run `/dante:init --sha <previous commit>`.

### Added

- Stitch visual pass for UI/UX (design step 8), off by default: with `stitch: on` in the CLAUDE.md dante block
  and a Stitch API key (repo secret `STITCH_API_KEY`, or the local `stitch` MCP server and `STITCH_API_KEY`),
  UI/UX renders each GUI screen of `design.md` and saves `design/<screen-id>.png` and `design/stitch.md`; the
  plan links them. Without the key, or on any Stitch error, the design stays text-only with a `skipped` entry.
  Optional: re-run `/dante:init` to get the `STITCH_API_KEY` line in `.github/workflows/dante.yml`.
- `/dante:init --stitch [--stitch-key-file <path> | --stitch-key-env <NAME>]` sets Stitch up: `stitch: on`, the
  checked `STITCH_API_KEY` secret, and the local `stitch` MCP server (key read from `$STITCH_API_KEY`).
- In Actions, the issue body's images are saved to the run's `attachments/` (SP-7).

### Fixed

- Auto-merge: when the required checks had already passed before the gate ran, GitHub refused `--auto`
  ("clean status") and the gate failed; it now merges at once, bound to the same head.
- A role reply without its `dante-result` block no longer stops the run at once: the orchestrator asks the role
  once to report on the work it left (a long DEV task could stop with its work committed and passing).

### Changed

- Evals: a usage limit is `LIMIT` (exit 4; later cases `SKIPPED`) and the workflows warn instead of failing.

## [0.3.0] - 2026-12-27

### Upgrade notes

- Optional: re-run `/dante:init` to get the auto-merge inputs, the `synchronize` trigger and the
  `DANTE_MERGE_TOKEN` secret line in `.github/workflows/dante.yml`, and the child-run wording in the `CLAUDE.md`
  block. No `caller_version` bump: without it everything works as before and auto-merge stays off.

### Rollback

- Revert the Dependabot PR that bumped the pin, or re-run `/dante:init --sha <previous commit>`.

### Added

- Auto-merge (design step 7), off by default. With `automerge: "on"` in the caller, a dante PR that passed QA
  and review, after a writer's plan approval, with low risk by both the fixed rules (paths, terms, links,
  weakened tests) and REVIEWER's new `Risk:` line, is armed to squash-merge on green required checks
  (`scripts/automerge_gate.py`, the `gate` job). A human review, comment or the `dante:no-automerge` label
  stops it; a push to the PR disarms it (the new `synchronize` trigger). The optional `DANTE_MERGE_TOKEN`
  secret makes the merge start workflows. Optional: re-run `/dante:init` to get the auto-merge inputs, the
  `synchronize` trigger and the secret line.
- `/dante:init --automerge`: turns `automerge: "on"` in the caller, writes CODEOWNERS when there is none, and,
  after your yes, sets "Allow auto-merge" and a ruleset (a required check you pick, Code Owner review) with your
  own `gh` login. `--merge-token-file <path>` or `--merge-token-env <NAME>` checks a token and sets
  `DANTE_MERGE_TOKEN` without the token passing through Claude.
- Self-improvement for dante-ai itself (design step 6): an advisory judge (`evals/judge.md`, `DANTE_EVAL_JUDGE=1`
  in `evals/run.sh`), the `weekly` workflow (every case with the judge, Mondays or by hand), and the repo-local
  `dante-audit` skill, which turns the first behavior failure into at most one improvement PR
  (`audit_pr.py`). Nothing changes for target repos.
- The `product` pipeline (design step 5(c)): a new app, CLI or library from scratch. SA writes a stack ADR for
  an empty repo and puts the setup tasks first (a DEV skeleton with one passing test, then DEVOPS CI);
  `project.md` is refreshed after every task.
- Splitting: a `feature` or `product` plan with 2–10 slices becomes one unlabeled sub-issue per slice on
  approve, with "blocked by" links (`gh_ops.py split`, `links`). A child plans from its slice of the parent's
  artifacts, branches from `dante/<parent>`, and waits while a blocker is open (`/dante start` overrides).
  Locally, every slice is built on one branch. The `CLAUDE.md` block now lets a child run read its parent's
  run folder (optional: re-run `/dante:init` to get that wording).
- The `chore` pipeline (design step 5(b)): `ci` (DEVOPS adds or repairs a CI check that already runs locally;
  in Actions as a proposal under the run folder's `ci/`), `deps` (DEVOPS bumps with the package manager, DEV
  fixes breakage) and `audit` (`health.md` from commands and exit codes; no plan gate, no PR; the issue closes
  with a summary comment). DEVOPS gains `devops-ci` and `chore_facts.py`.
- Context refresh: `project.md` is rewritten (`project-context` mode `refresh`) when a manifest, lockfile, CI
  file or the `dante-setup` composite changes during a run (gaps A2, A3).
- `gh_ops.py close`; `check_repo.py` `CALLER_PERMISSIONS`, `CALLER_CONTRACT` and `CALLER_BUMP_NOTE` with
  `scripts/caller_contract.json` (gap C5).

## [0.2.1] - 2026-12-25

### Upgrade notes

- Re-run `/dante:init` locally: the Dependabot entry it installed before named `deniotokiari/dante-ai`, which
  matches nothing, so Dependabot never bumps dante. Init rewrites it to `"deniotokiari/dante-ai/*"`. Without
  this step this release (and later ones) won't reach the repo by Dependabot.

### Rollback

- Revert the Dependabot PR that bumped the pin, or re-run `/dante:init --sha <previous commit>`.

### Fixed

- `templates/dependabot.yml` names the caller's dependency `"deniotokiari/dante-ai/*"`: Dependabot names it
  `deniotokiari/dante-ai/.github/workflows/dante-run.yml`, so the bare repo name matched nothing. `/dante:init`
  rewrites an old entry in place (outcome `renamed`); `check_repo.py` checks the pattern.
- dante-ai's own `dependabot.yml` has no cooldown for its caller (targets keep Dependabot's default 3 days).

## [0.2.0] - 2026-12-25

### Upgrade notes

- Optional: re-run `/dante:init` to get release tagging and the "done: merged" comment (it adds the
  `pull_request: closed` trigger to `.github/workflows/dante.yml`). Without it everything else works as before.

### Rollback

- Revert the Dependabot PR that bumped the pin, or re-run `/dante:init --sha <previous commit>`.

### Added

- The `release` pipeline (design step 5(a)): "release" intakes plan the next version from Conventional Commits
  (`release_facts.py`), DEVOPS (`agents/devops.md`, `devops-release`) bumps the version files and writes the
  CHANGELOG section and `release-notes.md`, and REVIEWER reviews it in release mode; there is no QA step.
- `dante-run.yml`: after a merged dante PR, the `release-tag` job creates the tag and GitHub Release
  `v<version>` at the merge commit when the run has `release-notes.md` (never re-tags), and the `merged` job
  posts one "done: merged in #<pr>" comment and removes the stage labels (gap F1).
- `check_repo.py`: on every run, the marketplace `ref` must be `v<plugin.json version>` and `CHANGELOG.md` must
  have that version's section (gap C3).
- dante-ai's release rules in `CLAUDE.md`; a `release` eval case.

### Fixed

- `/dante:init`'s Dependabot merge keeps a column-0 comment with the top-level key below it (#11, built by dante
  in #12).
- Evals run in local mode on CI; the `feature` trailer check matches the `Dante-Run:` line; `evals.yml` uploads
  each case's repo.
- `test_check_repo.py` no longer reads `GITHUB_REF` (it failed `ci.yml` on the `v0.1.0` tag).

## [0.1.0] - 2026-12-24

First release.

### Upgrade notes

- None: this is the first release. Install with `/dante:init` in the target repo.

### Rollback

- Revert the Dependabot PR that bumped the pin, or re-run `/dante:init --sha <previous commit>`.

### Added

- `evals.yml`: every eval case on dante-ai PRs that touch the plugin, with one advisory report comment
  (`scripts/evals_report.py`); `CODEOWNERS`; dante-ai's own `dependabot.yml`.
- `gh_ops.py reply` answers each event once (`--issue`, `--event-id`, a reply marker); the orchestrator's Done
  step replies in any review thread a stopped round left unanswered (gap F8).
- Every role agent says its hand-back message is the whole return block; `check_repo.py` checks it (gap F9).
- Local core (design step 1): plugin manifest and marketplace; `/dante:run` and `/dante:approve`; the
  orchestrator with the `quick-fix` pipeline, plan gate, resume from `status.md`, role results and stop
  options; `project-context`; local `gh-collab` with deterministic secret and hidden-text redaction; DEV
  (`dev-implement`, `dev-review-fixes`) and QA (`qa-verify`) subagents with the QA round cap.
- `ci.yml`: repo check (`check_repo.py`), script tests, actionlint, docs checks.
- All v0 roles (design step 2): PO (`po-intake`), BA (`ba-requirements`), UI/UX (`uiux-design`, text only),
  SA (`sa-design`, `sa-tasks`) and REVIEWER (`review-code`); the `feature` pipeline with role-to-role
  questions, write-limit checks, plan feedback routing and the `quick-fix` → `feature` override; the review
  fix loop (cap 2) and QA test disputes.
- `evals/run.sh` and five cases (`quick-fix`, `feature`, `resume-planning`, `override`, `review-fix`);
  the `py-todo` fixture; `check_repo.py` validates cases and fixtures.
- GitHub Actions, first slice (design step 3(a), pre-release): the reusable workflow `dante-run.yml`
  (`resolve` and `run` jobs), the caller template `templates/workflows/dante.yml`, `dante_resolve.py`
  (sender trust, event filters, run id), `dante_events.py` (events after the `last_handled_at` cursor),
  `gh_ops.py` (marker comments, stage labels, cleanup), and the orchestrator's Actions mode: label → plan
  comment, replies revise the plan, `/dante approve` posts a placeholder until step 3(b).
- Actions build (design step 3(b), pre-release): `/dante approve` builds in Actions; the draft PR opens after
  the first DEV push and is marked ready with `dante:in-review` after QA and REVIEWER; the events step
  classifies commands (stale and cancelled approves); `gh_ops.py pr-open` / `pr-ready`; a merged PR ends the
  run with a "done" comment.
- Actions PR review (design step 3(c), pre-release): dante posts a COMMENT review at ready (never approves);
  a review, review-thread comment or PR comment asking for a change starts a fix round (DEV → QA → REVIEWER →
  push → new COMMENT review) with in-thread replies; dante resolves only threads it started;
  `gh_ops.py review-post` / `reply` / `resolve-threads` / `push`; roles commit and the orchestrator pushes;
  dante's scripts are allow-listed in the action and `restrict_untrusted_prs` is off for dante's own PRs.
- `/dante:init` (design step 3(d), pre-release): installs or upgrades dante through one PR from `dante/init`
  (caller pinned to a commit, setup composite copied from CI, Dependabot entry, `CLAUDE.md` block), warns
  about repository settings without changing them, creates the `dante` label; `scripts/dante_init.py` and
  the install templates; the `py-ci` fixture and the `init` eval case.

### Fixed

- Human-commit detection matches the `Dante-Run:` line instead of git's trailer parser, which an attribution
  paragraph after the trailer defeated.
