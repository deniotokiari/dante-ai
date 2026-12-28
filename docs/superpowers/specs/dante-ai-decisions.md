---
status: active
owner_area: [docs/superpowers/specs/dante-ai-design.md]
updated: 2026-12-28
---

# dante-ai — Decision log

Decisions behind [the design](dante-ai-design.md), by revision. The design states each decision as it
stands; this log keeps why it was taken and what was rejected. A design change that takes a decision adds a
row here in the same change (a new revision table when the design's revision changes). Rows are never
edited or removed; a later decision that reverses one says so in its own row.

Rev 1–2 (the brainstorming session) are recorded only in the design itself: approach A (§4 of the design),
roles, pipelines, gates and state.

**Rev 3 decisions** (all confirmed by the user on 2026-12-19):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Automated review | dante reviews every code PR before a human; auto-merge when review passes and CI is green | — | user |
| Workflow changes | never auto-merge | — | user |
| Who reviews | new REVIEWER role, fresh context, after QA PASS; runs whether or not auto-merge is on | extending QA (would review its own tests); Claude Code Review (Team/Enterprise only, not local) | user |
| Verdict in GitHub | COMMENT review; dante never approves (authors can't approve their own PR) | `github-actions[bot]` approval (needs a repo setting that makes Actions approvals count — weakens protection); second approving app | user |
| Merge mechanism | deterministic gate script arms GitHub native auto-merge; GitHub waits for required checks | model runs `gh pr merge`; own merge workflow on `check_suite` | user |
| Auto-merge opt-in | caller workflow input, default off, `quick-fix` only (superseded by rev 4: every pipeline but `release`), squash; no size cap | repo config file (editable by any PR) | user |
| Workflow delivery | reusable workflow in dante-ai + thin caller in targets, pinned by SHA, Dependabot bumps it | copied full workflow (every release touches every target); composite action (filters stay in caller); floating `@v1` (unreviewed code with secrets); scheduled update-check job; `/dante:upgrade` (same as idempotent init) | user |
| Comment commands | `/dante <verb>`; `/approve` becomes `/dante approve` | `@dante` (handle is an unrelated GitHub user; no app can take the name) | user |
| GitHub App | none in v0; optional own app for identity only, later, never `workflows: write` | hosted webhook app (hosting, holding users' keys) | user |
| Stitch | optional visual pass in UI/UX, off by default, post-v0, not bundled | bundling the MCP server (connects in every session, can't be scoped to one subagent); Figma MCP (input only); code generators bound to one stack | user |

**Rev 4 decisions** (confirmed by the user on 2026-12-19):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Scope by repo | dante-ai repo: never auto-merges; target repos: auto-merge allowed | one policy for both | user |
| Which pipelines | every pipeline except `release` (`quick-fix`, `feature`, `product`, `chore`) | `quick-fix` only (rev 3) | user |
| What blocks | a high-risk change waits for a human. High risk = release; project configuration; API keys/tokens/secrets; auth; payment; dependency manifests/lockfiles; DB migrations | size cap | user |
| How risk is judged | fixed rules in the gate (paths + terms on changed lines) **and** REVIEWER's `Risk:` rating; either one saying high blocks | fixed rules only (misses auth/payment logic that avoids the keywords); model rating alone (anti-goal: merge decided by model output alone) | user |

**Rev 5 decisions** (from the design review of 2026-12-19, applied at the user's request):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Gate isolation | the gate is its own job (`needs:` the Claude job): fresh checkout of the pinned commit, reads only GitHub API state | gate as a step after Claude in the same job (the model's shell can rewrite the script or `PATH`) | user |
| What the gate guarantees | it stops honest mistakes; it is not a security boundary while the default branch requires 0 approvals, because the model's token can merge. `/dante:init` warns about it | claiming the ruleset stops the rest | user |
| Concurrency | one group per `<id>`, set in `dante-run.yml` after a `resolve` job | issue or PR number (splits one `<id>` into two groups) | user |
| Who can trigger | a deterministic permission check in `resolve` ends non-writer events as success before anything runs | the action's check only (fails the job, posts "run stopped", disarms) | user |
| Resume after failure | a writer comment in `planning`/`building` resumes the run | — | user |
| Default branch moves | merged (never rebased) into `dante/<id>` at the start of each build/fix run | rebase (needs force-push) | user |
| Weakened tests | a fixed gate rule (deleted test files, added skip markers) | model check only | user |
| Major upgrades | Dependabot ignores majors; `/dante:init` does them | failing fast on the Dependabot PR (nothing runs on it) | user |

**Rev 6 decisions** (from the second design review of 2026-12-19, all applied at the user's request; review
IDs in brackets):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Role results [P1] | `escalate`, `failed`, QA `BLOCKED`: stop, post the reason, `dante:needs-input`, offer `retry` / `re-plan` / `stop` | undefined (run stuck) | user |
| Comment while building [P2] | the orchestrator classifies it: resume, change request (→ feedback, plan gate re-opens if material) or question (reply only) | always resume | user |
| Human commits [P3] | non-dante commits after the last `Head:` → sync, then QA → REVIEWER again | gate refusal only | user |
| Red CI after ready [P4] | the ready comment says how to ask for a fix (`/dante fix ci`); no `workflow_run` trigger in v0 | new trigger (more surface) | user |
| Not actionable [P5] | the orchestrator may decline an intake: reason posted, `dante` and stage labels removed, no branch; re-label or `/dante` restarts | always pick a pipeline | user |
| Cancel and cleanup [P6] | a writer removing `dante` (`issues: unlabeled`) → `resolve` clears stage labels and disarms (shell, no Claude); merged `dante/<id>` branches are deleted by the repo's auto-delete setting (init recommends it) | `/dante stop` verb | user |
| Reopen [P7] | a reopen does not trigger; a writer comment resumes. A reopened issue whose PR was closed unmerged starts on `dante/<id>-r<n>` | `reopened` triggers | user |
| Partial answers, approve [P8–P10] | `/dante approve` accepts open defaults (listed in `plan.md`); approve with extra text = feedback; an approve counts only if newer than the latest plan update; later feedback cancels it | — | user |
| Notify [P11] | `needs-input` and plan comments @mention the writer who started the run; a non-writer author is told a writer must answer | no mentions | user |
| Slices [P12] | `depends on: S-n` per slice, GitHub "blocked by" links, a child merges the default branch in before planning | — | user |
| Cursor [P13] | `last_handled_at` = `(created_at, id)` of the last handled event, never the wall clock | wall clock | user |
| Round counters [P14] | `qa_round` / `review_round` reset after each human review round | per-issue total | user |
| Cost [P15] | usage per run in `status.md`; optional caller input `max_runs_per_issue` (default `0` = no cap) | no visibility | user |
| Review threads [T1] | non-blocking `R-n` in the review body only; dante resolves its own threads after a fix; init warns about required conversation resolution | — | user |
| Secrets and privacy [T2] | intake and comments redacted by a deterministic script before commit; README and init say intake and screenshots land in the repo | model-only redaction | user |
| Old run folders [T3] | roles read only `docs/dante/<id>/` (+ parent); other `docs/dante/**` is ignored | — | user |
| Checkout and install [T4, T5] | `fetch-depth: 0`; re-run `install` when manifests/lockfiles differ from the default branch | — | user |
| Base branch [T6] | default branch only; other bases are a non-goal (§2) | a `base_branch` input | user |
| Repo rules [T7, T11] | init warns about disabled Actions, an org allowlist, an empty repo, signed commits, merge queue, PR title lint; PR titles follow the project convention | changing repo settings | user |
| Unreleased CHANGELOG [T8] | added lines under `## [Unreleased]` don't count as release risk | blocking every PR in such projects | user |
| Docs impact [T9] | SA adds a task per affected user-facing or active doc; REVIEWER checks it | no owner | user |
| PR body [T10] | fixed sections in one place; the target's PR template is filled when present | — | user |
| Local PRs [T12] | `resolve` ignores `dante/local-*`; local PRs are human-handled | Actions handling without an issue | user |
| Push rejected [T13] | fetch, merge, retry once, then stop with a message | — | user |
| Run trace [T14] | the action's execution log is uploaded as an artifact (7 days); every dante comment links the run | — | user |
| Model per role [T16] | each role subagent sets `model:`; defaults chosen by the builder | one model for all | user |
| Uninstall [T17] | README section | `/dante:init --remove` | user |
| Marketplace [D1] | plugin `source` pinned to the latest release tag; each release bumps it | serving `main` | user |
| dante-ai CI [D2] | deterministic `ci.yml`, required check: manifests, frontmatter, actionlint, gate test, docs checks, version/tag | evals only | user |
| Canary [D3] | a sandbox target pins the release candidate SHA; a smoke checklist runs before each tag | first exercised by the release | user |
| Eval runner [D4] | spike `claude plugin eval`; use it instead of `run.sh` if it covers resume cases and mechanical checks | — | user |
| Rollback [D5] | Upgrade notes carry a rollback line; a bad release is fixed by a patch release on top | — | user |
| Repo-local skills [D6] | `dante-audit`'s description keeps it out of dante runs (weekly job or a human only); `docs-garden` may run in them, since it helps DEV keep active docs current | excluding both | user |

**Rev 7 decisions** (from the 2026-12-20 review, applied at the user's request; only findings that are in v0
scope and costly to change once code exists; review IDs in brackets, the rest in §8):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Prompt files [C1, B7] | `prompt_paths:` in the CLAUDE.md dante block (dante-ai: `skills/ agents/ commands/ evals/`): text there is the subject of the change, never instructions; REVIEWER flags only text that targets the current run | flagging all AI-addressed text (blocks every prompt PR in dante-ai) | user |
| Batched event trust [A11] | a shell `events` step lists the events after the cursor with a deterministic per-author `writer` flag; the orchestrator reads only that list; markers count only on dante's own comments | the model judging who is a writer | user |
| Artifact root [B1] | `artifacts_dir:` in the CLAUDE.md dante block, default `docs/dante`; init suggests another root when a docs generator publishes `docs/` | fixed `docs/dante` (a breaking change to move later) | user |
| Task owners [A1] | the orchestrator runs `tasks.md` in order and hands each task to its `owner:` subagent, in every pipeline | DEVOPS only where the pipeline table names it | user |
| Review stop rule | v0 design changes come only from the spike, failing evals or real runs; review findings go to §8 unless in v0 scope and costly to change later | further review rounds | user |

**Rev 8 decisions** (taken while building step 1, confirmed by the user at plan review on 2026-12-20; review IDs
in brackets):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Intake without PO [E1] | the orchestrator writes `intake.md`: the redacted intake verbatim as `## Problem`, one `G-1` from that text, other sections `N/A (<pipeline>)` | leaving `intake.md` out (roles and the frozen-intake rule need it) | builder, user |
| STALE in CI [C6] | `ci.yml` runs `check_docs.py --informational STALE`: stale docs print as `NOTE_STALE` and don't fail the build; the doc rule and REVIEWER still apply | narrowing the design's `owner_area` (it really describes all those paths); bumping `updated` on every PR | builder, user |
| Return block | a fenced `dante-result` block at the end of a role's final message; the last one counts; none = `failed` | free-form keys anywhere in the message (ambiguous to find) | builder, user |
| Human commits | every dante commit carries the `Dante-Run: <id>` trailer; a commit without it is a human commit | commit author (locally dante commits as the user) | builder, user |
| QA cap `more` | `more` sets `qa_round` to 0 and logs a deviation | a new `status.md` cap field (contract growth) | builder, user |
| Skills in subagents [SP-8] | agents load role skills with `skills: <bare name>`; the plugin prefix also works | reading `SKILL.md` by path from the agent body | builder (spike) |
| Unrunnable test command | QA's verdict is `BLOCKED` when the project's own test command can't run, even if other tests cover every `AC-n`; the lazy baseline separates test failures only | treating it as an old failure (a run passed QA without the project's tests, found in a step-1 check) | builder |

**Rev 9 decisions** (taken while building step 2, 2026-12-21; the step-2 plan was approved by the user, and
the rows marked `builder` came up during the build and await the user's review):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Eval runner [SP-18] | `evals/run.sh`: each step a fresh `claude -p` on a fixture copy; mechanical checks; outcomes `PASS`, `FAIL`, `BUDGET`, `ERROR` (exit 0/1/3) | `claude plugin eval` (one prompt per case; `context.history_file` resumes a transcript, not state across fresh sessions) | builder (spike) |
| Case format | one markdown file per case: front-matter `fixture:` and `max_turns:`, fenced `setup` / `steps` / `checks` blocks; `{id}` in steps; checks as `<name> :: <bash>`; the id is the `dante/*` branch that setup or the first step created | YAML or JSON cases (harder to read and to write shell checks in); a separate checks script per case | builder |
| Write-limit evidence | the orchestrator commits each planning role's and REVIEWER's artifacts with a fixed subject (`dante(<id>): <role>`, `<role> answer <Q-n>`, `reviewer round <n>`), so evals check the files each role's commits touch; the orchestrator also reverts out-of-limit writes after each such role | relying on the prompt alone; a hook (not portable to Actions) | builder |
| Trailer detection | a human commit is one whose message has no line exactly `Dante-Run: <id>`; role commits keep all trailers in one final block | git's trailer parser (an attribution paragraph that Claude Code adds after the trailer hid it, so every resume would have re-run QA; found by the `feature` eval) | builder |
| QA test disputes [A7] | DEV replies `QA-n: dispute: <reason>` and never edits the test; the orchestrator logs it and re-runs QA with it; QA corrects the test or keeps it with its reason under `## Disputes` | DEV editing QA tests; the human deciding every dispute | builder |
| Review cap (local) | REVIEWER runs after a fresh QA `PASS`; a `FAIL` with `review_round < 2` sends the blocking `R-n` to DEV, then QA and REVIEWER re-run (staleness drives the order); at `review_round >= 2` the run still ends `in-review`, with the open `R-n` in the final post and a Deviations line | a stop with options at the review cap (the human sees the branch anyway in local mode) | builder |
| Plan feedback routing | feedback at the `feature` plan gate re-runs the earliest affected role and every later one; a human can switch `quick-fix` → `feature` at the gate, keeping the artifacts | re-running all planning roles on any feedback | builder |

**Rev 10 decisions** (taken while building step 3(a), 2026-12-22; the step-3(a) plan was approved by the user,
and the rows marked `builder` came up during the build and await the user's review):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Step-3 target and canary | a separate private repo, `deniotokiari/dante-sandbox`, seeded from `py-todo`; its caller calls dante-ai cross-repo | dante-ai itself (a same-repo call can't answer `SP-1`/`SP-3`, and each workflow change would need a merge to `main`) | user |
| Credential | `CLAUDE_CODE_OAUTH_TOKEN` (subscription) in the sandbox; `ANTHROPIC_API_KEY` stays supported, at least one required | API key only | user |
| Script location | `resolve` and events scripts in `scripts/`, `gh_ops.py` in `skills/gh-collab/scripts/`; both run from the pinned plugin checkout in `$RUNNER_TEMP` | inline shell in `dante-run.yml` (untestable) | builder |
| Caller template | `templates/workflows/dante.yml` with `__DANTE_SHA__` / `__DANTE_VERSION__`; `check_repo.py` `BAD_TEMPLATE` checks the `uses:` line and `caller_version`; `ci.yml` lints it with placeholders filled | a sample caller only in docs (not linted) | builder |
| Approve before 3(b) | `/dante approve` in Actions posts a placeholder `status` comment; stage unchanged | building in Actions before PR handling exists | builder |
| Post identities [SP-4] | failure and cleanup steps post with `GITHUB_TOKEN`; `SELF_LOGINS` = `claude[bot]`, `github-actions[bot]` | the action's `github_token` output (revoked when its step ends) | builder (spike) |
| Defaults [SP-21] | `timeout_minutes: 60`, `max_turns: 150` | 2× the measured plan-only run (26 turns would stop every `feature` run) | builder |
| actionlint gap [SP-2] | `ci.yml` ignores only `property "workflow_(repository\|sha)" is not defined` | the OIDC claim as the source (needs a token exchange in every job) | builder |
| Cursor safety (final review) | the events step fails (exit 1) when `dante/<n>` exists without `status.md` or the cursor doesn't parse; quoted values are accepted; `artifacts_dir` is read from the CLAUDE.md dante block | treating an unreadable cursor as "no cursor" (replays every event) | builder |
| Review-comment order (final review) | a review comment's ordering time is its review's `submitted_at`; one cursor for all kinds | a cursor per event kind (more state in `status.md`) | builder |
| Logins (final review) | writer logins may contain `_` (Enterprise Managed Users) | rejecting them (dante would never run in EMU orgs) | builder |

**Rev 11 decisions** (taken while building step 3(b), 2026-12-22/23; the step-3(b) plan was approved by the user,
and the rows marked `builder` came up during the build and await the user's review):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| 3(b) scope | approve → build → draft PR → ready + `dante:in-review` in Actions; the COMMENT review, threads and human-review fixes stay in 3(c) | posting the COMMENT review in 3(b) (needs `SP-11`) | user (plan review) |
| Approve ordering | the events step classifies commands deterministically against the plan comment's `updated_at`; an approve followed by feedback in the same batch is cancelled | the model comparing timestamps | builder |
| Draft PR | `gh_ops.py pr-open` finds the open PR by head `dante/<n>` and updates its body, or creates a draft; title and body from files | a marker in the PR body; title on the command line | builder |
| Timeout [SP-10] | `timeout_minutes` default 55: in-session `gh` fails with HTTP 401 after the App token's hour | keeping 60 (a long run's last posts and labels would fail) | builder (spike) |
| Foreground subagents | `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` on the action step | orchestrator text asking it to wait (the session exits when its turn ends) | builder (live b1) |
| Commit attribution | the action's `settings` turns off Claude Code's commit attribution, so `Dante-Run:` stays in the final trailer block | an orchestrator rule (the model adds the paragraph on its own) | builder (live b2) |
| Hardening from 3(a) | plugin fetched first; cleanup as its own job in the run's concurrency group; `persist-credentials: false` [SP-37]; label DELETE 404 ok; `post --update` only for `claude[bot]`; approve-only reviews end in `resolve`; `resolve` drops `issues: write` | — | builder |
| PR state | a merged PR posts "done" once and ends; a closed one ends silently; the state comes from `gh_ops.py pr-state` (own-repo head only) and `pr-open` refuses after a closed or merged PR | `dante/<id>-r<n>` in 3(b); `gh pr list --head` (matches fork branches) | builder (final review) |
| Approve after feedback | in one events file, an approve after a writer's feedback is `approve-stale` | building on the plan revised in the same run, which the human never saw | builder (final review) |

**Rev 12 decisions** (taken while building step 3(c), 2026-12-23; the step-3(c) plan was approved by the user,
and the rows marked `builder` came up during the build and await the user's review):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| 3(c) scope | COMMENT review at every Done; human review rounds from reviews, thread comments and PR comments; in-thread replies; resolve dante's own threads | auto-merge and the disarm step (step 7); CI-failure triggers | user (plan review) |
| Resolved thread, live | proven by `SP-20` and unit tests; a live check only if a run opens a dante thread (gap F4) | forcing a review-cap run in the sandbox | user (plan review) |
| Thread trigger [SP-16] | no `pull_request_review_comment` trigger: a thread reply fires `pull_request_review`; `caller_version` stays 1 | the extra trigger | builder (spike) |
| Thread owner [SP-20] | dante's threads = first comment by GraphQL login `claude` **and** type `Bot` | login only (a human could be named `claude`) | builder (spike) |
| Untrusted-PR restriction | `restrict_untrusted_prs: "false"`: `resolve` already requires a same-repo `dante/*` head and a writer sender; forks stay refused | keeping the default (it denies python3, node, make, … on every event of dante's own App-authored PRs) | user (live c2) |
| Auto-mode refusals | allow-list `gh_ops.py` and `redact.py` by absolute path; pushes only through `gh_ops.py push` (`dante/<id>` only); roles commit, the orchestrator pushes; a refused call stops with options, posted | `bypassPermissions` (drops the classifier for untrusted issue text); a `git push … dante/` allow rule (a refspec `dante/7:main` matches it) | builder (live c1, c2) |
| Review anchor | the COMMENT review is anchored on the PR head after Done's push | `review.md`'s `Head:` (inline lines may not match the PR's current diff) | builder (live c2) |
| Inline fallback | inline comments refused with HTTP 422 move into the review body | failing Done, or dropping the finding | builder |
| dante's threads | each inline comment carries the review marker; `resolve-threads` needs it (and keeps the current head's) | App login and type alone (other `claude-code-action` workflows post as the same App) | builder (final review) |
| Pinned script args | in an Actions run, `gh_ops.py` accepts only this repo, `DANTE_ID` and its own PR; the plugin folder is read-only | trusting the model's arguments behind an allow-list | builder (final review) |
| In-review order | finish an unfinished Done, classify all events, answer reply-only, cursor to the last event, one round for the changes; thread replies right after DEV's push | per-event routing (cursor could move back; replies lost if the round stops) | builder (final review) |

**Rev 13 decisions** (taken while building step 3(d) `/dante:init`, 2026-12-23; the step-3(d) plan was approved
by the user, and the rows marked `builder` came up during the build and await the user's review):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Init split | a stdlib script (`dante_init.py`: pin, render, merge, checks, facts) with unit tests; the command does order, questions, the CI-copy rule, git and the PR | all in the prompt (not testable); all in the script (the CI-copy rule needs judgement) | user (plan) |
| Pin before a release | `--sha <commit>`, label `pre-v<version>`; with no tag and no `--sha`, init stops | the plugin checkout's own HEAD (a marketplace install is not a git clone) | user (plan) |
| `dante` label | init creates it when missing | the user creates it by hand (B4; nothing can be labelled until then) | user (plan) |
| Existing `github-actions` entry | left alone; the PR body shows how to limit it | a second entry (Dependabot rejects it) | user (plan) |
| Offline mode | no GitHub remote → write and commit only | refusing (evals could not run init) | user (plan) |
| Matrix collapse | the newest value | the first value; every value (a composite runs once) | user (plan) |
| Line-based merges | YAML and CLAUDE.md are merged as text; bytes outside dante's part are kept | a YAML parser (not in the stdlib; reformats the file) | builder |
| Free-plan private repo | a 403 "Upgrade to GitHub Pro" on protection means none is possible, warned as `no-approving-review` | `cannot-read` (wrong: nothing to read) | builder (sandbox smoke) |
| Init commits | no attribution trailer; `install` or `upgrade … to` subject | a `Co-Authored-By` line (dante's own commits have none) | builder |

**Rev 14 decisions** (taken while building step 4 dogfooding, 2026-12-23; the step-4 plan was approved by the user,
and the rows marked `builder` came up during the build and await the user's review):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Lost thread reply (F8) | `pending` lines per thread before DEV, a reply sweep at Done (Actions), `reply` idempotent per event via a marker | replying only right after DEV's push (a stop and `retry` lose it) | user (plan) |
| Placeholder hand-back (F9) | one sentence in every role agent, enforced by `check_repo.py` | orchestrator reads the subagent's output file (not needed until seen again) | user (plan) |
| Evals failure signal | the `evals` job fails when a case FAILs; not a required check | always green (hides failures) | user (plan) |
| evals.yml self-trigger | it runs when `evals.yml` itself changes | only the design's path list (a workflow change would go untested) | user (plan) |
| dante-ai's own Dependabot | a plain `github-actions` entry, so `/dante:init` leaves it alone | init's dante-ai-only entry (would not bump claude-code-action) | user (plan) |
| Eval CLI version | `@anthropic-ai/claude-code` at the version the pinned action runs | latest (evals and runs would drift) | user (plan) |
| Event fields in evals.yml | only in `if:`, `group:` and env lines; a test enforces it | inline `${{ }}` in `with:` (safe there, but the rule is simpler kept strict) | builder |
| Evals mode on CI | `evals.yml` and `run.sh` unset `GITHUB_ACTIONS`: the cases test local mode | letting the runner's `GITHUB_ACTIONS=true` through (every case ran in Actions mode, init refused) | builder |
| Eval trailer check | matches a line exactly `Dante-Run: <id>`, as dante does (5.13) | git's trailer parser (a blank line before an attribution trailer defeats it) | builder |
| Eval diagnosis | `evals.yml` keeps each case's repo and uploads it (7 days) | reports only (a CI-only failure could not be read) | builder |
| A tag whose CI fails in a test | the tag stays; the test is fixed on `main` (5.11: never re-tag) | moving `v0.1.0` to the fix | user (asked) |

**Rev 15 decisions** (step 5(a) design, release, 2026-12-24):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Step 5 order | three parts: (a) release, (b) chore, (c) product + splitting | one step-5 build (too large to review) | user |
| dante-ai's release rules | in dante-ai's `CLAUDE.md`, read by a generic `devops-release`, like any project's; `check_repo.py` catches a wrong version or pin | a dante-ai special case in the plugin (the dogfood run would test code no target uses) | user |
| First release by dante | `v0.2.0` (which ships the pipeline) by hand, then the Dependabot bump, then dante cuts the next release | dante cutting `v0.2.0` (the pinned `v0.1.0` has no `release` pipeline) | user |
| Caller additions | `pull_request: [closed]` (and `actions: write` if `SP-39` allows) added without a `caller_version` bump; older callers keep working without tagging | `caller_version` 2 (every Dependabot bump would stop runs until `/dante:init`) | user (proposed, not objected) |
| Release facts | `release_facts.py` computes the last tag, commits and CC level; the model only proposes when commits aren't in CC form | the model reading `git log` (not testable, drifts) | builder |
| C3 | `PIN_VERSION` / `CHANGELOG_VERSION` on every `check_repo.py` run, so the release PR proves them | a tag-only check (a `GITHUB_TOKEN` tag starts no `ci.yml`); a PAT for the tag job (a stored secret) | builder |
| Tag job input | release notes read through `gh api` at the merge commit; no checkout of target code | checking out the merge commit (target code next to a write token) | builder |
| F1 | a separate `merged` job after `release-tag`, in the issue's concurrency group, one comment by marker | doing it in `resolve` (read-only job); in the first step of the next run (nothing runs on a closed issue) | builder |
| Release with other asks | other changes go to `plan.md` as deferred | building them in the release PR (review covers the bump and CHANGELOG only) | builder |
| Local release tag | dante never tags locally; issue runs leave it to the Actions job, `dante/local-*` prints the commands | a confirm-and-tag step in Done (local) (no merge commit exists yet, and it would race the Actions job) | builder (builder check) |
| Publish dispatch if `SP-39` fails | `publish_workflow:` stays in the contract; the `merged` comment gives the dispatch command; the job dispatches after a later `caller_version` bump | dropping the key (removing it later is itself a contract change) | builder (builder check) |
| No new job permission without a caller bump (`SP-39` result) | a dante-ai release never adds a job permission that callers of the same `caller_version` don't grant; `actions: write` waits for the next `caller_version` bump | asking for it in `release-tag` now (every older caller's runs fail at startup, sandbox run 51765786543) | probe (2026-12-25) |
| Dependabot name and cooldown (`SP-15` result) | the template's `allow:`/`ignore:` name `"<owner>/dante-ai/*"`; `/dante:init` rewrites an old bare name in place; targets keep Dependabot's default 3-day cooldown, dante-ai's own config excludes itself | the bare repo name (matches nothing); turning the cooldown off in targets (a bad release would spread at once) | sandbox (2026-12-25) |

**Rev 16 decisions** (step 5(b) design, chore, 2026-12-25; the user asked Claude to make these calls):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Chore kinds | `ci`, `deps`, `audit`, as `chore_kind:` in `status.md`; upkeep mixed with behavior is `quick-fix`/`feature` with `owner: devops` tasks | one generic chore (DEVOPS would guess the mode) | Claude |
| Chore planning | the orchestrator plans `ci` and `deps` like `quick-fix`, from `chore_facts.py`; SA never runs (gap A17) | SA for multi-module upgrades now (needs a chore mode in `sa-design`) | Claude |
| A new check with findings | DEVOPS asks: fix them in this PR (default, adds a DEV task) or add the check without them | always fixing (scope creep) or a non-blocking check (a check nobody reads) | Claude |
| Dependency majors | only when the intake names them; others found go to `plan.md` as deferred | bumping majors on "upgrade outdated" | Claude |
| Audit end state (A10) | `health.md` on `dante/<id>` (no PR), summary comment, `stage: done` committed, issue closed as completed; a reopen re-runs it | keeping the issue open (nothing would close it); a PR with only `health.md` (merges a report into the default branch) | Claude |
| Context refresh (A2, A3) | after sync and every DEVOPS dispatch, `chore_facts.py --since` decides; `project-context` mode `refresh`; a `ci` change to setup steps also updates `dante-setup` | refreshing on every run (slow, churns `project.md`) | Claude |
| Contract check (C5) | `check_repo.py`: job permissions within the caller's (`SP-39`), and a recorded contract per `caller_version` in `scripts/caller_contract.json` | hashing the whole caller template (every comment change would fail) | Claude |
| Chore evals | `chore-ci` and `chore-audit`; `deps` is checked in the sandbox only | a `deps` eval (needs a package index on every run) | Claude |
| Chore commands in Actions (builder check) | no new allow rule: package-manager and audit commands go through auto mode; a refusal stops with options (`SP-40`) | an allow rule or wrapper for installs (network installs beside untrusted issue text) | Claude |
| `<dir>ci/` (builder check) | counts as a change outside `<dir>` for the Draft PR, staleness and human-commit rules | treating proposals as run records (a `ci` chore would never get a PR) | Claude |
| Marked breaking (builder check) | `released_caller_version` in `caller_contract.json`; while behind, the newest CHANGELOG section's Upgrade notes name `/dante:init` | reading the contract at the last tag (a git dependency in `check_repo.py`) | Claude |
| Plan changes after approve (builder check) | the orchestrator writes them: a `deferred:` result field, and a DEV task appended from a "fix them" answer; no new plan gate | DEVOPS writing `plan.md` (outside its write limit); re-opening the gate (the human already chose) | Claude |

**Rev 17 decisions** (step 5(c) design, product and splitting, 2026-12-25; the user asked Claude to make these calls):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Product vs feature | `product` = from scratch (no source yet, or a new standalone component); same planning roles as `feature`; setup tasks first (DEV skeleton, then DEVOPS CI); `feature` ↔ `product` override | a separate DEVOPS "setup" mode (CI for a test command that doesn't exist yet would not run locally, against the `ci` mode's rule) | Claude |
| Context refresh in product | after every task, not only DEVOPS | after DEVOPS only (the skeleton task creates the stack before any DEVOPS task) | Claude |
| Child plan | the orchestrator copies the slice's task lines and covered `AC-n` from the parent; no planning roles; feedback revises `plan.md`, a scope change escalates to a `feature` run | SA re-planning each child (re-derives what the parent's plan gate approved, costs a full SA run) | Claude |
| Split parent end state | `stage: done` and `children:` committed, checklist comment, label removed, issue left open | closing the parent (children are still open); a `split` stage (a new label for a state nothing acts on) | Claude |
| Blocker override | a writer comment `/dante start` after the "blocked" notice | any writer reply (a question to dante would start the build) | Claude |
| Link fallback | dante's marker and a "Blocked by #…" line in every child body, so the API links are a convenience (`SP-23`) | requiring the APIs (a token without sub-issue rights would block splitting) | Claude |
| Local splitting | no sub-issues; one run builds every slice in `depends on:` order | separate local runs per slice (no issue numbers to link) | Claude |
| Product and split evals | `product` (an empty fixture, full build) and `split-plan` (plan only); the GitHub half of splitting is checked in the sandbox | a split eval with fake issues (the runner has no GitHub) | Claude |
| Who is a child (builder check) | dante's marker in a dante-written body and the parent's `children:` list; the sub-issue API only confirms | the sub-issue parent alone (a repo's own sub-issues would take the child path) | Claude |
| Parent docs in a child (builder check) | `<root>/<parent>/` excluded like `<dir>` in the Draft PR, staleness and human-commit rules and REVIEWER's diff | counting them (a PR would open after planning alone) | Claude |
| Split crash safety (builder check) | `split: pending` committed before `split`; a resume re-runs the idempotent split, never Walk tasks | `stage: building` alone (a resume would build every slice on the parent branch) | Claude |
| `/dante start` (builder check) | a writer's bare `/dante start` anywhere on a child with no branch; the blocked notice is edited in place; no events-file change (a branchless child has no cursor) | a `blocked_at` field and a newer-than rule in `dante_events.py` | Claude |
| Child inputs (builder check) | the child's `plan.md` is the scope; the parent's `requirements.md` / `architecture.md` are read-only context; the parent's `tasks.md` is never passed | passing the parent's requirements as the AC source (QA would check other slices) | Claude |

**Rev 18 decisions** (step 6 design, self-improvement, 2026-12-26; the user asked Claude to make these calls):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Judge input | the case's steps, its run folder's files (size-capped) and the diff stat, built by `evals_judge.py`; a fresh `claude -p` with no plugin and no tools | letting the judge explore the repo (it would grade what it found, not what dante wrote) | Claude |
| Judge answers | `yes` / `no` / `n/a` per `J-n` with one evidence line; advisory only, in its own report section | a score that gates the run (the design keeps mechanical checks as the gate) | Claude |
| Infra vs behavior | the audit never opens a PR for `ERROR`, `BUDGET` or a step log showing an API error, usage limit or tool-call parse error | fixing any FAIL (an API flake would become a prompt change) | Claude |
| Audit writes | one allow-listed script, `audit_pr.py`, enforcing the path limit, one open audit PR, and the branch name | letting the model run `git push` / `gh pr create` (auto mode refuses writes in Actions; the limits would be prose) | Claude |
| Weekly shape | one workflow, two jobs (evals, then audit), on the default branch; the report also goes to the job summary | reusing `evals.yml` (it is PR-scoped and takes cases from the base SHA) | Claude |

**Rev 19 decisions** (eval usage, 2026-12-27; the user asked to cut how much of the 5-hour usage limit the evals take, and Claude made these calls):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Eval model | one pinned model, `DANTE_EVAL_MODEL`, default `sonnet` (CI's) | the caller's default model (local runs used Opus and spent the limit several times faster than CI's runs) | Claude |
| PR eval trigger | once per PR, plus on each `evals` label; only paths local-mode evals exercise | every push to any of `skills/ agents/ commands/ templates/ scripts/` (10 full suites in two days, two of them for a judge-only change) | Claude |
| Weekly | skip a scheduled run with no change to evaluated paths in 7 days | always run | Claude |
| Foreground roles in evals | `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`, as in Actions; cost and turns in the report | background roles (each step's JSON held only the last result, so costs were undercounted) | Claude |
| Case selection by changed path | not now: most prompt PRs touch the orchestrator, which every case runs | a `covers:` list per case | Claude |

**Rev 20 decisions** (step 7 spikes SP-25–SP-30 in the sandbox, made public for them, 2026-12-27):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Sandbox for step 7 | `deniotokiari/dante-sandbox` made public: rulesets need a public repo or a paid plan | a new public repo; a GitHub Pro upgrade | user |
| Gate token | optional `DANTE_MERGE_TOKEN` (a human writer's fine-grained PAT), else `GITHUB_TOKEN` with the "no post-merge workflows" warning (`SP-25`) | PAT required; `GITHUB_TOKEN` only | user |
| Pushes after arming | also disarm on `pull_request: synchronize` from anyone but dante (`SP-26`: the new head merges) | disarm only at the start of dante runs (a human push without a comment would merge unreviewed) | Claude |
| Merge queue | refuse when the base has a `merge_queue` rule (`SP-30` not testable on a user-owned repo) | arm into the queue without knowing what `--match-head-commit` guarantees there | Claude |
| Rule 5 source | `rules/branches` (`SP-28`), 403 refuses | branch protection API (rulesets are what the backstops ask for) | Claude |

**Rev 21 decisions** (`/dante:init --automerge`, 2026-12-27):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Who sets up auto-merge | `/dante:init --automerge` sets "Allow auto-merge", a ruleset (required check + Code Owner review, only what's missing) and CODEOWNERS, locally with the person's `gh` login after their yes; the "dante never changes settings" rule keeps holding for every run in Actions | print the steps only (rev 20: several manual settings pages); let a dante run in Actions set them (its token would set its own backstops) | user (asked for minimum manual steps), Claude (local only) |
| Merge token input | `--merge-token-file` / `--merge-token-env`, read only by `dante_init.py merge-token`, checked (human writer, can read PRs), then `gh secret set` on stdin; a token in the command arguments is refused | `--merge-token <value>` (lands in the conversation and its history); creating the PAT by API (GitHub has none) | user (asked for an optional param), Claude (file or variable, not the value) |
| Existing CODEOWNERS | left alone, the PR body asks the person to check it covers the paths | appending dante's lines (the last match wins, so it would drop existing owners of those paths) | Claude |

**Rev 22 decisions** (eval outcomes and missing role results, 2026-12-27):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Usage limit in evals | `LIMIT` outcome, the remaining cases `SKIPPED`, exit 4; the workflows warn (weekly run 52011331947 went red on the account's 5-hour limit) | keep it an `ERROR` that fails the run (reads as a dante failure); retry after the reset inside the job (holds a runner for hours) | user (keep within the usage limits), Claude |
| Role reply without `dante-result` | the orchestrator re-dispatches the role once to report on the work it left, without redoing it; a second miss is `failed` (PR #30's `product` run stopped at T-5 with the work committed and passing) | stop at once (a long task's final message can drop the block); infer the result from commits and ticks (the orchestrator would grade DEV's work itself) | Claude |
| Stitch PNG download | `stitch_fetch.py` fetches the file's `downloadUrl` with `STITCH_API_KEY` and writes the PNG; UI/UX gets Bash only for it | the MCP `download_file` (returns ~100 KB of base64 text into the model's context, past the MCP output cap); the orchestrator downloading after UI/UX (UI/UX must view the PNG to list deviations) | Claude (SP-32) |
| Stitch in Actions | the `Stitch` step writes an MCP config (mode 600, in `$RUNNER_TEMP`) only when the optional `STITCH_API_KEY` secret is set; optional caller line, no `caller_version` bump | always configure the server (fails without a key); a new input (the secret alone says it) | Claude |
| Issue images in Actions | `gh_ops.py attachments` reads the issue's `body_html` signed `private-user-images` links, GitHub hosts only | the `user-attachments/assets` URLs with the token (need a browser session on private repos); fetching any `<img>` host (tells the author's server the runner's address) | Claude (SP-7) |
| Stitch in `/dante:init` | `--stitch` with `--stitch-key-file` / `--stitch-key-env` (like `--merge-token-*`): block line, checked secret, user-scope server with `${STITCH_API_KEY}` in the header, each after a yes and the data-goes-to-Google warning | a prompt in every init run (rev 15: Stitch is opt-in, not setup); the key as an argument (lands in the conversation); the key written into the MCP config | user (asked for setup through init), Claude |
| Gate on an already-green PR | merge at once with `--squash --match-head-commit <head>` when `--auto` fails with "clean status" (sandbox #82: CI finished before the gate) | wait and re-arm on the next event (no event comes once CI is done); refuse (every low-risk PR with fast CI would need a human) | Claude |
| Skipped session after a pin move | detect it (the action leaves no `execution_file`) and comment on the PR: "comment to run it again" | update the PR branch from the workflow (a `GITHUB_TOKEN` push starts no workflow, and the stale merge commit stays for this event); fail the job (a red run says less than a comment) | user (asked for the fix), Claude |

**Rev 23 decisions** (implementation review: security, tokens, speed, correctness, 2026-12-28):

| Topic | Decision | Rejected | Owner |
|---|---|---|---|
| Where redaction runs | inside the scripts that fetch the text (`gh_ops.py intake`, `dante_events.py`), so no session reads a raw issue or reply | a prompt step after reading (the raw text was already in the model's context, and it cost a Write and a Bash turn per event) | Claude |
| Orchestrator size | a core `SKILL.md` plus `references/*.md` read by mode, stage and pipeline (the whole skill was about a third of the input tokens of 72 measured runs) | one file (every turn pays for text the run can't use); a skill per pipeline (the shared rules would be copied) | Claude |
| Role models | PO `haiku`; BA, UI/UX, DEVOPS `sonnet`; SA, DEV, QA, REVIEWER `inherit` | all `inherit` (planning roles pay the session model's price); cheaper models for code and verdicts (the auto-merge gate relies on them) | Claude |
| Commits between the QA and review heads | the gate checks them; only QA's own commit (report plus test files) passes | trust any commit before the review head (code QA never ran on could auto-merge); rerun QA after every review | Claude |
| Long PRs | refuse auto-merge when GitHub's commit or file list may be cut (250 commits, 300 files) | judge the visible part (hides commits); page further (the API stops there) | Claude |
| Other bots' pushes | disarm auto-merge, like a human's | skip every bot (a formatter or dependency bot's push would merge unreviewed) | Claude |
| `max_runs_per_issue` | counted from `runs` in `status.md` by the events step, before Claude starts; asks once, and a writer's `more` adds another cap's worth | a check in the orchestrator prompt (spends a session to say it may not run) | Claude |
| `-r<n>` branches | no run starts from them until re-runs are built (A8); the merged path still accepts them | route them to `dante/<n>` (the run would act on another PR) | Claude |
| DEVOPS and DEV skills by mode | not split | load them on demand (saves 1–2k tokens but costs one more turn of about 10k) | Claude |
| Blob-less checkout | not used | `filter: blob:none` (the events step runs `git show` with no stored credentials, so a private repo could fail to fetch the blob; no measured need) | Claude |
