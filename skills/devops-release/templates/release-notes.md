---
version: <x.y.z, no v>
---

<!-- Optional front-matter key, only when the project's release workflow has `workflow_dispatch`:
     publish_workflow: <file>.yml   (a bare file name under .github/workflows/) -->

## Summary

<1–3 sentences: what this release brings, for someone deciding whether to upgrade>

## Changes

<the CHANGELOG section for this version, as written there>

### Upgrade notes

- <"none", or the exact steps>

### Rollback

- <how to go back: usually "revert the upgrade" or the previous version's install command>

<!-- Without publish_workflow: the manual publish command, if the project has one, e.g.
     "Publish: `npm publish` from the tag." -->
