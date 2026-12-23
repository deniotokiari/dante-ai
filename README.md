# dante-ai

A Claude Code plugin (`dante`) that runs a software-development lifecycle through roles (PO, BA, UI/UX,
SA, DEV, DEVOPS, QA, REVIEWER), locally and, later, in GitHub Actions. It takes an intake (text or a GitHub
issue), picks the smallest pipeline that fits, stops for your approval of the plan, and drives the change to a
QA-verified branch.

**Status:** pre-release. Built so far, local only (design steps 1–2): the `quick-fix` pipeline and the
`feature` pipeline, with all v0 roles (PO, BA, UI/UX, SA, DEV, QA, REVIEWER). DEVOPS, the other pipelines,
GitHub Actions and `/dante:init` come in later steps. See [the design](docs/superpowers/specs/dante-ai-design.md), §7.

## Use it locally (before the first release)

```bash
claude --plugin-dir /path/to/dante-ai
```

In the target repo (clean work tree, at least one commit):

- `/dante:run "<what to change>"` starts a run on branch `dante/local-<slug>` and stops at the plan gate.
- `/dante:run #123` starts a run from GitHub issue 123 (read with `gh`; nothing is written to GitHub locally).
- `/dante:approve <id>` approves the plan; DEV builds it, QA verifies it and REVIEWER reviews it (with up to one
  fix round), and the run ends at `in-review`.
- For a `feature` intake, PO, BA, UI/UX (when the change has a user-facing surface) and SA write the plan
  before the gate. Plan feedback re-runs the earliest affected role; "use the feature pipeline" switches a
  `quick-fix` run over.
- `/dante:run <id> "<reply>"` answers questions, gives plan feedback, or picks `retry` / `re-plan` / `stop` / `more` after a stop.

All state lives in `docs/dante/<id>/` on the run's branch (`status.md`, `plan.md`, `qa-report.md`, …), so a
run resumes in any new session. dante never pushes to your default branch and never merges.

## Use it in GitHub Actions (pre-release, step 3(c))

Not ready for real repositories yet: in Actions dante plans, asks and revises the plan, and `/dante approve`
builds and opens a draft PR that it marks ready after QA and review, with its own COMMENT review (it never
approves). A review or PR comment that asks for a change gets a fix push and a reply; "thanks" gets a reply.
To try it in a test repository you own:

1. Install the Claude GitHub App on the repository.
2. Add the secret `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`) or `ANTHROPIC_API_KEY`.
3. Copy `templates/workflows/dante.yml` to `.github/workflows/dante.yml`, replacing `__DANTE_SHA__` with a
   dante-ai commit SHA and `__DANTE_VERSION__` with a label for it.
4. Label an issue `dante`. dante posts a plan; comment to change it, or comment `/dante approve` to build. A
   build that runs past ~50 minutes stops with a comment; comment again to continue.

## Privacy

The intake text (and any screenshots) is committed to the run's branch under `docs/dante/<id>/`, and stays in
the repository's history once merged. Common secrets (provider tokens, private keys, `password=…`) and hidden
text are removed by a deterministic script before anything is written, and each redaction is listed in
`plan.md`, but don't put secrets or confidential data in an intake.

## Uninstall

Remove the plugin (`/plugin uninstall dante`, or stop passing `--plugin-dir`). Run folders under
`docs/dante/**` may stay as a record. Uninstalling from GitHub Actions is documented with `/dante:init` (design step 3).

## Develop dante-ai

See `CLAUDE.md` for the repo's commands and doc rules. `ci.yml` runs the deterministic checks.
`bash evals/run.sh [case …]` replays the behavior cases in `evals/cases/` against the fixtures (it uses model
credits, so it is not in CI).
