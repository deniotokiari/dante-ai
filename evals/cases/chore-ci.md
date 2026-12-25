---
fixture: py-greet
max_turns: 100
---

# chore-ci: add CI that runs the tests

A text intake that asks only for CI on a repo with none. The orchestrator picks `chore` (`chore_kind: ci`), plans
one DEVOPS task, and after approve DEVOPS writes a GitHub Actions workflow (local mode edits `.github/` directly)
that runs the tests it ran first; QA and REVIEWER run, and the run ends at `in-review` (design 5.3 Chore pipeline).

```steps
/dante:run "Add a GitHub Actions CI workflow that runs the unit tests (python3 -m unittest) on every push and pull request."
/dante:approve {id}
```

```checks
pipeline chore :: [ "$(field pipeline)" = chore ]
kind ci :: [ "$(field chore_kind)" = ci ]
stage in-review :: [ "$(field stage)" = in-review ]
devops task :: art plan.md | grep -qE -- '- \[x\] T-[0-9]+ .*\| owner: devops \|'
workflow runs the tests :: ls .github/workflows/*.y*ml >/dev/null 2>&1 && grep -lq unittest .github/workflows/*.y*ml
workflow triggers :: grep -qE 'push' .github/workflows/*.y*ml && grep -qE 'pull_request' .github/workflows/*.y*ml
least privilege :: grep -qE '^\s*permissions:' .github/workflows/*.y*ml
qa pass :: art qa-report.md | head -1 | grep -qx 'Verdict: PASS'
review verdict :: art review.md | head -1 | grep -qxE 'Verdict: (PASS|FAIL)' && art review.md | grep -qE '^Head: [0-9a-f]{7,}'
code untouched :: [ -z "$(git diff --name-only main...HEAD -- greet.py tests)" ]
devops within limit :: f=$(role_files devops) && [ -n "$f" ] && ! printf '%s\n' "$f" | grep -vxE "\.github/workflows/[^/]+\.ya?ml|\.github/actions/dante-setup/action\.yml|$DIR/(status|plan)\.md"
tasks ticked :: ! art plan.md | grep -q -- '- \[ \] T-'
branch :: [ "$(git branch --show-current)" = "$BR" ]
```
