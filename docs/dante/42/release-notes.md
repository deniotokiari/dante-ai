---
version: 0.4.0
---

## Summary

Adds an opt-in Stitch visual pass for UI/UX, saves the issue body's images in Actions, and makes the orchestrator re-ask a role once when its reply has no result block. Also fixes auto-merge failing when the required checks had already passed before the gate ran.

## Changes

### Added

- Stitch visual pass for UI/UX (design step 8), off by default: with `stitch: on` in the CLAUDE.md dante block and a Stitch API key (repo secret `STITCH_API_KEY`, or the local `stitch` MCP server and `STITCH_API_KEY`), UI/UX renders each GUI screen of `design.md` and saves `design/<screen-id>.png` and `design/stitch.md`; the plan links them. Without the key, or on any Stitch error, the design stays text-only with a `skipped` entry.
- `/dante:init --stitch [--stitch-key-file <path> | --stitch-key-env <NAME>]` sets Stitch up: `stitch: on`, the checked `STITCH_API_KEY` secret, and the local `stitch` MCP server.
- In Actions, the issue body's images are saved to the run's `attachments/` (SP-7).

### Fixed

- Auto-merge: when the required checks had already passed before the gate ran, GitHub refused `--auto` ("clean status") and the gate failed; it now merges at once, bound to the same head.
- A role reply without its `dante-result` block no longer stops the run at once: the orchestrator asks the role once to report on the work it left.

### Changed

- Evals: a usage limit is `LIMIT` (exit 4; later cases `SKIPPED`) and the workflows warn instead of failing.

### Upgrade notes

- Optional: re-run `/dante:init` to get the optional `STITCH_API_KEY` secret line in `.github/workflows/dante.yml`. No `caller_version` bump: without it everything works as before and Stitch stays off.

### Rollback

- Revert the Dependabot PR that bumped the pin, or re-run `/dante:init --sha <previous commit>`.
