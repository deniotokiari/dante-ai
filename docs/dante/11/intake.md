# Intake: 11

## Problem

`merge_dependabot` in `scripts/dante_init.py` looks for the end of the `updates:` list and skips column-0 `#` lines while it looks. A comment that sits just above the next top-level key therefore counts as part of `updates:`, and dante's entry is inserted after it. The comment then describes dante's entry instead of the key it was written for.

Input (`.github/dependabot.yml`):

```yaml
version: 2
updates:
  - package-ecosystem: pip
    directory: /
    schedule:
      interval: weekly
# registries used by the pip entry
registries:
  pypi:
    type: python-index
    url: https://example.org
```

Actual: the new `- package-ecosystem: github-actions …` entry lands between `# registries used by the pip entry` and `registries:`.

Expected: the entry goes right after the last line of the `updates:` list, before the comment. The comment stays directly above `registries:`, and the rest of the file is unchanged.

Acceptance:
- In the example above, the comment is still directly above `registries:`, and dante's entry comes right after `interval: weekly`.
- A column-0 comment inside the list, followed by more list items, stays where it is (the entry still goes after the last item).
- A comment at the end of the file, after the list, stays after the inserted entry. The existing tests in `scripts/test_dante_init.py` keep passing.

This is the 3(d) minor deferred to step 4. It is dante-ai's first dogfood issue.

## Goals

- G-1: `merge_dependabot` inserts dante's entry right after the last line of the `updates:` list, never after a column-0 comment that precedes the next top-level key · success signal: the three acceptance cases pass in `scripts/test_dante_init.py`

## Users

N/A (quick-fix)

## In scope / Out of scope

N/A (quick-fix)

## Assumptions

- none

## Open questions

- none
