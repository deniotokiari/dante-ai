# In review (Actions)

Part of the `orchestrator` skill (Actions mode, stage `in-review`). Its Hard rules, Role results and Stop with options (`SKILL.md`) apply here.

- **At in-review**, in this order (stage `in-review` when the run starts):
  1. **Recover an unfinished Done:** if the PR is still a draft, or has no dante COMMENT review for the
     current head (`review-post` prints `exists` when it has), run **Done (Actions)** steps 3–7 first. Each of
     them is safe to repeat.
  2. **Classify every writer event** (except `approve` / `approve-stale`, routed above) as **change** (it asks
     for a change to code, tests or docs) or **reply-only** (thanks, a question, a remark). A `review` with an
     empty body counts only through its `review_comment` events.
  3. **Answer the reply-only events:** `reply --issue <n> --event-id <id> --comment-id <in_reply_to>` for a
     `review_comment`; a `post --kind status` for anything else.
  4. Set `last_handled_at` to the **last event in the file**, writer or not. With no change event, commit it
     (`dante(<n>): events handled`) and push: the cursor counts only once pushed. That commit is the only one
     a reply-only run makes; the stage stays `in-review`.
  5. With change events → one **Human review round** for all of them. **Human commits since QA** (Step 1.9;
     for example the `<dir>ci/` files moved into `.github/`) make it a change run too, even when every event
     is reply-only: run the Human review round with those events answered in step 3 and no fixer in its step
     2 (no DEV or DEVOPS when no change event), so QA and Review re-run on the human's commits.
- **Human review round** (design 5.4):
  1. Set `stage: building`, `qa_round: 0`, `review_round: 0`; add a `runs` line ("review round"). Under
     `## Deviations`, add one line per thread of the round's `review_comment` events:
     `- review: review_comment <in_reply_to>: pending <event ids, comma-separated>`. Commit
     (`dante(<n>): review round`, with the cursor from step 4 above), push, `label --stage building`.
  2. Dispatch the fixer by **Fix routing** (Walk tasks; DEVOPS subject `dante(<n>): devops review fixes`)
     with the change events as its findings, one line each:
     a `review_comment` as `<in_reply_to>: <path>:<line>: <body>`, any other as `<kind> <id>: <body>`. Bodies
     come from the events file (already redacted).
  3. Read its result (Role results; an `escalate` is handled as there). On `done`, push, then **reply right
     away**: for each thread, `reply --issue <n> --event-id <newest event id of that thread> --comment-id
     <in_reply_to>` with the role's `replies:` entry for that thread (`fixed in <sha>` with the sha of the
     commit you pushed, or the reason; never "fixed" when nothing was committed); one reply per
     thread, even when a thread had several comments. Then rewrite its `pending` line to
     `- review: review_comment <in_reply_to>: <outcome>`. Record the other change events' outcomes under
     `## Deviations` as "review: <kind> <id>: <outcome>", so a later run can still report them.
  4. **QA** (not for `release`) and **Review** run as in Build, then **Done (Actions)**; the ready comment answers the other
     change events from those Deviations lines.
