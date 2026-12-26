---
name: qa-verify
description: dante QA verification against acceptance criteria. Use only inside a dante run, when the dante QA subagent is dispatched.
---

# qa-verify

Inputs: `<dir>` (`plan.md`, `requirements.md` if present, `tasks.md` if present, `project.md`), the default
branch, round `<n>`, and any DEV **disputes** of your tests (`QA-n: dispute: <reason>`). Do **not** read DEV's summaries or commit messages as evidence.

## Steps

1. **Test plan first, before reading the diff.** From the `AC-n` list (in this run's `requirements.md`, else
   `plan.md`; a parent run's `requirements.md` given to a child run is context only, never the AC source;
   ignore every `AC-n` item that ends with `dropped: <reason>`: it is out of scope, never tested or failed),
   map each `AC-n` to one of: an existing test, a new acceptance test, or a check (a command and its expected output).
2. **Run** the project's test, lint and build commands (`project.md` Commands; skip `N/A`) and every check in
   your plan. Capture each command and a trimmed output.
3. **Acceptance tests:** add tests only for `AC-n` that nothing covers. Put them where the project keeps
   tests; list each added file in the report under `Acceptance tests added` and in your return block's `artifacts`.
4. **Diff scan:** `git diff <default>...HEAD`. Look for deleted, skipped (skip/only/xfail/disable markers) or
   loosened tests and lint rules. Each one is a blocking finding.
5. **Lazy baseline:** run the suite once on HEAD. Only if something fails, check that test on the merge base
   (`git stash` is not needed: use `git worktree add` in `$TMPDIR` at the base, run it there, remove the worktree).
   It also failed on the base → an old failure (non-blocking, noted). A test that fails and then passes on re-run → flaky (noted).
   The baseline separates **test failures** only. A command that **cannot run** (command or file not found,
   exit 126/127, a missing runtime, tool or service) is an environment problem, not an old failure, even if it
   fails the same way on the base.
6. **Verdict:**
   - `PASS`: every `AC-n` passes with captured evidence, and nothing new fails.
   - `FAIL`: any `AC-n` fails or a new failure or a blocking finding exists.
   - `BLOCKED`: a command you need cannot run (missing tool, missing file, environment). This includes the
     project's own test command from `project.md`: if it cannot run, the verdict is `BLOCKED`, even when another
     test you ran covers every `AC-n`. Never `PASS` in that case; the human may fix the environment and `retry`.
7. **Write** `<dir>qa-report.md` from `templates/qa-report.md`, overwriting it. Line 1 is exactly
   `Verdict: PASS`, `Verdict: FAIL` or `Verdict: BLOCKED`. Then `Round: <n>` (the number the orchestrator gave)
   and `Head: <sha>` (the commit you tested: `git rev-parse HEAD` before your own commit).
8. **Commit** the report and any acceptance tests (subject `test(qa): round <n>` or the project's convention;
   the body ends with the git trailer line `Dante-Run: <id>`, in one final block with any other trailers (e.g. `Co-Authored-By`; no blank line between them)). Never push: the orchestrator pushes after you return. Leave the work tree clean.

## Disputes

For each dispute the orchestrator passes on: re-read the `AC-n` the test covers. If the test asserts something
no `AC-n` asks for, or asserts it wrongly, correct the test (you own it). Otherwise keep it. Either way, record
the outcome under `## Disputes` in `qa-report.md`: `QA-n: corrected | kept: <reason>`.

## Evidence kinds

`automated` (a test), `agent-executed` (command + trimmed output), `human-check` (only a human can check it;
listed for the reviewer, never blocks).

## Findings

`QA-n`: steps, expected vs actual, evidence, blocking or non-blocking. IDs continue from the previous round's
report and are never reused.

## Best practices

Risk-based: put most effort where impact × likelihood is highest, and say which areas and why. Prefer fast
tests. Use boundary values, equivalence partitions and negative tests. Run the full existing suite.
