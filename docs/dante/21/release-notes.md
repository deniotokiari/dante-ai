---
version: 0.2.1
---

## Summary

Patch release: the Dependabot entry that `/dante:init` installs now matches dante's real dependency name, so targets get pin bumps.

## Changes

### Fixed

- `templates/dependabot.yml` names the caller's dependency `"deniotokiari/dante-ai/*"`: Dependabot names it
  `deniotokiari/dante-ai/.github/workflows/dante-run.yml`, so the bare repo name matched nothing. `/dante:init`
  rewrites an old entry in place (outcome `renamed`); `check_repo.py` checks the pattern.
- dante-ai's own `dependabot.yml` has no cooldown for its caller (targets keep Dependabot's default 3 days).

### Upgrade notes

- Re-run `/dante:init` locally: the Dependabot entry it installed before named `deniotokiari/dante-ai`, which
  matches nothing, so Dependabot never bumps dante. Init rewrites it to `"deniotokiari/dante-ai/*"`. Without
  this step this release (and later ones) won't reach the repo by Dependabot.

### Rollback

- Revert the Dependabot PR that bumped the pin, or re-run `/dante:init --sha <previous commit>`.
