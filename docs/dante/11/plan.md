# Plan: 11

## Pipeline

`quick-fix`: one function in one script, 3 acceptance criteria, no new dependency or data shape change.

## Skipped

- po, ba, uiux, sa: quick-fix

## Acceptance criteria

- AC-1 (G-1): Given a `dependabot.yml` whose `updates:` list ends with `interval: weekly` followed by the column-0 comment `# registries used by the pip entry` and the key `registries:`, when `merge_dependabot` adds dante's entry, then the entry comes right after `interval: weekly` and the comment is still directly above `registries:`, with the rest of the file unchanged.
- AC-2 (G-1): Given a column-0 comment between two list items of `updates:`, when the entry is added, then the comment stays where it is and the entry goes after the last item.
- AC-3 (G-1): Given a column-0 comment at the end of the file after the list, when the entry is added, then the comment stays after the inserted entry, and the existing tests in `scripts/test_dante_init.py` still pass.

## Must / deferred

- Must: AC-1, AC-2, AC-3
- Deferred: none

## Assumptions

- none

## Open questions (defaults)

- none

## Tasks

- [ ] T-1 Fix end-of-list detection in merge_dependabot and add tests | owner: dev | files: scripts/dante_init.py, scripts/test_dante_init.py | tests: scripts/test_dante_init.py | covers: AC-1, AC-2, AC-3 | done when: `python3 -I -m unittest discover -s scripts -p 'test_*.py'` passes with the three new cases

## Redactions and hidden text

- none

## Author write access

yes (admin)

## Links

- intake: `intake.md` · project: `project.md` · status: `status.md`
