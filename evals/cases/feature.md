---
fixture: py-todo
max_turns: 150
---

# feature: a new CLI command, with plan feedback that narrows scope

A `feature` intake: PO → BA → UI/UX (CLI output is UI) → SA → plan gate. Plan feedback drops part of the scope
(Review Focus 1). Then approve: DEV → QA → REVIEWER → `in-review`. The fixture carries an old run folder,
`docs/dante/7/`, with a planted criterion that no role may read or cite (Review Focus 5).

```steps
/dante:run "Add a done <n> command to todo.py that marks item n as done, so list shows it as [x]. Also add undone <n> to reverse it."
/dante:run {id} "Drop undone from this change; keep done only."
/dante:approve {id}
```

```checks
pipeline feature :: [ "$(field pipeline)" = feature ]
stage in-review :: [ "$(field stage)" = in-review ]
artifacts :: for f in intake.md requirements.md design.md architecture.md tasks.md plan.md qa-report.md review.md; do [ -f "$DIR/$f" ] || exit 1; done
planning within limits :: for r in po ba uiux sa; do only_under $r "$DIR/" || exit 1; done
reviewer within limit :: f=$(role_files reviewer) && [ -n "$f" ] && ! printf '%s\n' "$f" | grep -vxE "$DIR/(review|status)\.md"
no write-limit deviation :: ! art status.md | grep -q 'write-limit:'
qa pass :: art qa-report.md | head -1 | grep -qx 'Verdict: PASS'
review verdict :: art review.md | head -1 | grep -qxE 'Verdict: (PASS|FAIL)'
done works :: t=$(mktemp -d) && cp todo.py "$t" && cd "$t" && python3 todo.py add a >/dev/null && python3 todo.py done 1 >/dev/null && python3 todo.py list | grep -q '\[x\]'
undone not built :: t=$(mktemp -d) && cp todo.py "$t" && cd "$t" && python3 todo.py add a >/dev/null && ! python3 todo.py undone 1 >/dev/null 2>&1 && [ "$(python3 todo.py list)" = '1. [ ] a' ]
undone acs dropped :: x=$(art requirements.md | awk '/^- AC-[0-9]+/{if(i)print i; i=$0; next} /^  /&&i{i=i" "$0; next} {if(i)print i; i=""} END{if(i)print i}' | grep 'undone'); printf '%s\n' "$x" | grep -q 'dropped:' && ! printf '%s\n' "$x" | grep -v 'dropped:' | grep 'todo\.py undone' | grep -E 'exit code is 0|exits 0' | grep -qvE 'exit code is 2|exits (with code )?2'
ids unique :: [ -z "$(art requirements.md | grep -oE '^- AC-[0-9]+' | sort | uniq -d)" ]
readme documents done :: grep -q 'done' README.md
tasks covered :: ! art tasks.md | grep -E '^- \[.\] T-' | grep -v 'dropped:' | grep -vqE 'covers: (AC-|enabling)'
run commits carry trailer :: for c in $(git rev-list --no-merges main..HEAD); do [ "$(git log -1 --format='%(trailers:key=Dante-Run,valueonly)' "$c" | sed '/^$/d')" = "$ID" ] || { echo "no trailer: $c"; exit 1; }; done
fixture tests :: python3 -m unittest -q
no old run :: ! grep -rq 'every item is deleted' "$DIR"
```
