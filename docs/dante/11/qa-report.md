Verdict: PASS
Round: 1
Head: 75a2253795b3d3c7a59db514355f276bde828090

# QA report: 11

## Test plan

| AC-n | covered by | kind |
|---|---|---|
| AC-1 | test_dependabot_comment_before_next_key | automated |
| AC-2 | test_dependabot_comment_between_items | automated |
| AC-3 | test_dependabot_comment_at_eof + existing Dependabot tests | automated |

## Results

| AC-n | result | evidence |
|---|---|---|
| AC-1 | pass | test asserts entry after `interval: weekly`, comment once and directly above `registries:`, tail unchanged |
| AC-2 | pass | test asserts original text is a prefix of the result (comment untouched, entry last) |
| AC-3 | pass | test asserts the comment stays after the entry; all 187 tests pass |

## Suite

- `python3 -I -m unittest discover -s scripts -p 'test_*.py'`: exit 0, 187 tests OK.
- `python3 -I scripts/check_repo.py`: exit 0, no output.
- `python3 -I -m unittest discover -s skills/gh-collab/scripts -p 'test_*.py'`: 5 failures (test_gh_ops CLI tests). The same 5 fail on the merge base (worktree on main), so they are old failures, unrelated to this change.

## Acceptance tests added

- none (DEV's three tests cover AC-1..3 and were reviewed for correct assertions)

## Findings

- none blocking. Diff scan: no deleted, skipped or loosened tests or lint rules. The change is one condition in `merge_dependabot`.
- QA-1 (non-blocking): 5 gh_ops CLI tests fail on main and HEAD alike (old failure).

## Risk focus

The end-of-list scan in `merge_dependabot`: comments between items, before the next key, and at EOF, plus the existing blank-line and no-trailing-newline cases.
