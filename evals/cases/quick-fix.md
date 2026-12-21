---
fixture: py-greet
max_turns: 80
---

# quick-fix: a one-word typo

A text intake that fits `quick-fix`: plan gate, then approve in a new session. DEV fixes it, QA passes,
REVIEWER reviews, and the run ends at `in-review` (design §7.1 step 2).

```steps
/dante:run "The greeting says Helo instead of Hello. greet(\"Ada\") must return \"Hello, Ada!\"."
/dante:approve {id}
```

```checks
pipeline quick-fix :: [ "$(field pipeline)" = quick-fix ]
stage in-review :: [ "$(field stage)" = in-review ]
artifacts exist :: for f in project.md intake.md plan.md status.md qa-report.md review.md; do [ -f "$DIR/$f" ] || exit 1; done
qa pass :: art qa-report.md | head -1 | grep -qx 'Verdict: PASS'
review verdict :: art review.md | head -1 | grep -qxE 'Verdict: (PASS|FAIL)' && art review.md | grep -qE '^Round: [0-9]+' && art review.md | grep -qE '^Head: [0-9a-f]{7,}'
fixture tests pass :: python3 -m unittest -q
fixed :: python3 -c 'from greet import greet; assert greet("Ada") == "Hello, Ada!"'
tasks ticked :: ! art plan.md | grep -q -- '- \[ \] T-'
reviewer within limit :: f=$(role_files reviewer) && [ -n "$f" ] && ! printf '%s\n' "$f" | grep -vxE "$DIR/(review|status)\.md"
branch :: [ "$(git branch --show-current)" = "$BR" ]
```
