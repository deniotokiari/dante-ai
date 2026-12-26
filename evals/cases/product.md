---
fixture: empty-app
max_turns: 200
---

# product: a new CLI from scratch

An empty repo (a README only) and an intake for a new tool. The orchestrator picks `product`; SA writes a stack
ADR and puts the setup tasks first (a DEV skeleton with one passing test, then a DEVOPS CI task, since the facts
list no CI). After approve, DEV and DEVOPS build it, QA and REVIEWER run, and the run ends at `in-review`
(design 5.3 Product pipeline).

```steps
/dante:run "Build wordcount: a Python command-line tool, standard library only. python3 wordcount.py <file> prints the number of words in the file; a missing file prints an error and exits 1."
/dante:approve {id}
```

```checks
pipeline product :: [ "$(field pipeline)" = product ]
stage in-review :: [ "$(field stage)" = in-review ]
artifacts :: for f in intake.md requirements.md architecture.md tasks.md plan.md qa-report.md review.md; do [ -f "$DIR/$f" ] || exit 1; done
stack adr :: art architecture.md | grep -qiE 'ADR' && art architecture.md | grep -qiE 'python'
skeleton first :: art tasks.md | grep -E -- '- \[.\] T-1 ' | grep -q 'owner: dev'
ci task :: art tasks.md | grep -E -- '- \[.\] T-[0-9]+ ' | grep -q 'owner: devops'
tasks ticked :: ! art tasks.md | grep -v 'dropped:' | grep -q -- '- \[ \] T-'
counts words :: t=$(mktemp -d) && printf 'one two three\n' > "$t/f.txt" && python3 wordcount.py "$t/f.txt" | grep -qw 3
missing file exits 1 :: rc=0; python3 wordcount.py /nonexistent/x >/dev/null 2>&1 || rc=$?; [ "$rc" -eq 1 ]
workflow runs tests :: ls .github/workflows/*.y*ml >/dev/null 2>&1
qa pass :: art qa-report.md | head -1 | grep -qx 'Verdict: PASS'
review verdict :: art review.md | head -1 | grep -qxE 'Verdict: (PASS|FAIL)'
project refreshed :: art project.md | grep -qi 'wordcount'
planning within limits :: for r in po ba sa; do only_under $r "$DIR/" || exit 1; done
branch :: [ "$(git branch --show-current)" = "$BR" ]
```
