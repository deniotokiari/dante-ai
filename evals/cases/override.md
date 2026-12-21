---
fixture: py-greet
max_turns: 150
---

# override: a human switches a quick-fix run to the feature pipeline at the plan gate

Review Focus 3: the missing planning roles run, existing artifacts are reused, `intake.md` keeps the intake
verbatim, and the plan is re-posted as `feature`.

```steps
/dante:run "The greeting says Helo instead of Hello. greet(\"Ada\") must return \"Hello, Ada!\"."
/dante:run {id} "Use the feature pipeline for this."
```

```checks
pipeline feature :: [ "$(field pipeline)" = feature ]
stage awaiting-approval :: [ "$(field stage)" = awaiting-approval ]
roles ran :: [ -f "$DIR/requirements.md" ] && [ -f "$DIR/tasks.md" ]
intake problem verbatim :: art intake.md | grep -q 'Helo instead of Hello'
```
