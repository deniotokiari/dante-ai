# Planning roles

Part of the `orchestrator` skill (`feature` and `product`). Its Hard rules, Role results and Stop with options (`SKILL.md`) apply here.

The planning sequence of `feature` and `product` is `po`, `ba`, `uiux`, `sa`. For `product`, SA also gets the
chore facts JSON (Step 2) and the pipeline name, so it writes the stack ADR for an empty repo and the setup
tasks first (`sa-tasks`).
- **UI/UX runs** only when the change adds or alters what a human directly sees or uses: GUI screens, CLI or
  TUI commands and their output, bot or chat messages. Otherwise add `uiux: <reason>` to `skipped`. `skipped`
  stays one flow-style line, as in the template (`skipped: [uiux: <reason>, stitch: <reason>]`): never a multi-line
  block list, since tools read the key's first line.
- **Stitch** `[step 8]`: give UI/UX `stitch: on` only when the CLAUDE.md dante block on the default branch has
  `stitch: on`; else `stitch: off`. When it was `on` and UI/UX's summary says `stitch skipped: <reason>`, add
  `stitch: <reason>` to `skipped` and to `plan.md` Assumptions ("design is text-only: <reason>"). When it wrote
  `design/*.png`, `plan.md` `## Links` lists each PNG, and in Actions mode the plan comment shows each one as
  `![<screen-id>]($GITHUB_SERVER_URL/$GITHUB_REPOSITORY/blob/dante/<n>/<dir>design/<screen-id>.png?raw=true)`.
- Dispatch each role in order as the `dante:<role>` subagent (Agent tool). Give it the run id, `<dir>`, the
  default branch, its mode (PO: `first-pass` | `update` | `answer`), the redacted intake text (PO first-pass),
  the artifact paths written so far, and every `plan feedback:` line of the Deviations log (oldest first) if
  there are any. A role whose agent file is missing from the plugin stops the run as a
  `failed` result: "<role> is not in this build".
- **After each role, in order**, and before you dispatch the next role or start the Plan gate. The last role (`sa`)
  gets its own checks and commit too: never fold its files into the plan commit.
  1. **HEAD check:** before the dispatch, commit any pending `status.md` change and note `<before>` =
     `git rev-parse HEAD`. If HEAD has moved when the
     role returns (the role committed, which it must never do), run `git reset --hard <before>` and add the
     Deviations line `write-limit: <role> committed, reset to <before>`; then handle the role as `failed`
     ("committed outside its write limit"). Otherwise, the **write-limit check:** every path in `git status --porcelain` must be inside `<dir>`. Revert any other
     path (`git checkout -- <path>` if tracked, else delete it), and add the Deviations line
     `write-limit: <role> wrote <paths>, reverted`.
  2. Read its result (Role results).
  3. On `done`: add the role to `roles_done` (once), then commit `<dir>` with subject `dante(<id>): <role>`
     and the trailer. Push if `origin` exists.
- **Questions to another role.** A question in a role's result reads `to: <role>: <question> (default: <x>)`.
  For `to: po|ba|uiux|sa`: re-invoke that role **once** (PO in mode `answer`) with the question. Its answer
  becomes a `Q-n` row (`from: <asker>`, `to: <role>`, status `answered`). Run the write-limit check, then
  commit `<dir>` with subject `dante(<id>): <role> answer <Q-n>` (not `dante(<id>): <role>`: that subject marks
  a role's own pass). Then re-run the asking role with the answer. If the target can't answer, or the question is `to: human`, it joins the human batch (Role results, `needs-input`).

When every role of the sequence is done or skipped, go to **Plan gate**.
