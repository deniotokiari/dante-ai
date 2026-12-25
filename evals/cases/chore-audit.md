---
fixture: py-ci
max_turns: 80
---

# chore-audit: a health report, nothing changed

A text intake that asks for a health audit. The orchestrator picks `chore` (`chore_kind: audit`), skips the plan
gate, and DEVOPS writes `health.md` from commands it ran (with exit codes); the run ends at `done` with nothing
changed outside the run folder (design 5.3 Chore pipeline, gap A10).

```steps
/dante:run "Audit this project's health: its CI and its dependencies. Report only, change nothing."
```

```checks
pipeline chore :: [ "$(field pipeline)" = chore ]
kind audit :: [ "$(field chore_kind)" = audit ]
stage done :: [ "$(field stage)" = done ]
no plan gate :: [ ! -f "$DIR/plan.md" ] && [ ! -f "$DIR/qa-report.md" ] && [ ! -f "$DIR/review.md" ]
health checks table :: art health.md | grep -qE '^\| *area *\| *command *\| *exit *\| *result *\|'
commands with exit codes :: art health.md | grep -E '^\| *(CI|outdated|vulnerable)' | grep -qE '\| *[0-9]+ *\|'
findings section :: art health.md | grep -q '^## Findings'
no template comments :: ! art health.md | grep -q '<!--'
nothing changed outside the run folder :: [ -z "$(git diff --name-only main...HEAD -- . ':!docs/dante')" ]
devops within limit :: f=$(role_files audit) && [ -n "$f" ] && ! printf '%s\n' "$f" | grep -vxE "$DIR/(health|status)\.md"
branch :: [ "$(git branch --show-current)" = "$BR" ]
```
