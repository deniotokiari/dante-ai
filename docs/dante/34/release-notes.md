---
version: 0.3.0
---

## Summary

dante 0.3.0 adds the `chore` and `product` pipelines, plan splitting into child runs, self-improvement (eval judge, weekly run, `dante-audit`) and opt-in auto-merge, which is off by default.

## Changes

See the `## [0.3.0]` section of CHANGELOG.md: the `chore` pipeline (`ci`, `deps`, `audit`) and context refresh; the `product` pipeline and splitting; the advisory judge, `weekly` workflow and `dante-audit`; the auto-merge gate, disarm on push, and `/dante:init --automerge` with `--merge-token-file` / `--merge-token-env`.

### Upgrade notes

- Optional: re-run `/dante:init` to get the auto-merge inputs, the `synchronize` trigger and the `DANTE_MERGE_TOKEN` secret line. No `caller_version` bump; without it everything works as before.

### Rollback

- Revert the Dependabot PR that bumped the pin, or re-run `/dante:init --sha <previous commit>`.
