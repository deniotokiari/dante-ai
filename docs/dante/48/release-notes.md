---
version: 0.5.0
---

## Summary

dante 0.5.0 adds a per-issue run cap and `gh_ops.py intake`, splits the orchestrator skill to save tokens, redacts issue text before the model reads it, hardens the auto-merge gate and comments when the action skips a session.

## Changes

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
