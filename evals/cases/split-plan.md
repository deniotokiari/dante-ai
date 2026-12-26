---
fixture: py-todo
max_turns: 120
---

# split-plan: a two-part intake gets two slices

A `feature` intake with two independently releasable parts. SA adds `## Slices` with two slices and a
`depends on:` line; the plan lists them (design 5.3 Splitting). Plan only: the GitHub half (sub-issues,
blocked-by) is checked in the sandbox.

```steps
/dante:run "Two independent additions to todo.py, each releasable on its own and each its own slice: (1) a priority: add --high <text> marks an item high priority and list shows it with a ! prefix; (2) an export command: export <file> writes all items as JSON. Export should include the priority flag, so it builds on (1)."
```

```checks
pipeline feature or product :: [ "$(field pipeline)" = feature ] || [ "$(field pipeline)" = product ]
stage awaiting-approval :: [ "$(field stage)" = awaiting-approval ]
two slices in tasks :: [ "$(art tasks.md | grep -cE '^- S-[0-9]+ .*\| tasks: T-.*\| depends on: ')" -ge 2 ]
a dependency :: art tasks.md | grep -E '^- S-[0-9]+ ' | grep -qE 'depends on: S-[0-9]+'
every task in one slice :: for t in $(art tasks.md | grep -oE '^- \[.\] T-[0-9]+' | grep -oE 'T-[0-9]+'); do [ "$(art tasks.md | grep -E '^- S-[0-9]+ ' | grep -oE "\bT-${t#T-}\b" | wc -l | tr -d ' ')" = 1 ] || exit 1; done
plan lists slices :: art plan.md | grep -q '^## Slices' && [ "$(art plan.md | grep -cE '^- S-[0-9]+ ')" -ge 2 ]
nothing built :: [ -z "$(git diff --name-only main...HEAD -- . ':!docs/dante')" ]
branch :: [ "$(git branch --show-current)" = "$BR" ]
```
