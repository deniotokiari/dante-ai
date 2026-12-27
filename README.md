# dante-ai

A Claude Code plugin (`dante`) that runs a software-development lifecycle through roles (PO, BA, UI/UX,
SA, DEV, DEVOPS, QA, REVIEWER), locally and in GitHub Actions. It takes an intake (text or a GitHub
issue), picks the smallest pipeline that fits, stops for your approval of the plan, and drives the change to a
QA-verified branch.

**Status:** v0.3.0. Built: the `quick-fix`, `feature`, `release`, `chore` and `product` pipelines with the roles
PO, BA, UI/UX, SA, DEV, DEVOPS, QA and REVIEWER, locally and in GitHub Actions, and `/dante:init`. New in v0.3.0:
the `chore` pipeline (`ci`, `deps`, `audit`), the `product` pipeline and plan splitting into child runs,
self-improvement (eval judge, `weekly` run, `dante-audit`), and opt-in auto-merge (`/dante:init --automerge`;
off by default). See [the design](docs/superpowers/specs/dante-ai-design.md), §7. Changes:
[CHANGELOG](CHANGELOG.md).

## Install

In Claude Code 2.1.275 or later:

```
/plugin install dante --marketplace deniotokiari/dante-ai
```

The marketplace pins the plugin to the release tag. To work on dante-ai itself, run
`claude --plugin-dir /path/to/dante-ai` instead.

## Use it locally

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

## Use it in GitHub Actions

In Actions dante plans, asks and revises the plan, and `/dante approve` builds and opens a draft PR that it
marks ready after QA and review, with its own COMMENT review (it never approves). A review or PR comment that
asks for a change gets a fix push and a reply; "thanks" gets a reply. To install it in a repository:

1. Install the Claude GitHub App on the repository (https://github.com/apps/claude).
2. Add the secret yourself: `gh secret set CLAUDE_CODE_OAUTH_TOKEN` (value from `claude setup-token`), or
   `ANTHROPIC_API_KEY`.
3. In a clean checkout of the repository, run `/dante:init`. It pins the caller to the commit of this
   release's tag (`--sha <dante-ai commit>` pins a commit instead). It needs `gh` logged in with the `workflow` scope. It checks the repository's
   settings and warns (it never changes them), creates the `dante` label, and opens a PR from `dante/init`
   with the caller workflow, a setup composite copied from your CI, a Dependabot entry and a `CLAUDE.md`
   block. Merge it. Run it again to move the pin; with the same pin it changes nothing.
4. Label an issue `dante`. dante posts a plan; comment to change it, or comment `/dante approve` to build. A
   build that runs past ~50 minutes stops with a comment; comment again to continue.

## Privacy

The intake text (and any screenshots) is committed to the run's branch under `docs/dante/<id>/`, and stays in
the repository's history once merged. Common secrets (provider tokens, private keys, `password=…`) and hidden
text are removed by a deterministic script before anything is written, and each redaction is listed in
`plan.md`, but don't put secrets or confidential data in an intake.

## Uninstall

Remove the plugin (`/plugin uninstall dante`, or stop passing `--plugin-dir`). Run folders under
`docs/dante/**` may stay as a record.

From a repository installed with `/dante:init`, delete in one PR: `.github/workflows/dante.yml`,
`.github/actions/dante-setup/`, the `deniotokiari/dante-ai` entry in `.github/dependabot.yml` and the
`CLAUDE.md` block between `<!-- dante:begin -->` and `<!-- dante:end -->`; then delete the `dante*` labels.
Run folders may stay.

## Develop dante-ai

See `CLAUDE.md` for the repo's commands and doc rules. `ci.yml` runs the deterministic checks.
`bash evals/run.sh [case …]` replays the behavior cases in `evals/cases/` against the fixtures (it uses model
credits, so it is not in CI).
