---
fixture: py-todo
max_turns: 120
---

# stitch-off: `stitch: on` with no Stitch server stays text-only

A `feature` intake with a GUI screen in a repo whose CLAUDE.md dante block says `stitch: on`, but the session
has no Stitch MCP server (evals run with `--strict-mcp-config`, design 5.9). UI/UX writes `design.md` and no
images; the orchestrator records `stitch` in `skipped` and the plan says the design is text-only (design 5.2
visual pass, step 8). Plan only: the run stops at the plan gate.

```setup
printf '\n<!-- dante:begin -->\n## dante\n\nartifacts_dir: docs/dante\nprompt_paths:\nstitch: on\n<!-- dante:end -->\n' >> CLAUDE.md
git add CLAUDE.md && git commit -qm "dante block with stitch on"
```

```steps
/dante:run "Add a static web page web/index.html that shows the todos from a todos.json file: a title 'My todos', a filter text box, a checkbox per item for done, and 'Nothing to do' when the list is empty. Plain HTML, CSS and JavaScript."
```

```checks
pipeline feature :: [ "$(field pipeline)" = feature ]
stage awaiting-approval :: [ "$(field stage)" = awaiting-approval ]
design written :: [ -s "$DIR/design.md" ]
stitch skipped :: field skipped | grep -q 'stitch'
no images :: [ -z "$(find "$DIR" -name '*.png')" ]
plan says text-only :: art plan.md | grep -qi 'text-only'
planning within limits :: for r in po ba uiux sa; do only_under $r "$DIR/" || exit 1; done
```
