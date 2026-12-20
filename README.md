# dante-ai

A Claude Code plugin (`dante`) that runs a software-development lifecycle through roles (PO, BA, UI/UX,
SA, DEV, DEVOPS, QA, REVIEWER), locally and, later, in GitHub Actions. It takes an intake (text or a GitHub
issue), picks the smallest pipeline that fits, stops for your approval of the plan, and drives the change to a
QA-verified branch.

**Status:** pre-release. Built so far: the local core (design step 1). The `quick-fix` pipeline with
DEV and QA. REVIEWER, the other planning roles, the `feature` pipeline, GitHub Actions and `/dante:init` come
in later steps. See [the design](docs/superpowers/specs/dante-ai-design.md), §7.

## Use it locally (before the first release)

```bash
claude --plugin-dir /path/to/dante-ai
```

In the target repo (clean work tree, at least one commit):

- `/dante:run "<what to change>"` starts a run on branch `dante/local-<slug>` and stops at the plan gate.
- `/dante:run #123` starts a run from GitHub issue 123 (read with `gh`; nothing is written to GitHub locally).
- `/dante:approve <id>` approves the plan; DEV builds it and QA verifies it.
- `/dante:run <id> "<reply>"` answers questions, gives plan feedback, or picks `retry` / `re-plan` / `stop` / `more` after a stop.

All state lives in `docs/dante/<id>/` on the run's branch (`status.md`, `plan.md`, `qa-report.md`, …), so a
run resumes in any new session. dante never pushes to your default branch and never merges.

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
