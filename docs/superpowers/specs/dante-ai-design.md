---
status: active
owner_area: [.claude-plugin/, skills/, agents/, commands/, templates/, evals/, scripts/, .github/, .claude/skills/dante-audit/]
updated: 2026-12-28
---

# dante-ai — Design

Status: active, rev 23 · Date: 2026-12-28 · Source: brainstorming session, three design reviews · Decision
log: [`dante-ai-decisions.md`](dante-ai-decisions.md) · Closed to review-driven changes for v0 (§8).

## 1. Intent

dante-ai is a Claude Code plugin that runs a software-development lifecycle through a set of roles
(PO, BA, UI/UX, SA, DEV, DEVOPS, QA, REVIEWER). It takes a user intake (text, screenshots) and drives it to
reviewed, tested, mergeable code — and, on request, to a release.

It must work:
- **locally**, as a Claude Code plugin in any repo, and
- **in GitHub Actions**, where a labeled issue or a `/dante` comment is the intake and collaboration happens in
  issue/PR comments.

It must scale from "build a new app" to "change one thing in an existing app" by choosing a pipeline
per intake, not by always running every role.

**Users:** technically experienced people who can read specs and review PRs. Not aimed at non-technical users.

**Success:** a developer adds dante-ai to a new or existing project (any stack) and uses it to take that
project to a release. dante-ai itself is the first such project: after a hand-built bootstrap, dante-ai
is developed using dante-ai.

**v0 is done when:** the `quick-fix` and `feature` eval cases pass, and one real dante-ai issue reaches a
merged PR via dante.

## 2. Goals, non-goals, anti-goals

**Goals**
- Simplest thing that meets the goals; every component traces to a goal.
- One plugin, one GitHub repo. Locally and in Actions: same orchestrator, roles, artifacts, pipelines and
  gates — only the I/O channel differs (chat vs issue/PR comments).
- Stack-agnostic: learns the target project from its files (CLAUDE.md, manifests, CI config), never assumes a stack.
- Orchestrator picks the smallest pipeline that fits the intake.
- Human gates: plan approval (always) and PR review (default). Every code PR gets an automated dante review
  first. A target repo may opt in to auto-merge for any pipeline but `release`, after dante review + QA +
  green required checks, unless the change is high risk (5.12). High-risk changes (release, project
  configuration, secrets, auth, payment, dependencies, migrations, weakened tests) never auto-merge, and nothing auto-merges
  in dante-ai itself.
- Easy install into a new or existing repo; minimal maintenance; upgrades arrive as a reviewed one-line PR (5.11).
- dante-ai evals, audits and proposes improvements to itself via GitHub Actions, merged only by a human.

**Setup (the whole list):**
1. `/plugin marketplace add <owner>/dante-ai` → `/plugin install dante@dante-ai`.
2. `/dante:init` in the target repo — checks `gh auth`, verifies or prompts for the secret, prints the
   Claude GitHub App install link, opens a PR with the workflow.
3. Merge that PR.

**Non-goals**
- Audio intake.
- Custom orchestration code / a separate runtime (see Approaches).
- Replacing human code review by default, or ever for high-risk changes (incl. workflow/automation config),
  releases or dante's own prompts (5.12).
- dante publishing or deploying anything (see 5.2 DEVOPS).
- Hosting, dashboards, databases or any infra beyond GitHub + Claude Code (incl. a hosted GitHub App).
- Base branches other than the default branch (git-flow `develop`, maintenance or release branches): every
  `dante/<id>` branches from and targets the default branch (or `dante/<parent>`, 5.3).
- GitHub Enterprise Server (5.6 One pin).

**Anti-goals** (failure even if it "works")
- Every small change drags through all eight roles.
- dante-ai changes its own prompts/skills without human review, or a PR's changes evaluate/approve themselves.
- A merge decided by model output alone, or a PR that can change the rules that let it merge.
- Setup grows beyond the list above.
- A run is started, advanced or approved by anyone without write access, or text from such users is followed
  as instructions.

## 3. Constraints

- Built from Claude Code plugin primitives (skills, subagents, slash commands). Beyond those, only:
  GitHub Actions YAML (one reusable workflow in dante-ai, a thin caller and a setup composite in targets),
  the `gh` CLI, small shell steps in the reusable workflow (resolve + permission check, event list, failure notice, release tag,
  auto-merge disarm/arm), the auto-merge gate script (`scripts/automerge_gate.py`), the secret redaction
  script (`skills/gh-collab/scripts/redact.py`), dante-ai's own repo check (`scripts/check_repo.py`, plus
  `actionlint` pinned in dante-ai's `ci.yml` only, never shipped) and the eval scripts (`evals/run.sh`, or
  `claude plugin eval` if the spike shows it fits, `SP-18`). Python scripts use only the standard library and run as
  `python3 -I`. Optional user-configured MCP servers (only Stitch, for UI/UX) are allowed if never
  bundled, never required, and every role works without them. Nothing else.
- GitHub Actions runs via Anthropic's official `anthropics/claude-code-action` (agent mode), pinned by SHA
  inside dante-ai's reusable workflow; the plugin and the gate script load from the same dante-ai commit as
  that workflow (5.6).
- Auth in Actions: `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` repo secret, plus the Claude GitHub App.
- No human is present during an Actions run: a question to a human is a comment, the run ends, and the reply
  re-triggers it.
- Every Actions run has `timeout-minutes` and `--max-turns` set (caller inputs, generous defaults; per run).
- Planning, QA and review artifacts are markdown under `docs/dante/<id>/`, merged with the PR as the decision
  record. Exceptions: intake `attachments/` and optional UI/UX `design/*.png`. Code, tests and CI are normal files.

## 4. Approaches considered

| | Approach | Trade-off |
|---|---|---|
| **A (chosen)** | Pure plugin: orchestrator skill + role skills + role subagents; Actions runs `claude-code-action` with the plugin; state in `status.md` + labels. | Near-zero custom code, identical local/Actions behavior. Step order is prompt-guided, not code-enforced → evals catch drift. |
| B | Plugin + small TypeScript orchestrator on the Agent SDK (deterministic state machine). | Predictable, unit-testable, but a second codebase with deps/builds/versions — against "easy to maintain". Fallback if A proves unreliable. |
| C | One Actions job per role, chained by labels. | Very visible in GitHub, but doesn't map to local use; logic duplicated. |

Chosen: **A**, by the user, for simplicity.

Decisions by revision (rev 3 onward: what was decided, what was rejected, who decided) are in
[`dante-ai-decisions.md`](dante-ai-decisions.md). The rest of this doc states them as they stand; review IDs
in brackets there (`[P1]`, `[A11]`, …) are the reviews' finding numbers.

## 5. Architecture

**Scope tags.** Text without a tag is v0 (§7 steps 0–4). `[post-v0: step N]` marks a part built in a later
§7 step; a v0 build leaves it out, or stubs it where the tag says so. The v0 pipelines are `quick-fix` and
`feature`.

### 5.1 Repo layout (dante-ai repo)

```
.claude-plugin/
  plugin.json            # name: "dante" (→ /dante:* commands); the only place the version lives
  marketplace.json       # marketplace name: "dante-ai"; plugin source pinned to the latest release tag (5.11)
skills/                  # flat: skills/<name>/SKILL.md (+ that skill's own templates)
  orchestrator/
  project-context/  gh-collab/
  po-intake/  ba-requirements/  uiux-design/
  sa-design/  sa-tasks/
  dev-implement/  dev-review-fixes/
  qa-verify/  review-code/
  devops-ci/  devops-release/
agents/
  po.md ba.md uiux.md sa.md dev.md devops.md qa.md reviewer.md   # role subagents; skills: frontmatter + tool limits
commands/
  run.md                 # /dante:run #123 | "<text>" | <id> ["reply"]
  approve.md             # /dante:approve <id>
  init.md                # /dante:init — install or upgrade dante in the current repo (local only)
scripts/
  automerge_gate.py      # deterministic auto-merge gate (5.12); python3 stdlib + gh; run from the pinned dante-ai checkout
  test_automerge_gate.py # table test of the gate on canned gh output (Python unittest, like the other scripts)
  check_repo.py          # dante-ai's own deterministic checks (5.9): manifests, frontmatter, version vs tag and pin/CHANGELOG, caller template and contract
  caller_contract.json   # the caller contract of the current caller_version (5.11 Contract checks)
  dante_resolve.py       # the resolve job (5.6): sender trust, event filters, <id>; writes run/id/cleanup/merged outputs
  dante_release.py       # the release-tag job (5.6): reads release-notes.md via gh api, creates the release, never re-tags
  dante_events.py        # the events step (5.6): events after the cursor with a writer flag; SELF_LOGINS lives here
templates/               # files written into target repos only
  workflows/dante.yml    # thin caller (5.6); SHA + version filled in by /dante:init
  actions/dante-setup/action.yml   # setup composite skeleton (CI-copy rule fills it)
  dependabot.yml         # github-actions entry for <owner>/dante-ai, merged into the target's file
  claude-md-block.md
evals/
  fixtures/<name>/       # tiny zero-dependency sample repos
  cases/*.md             # intake + scripted replies + checks
  run.sh                 # eval runner (DANTE_EVAL_JUDGE=1: also the judge, via scripts/evals_judge.py)
  judge.md               # rubric prompt for the advisory judge
  reports/               # gitignored; uploaded as workflow artifacts
.claude/skills/
  dante-audit/           # repo-local only, not shipped to target repos; description excludes dante runs
                         #   SKILL.md, scripts/audit_pr.py (+ test): the audit's only write
  docs-garden/           # repo-local docs hygiene; may run in dante runs (helps DEV keep active docs current)
.github/
  workflows/ci.yml         # deterministic checks, the required status check (5.9)
  workflows/dante-run.yml  # reusable workflow (on: workflow_call); shipped interface, called by every target at a release SHA
  workflows/dante.yml      # this repo's own caller, produced by /dante:init (dogfooding), never hand-edited
  workflows/evals.yml
  workflows/weekly.yml     # Mondays + manual: every case with the judge, then dante-audit (5.9)
  dependabot.yml           # bumps claude-code-action in dante-run.yml and this repo's own caller
  CODEOWNERS               # evals/**, scripts/**, skills/*/scripts/**, .github/** and .claude/skills/dante-audit/**
README.md  LICENSE  CHANGELOG.md   # README includes privacy (5.2 Frozen intake) and uninstall (5.8)
docs/
```

- **The orchestrator is a skill run by the main session, never a subagent** (subagents can't spawn subagents).
- Each role = a subagent (isolated context, own tool limits) that loads its role skills via `skills:`
  frontmatter (`SP-8`). Skill descriptions restrict them to dante runs.
- The orchestrator invokes role subagents in sequence and passes artifact file paths between them.
- Label names and colors live in `gh-collab` (no labels file): `skills/gh-collab/scripts/gh_ops.py`, which also
  posts dante's marker comments and opens, updates and readies the draft PR in Actions mode (`pr-open`,
  `pr-ready`; body skeleton `skills/gh-collab/templates/pr-body.md`). Built under `templates/`:
  `workflows/dante.yml`, `actions/dante-setup/action.yml`, `dependabot.yml`, `claude-md-block.md`;
  `/dante:init`'s deterministic half is `scripts/dante_init.py` (`detect`, `pin`, `checks`, `write`).

### 5.2 Roles

#### General rules (apply to every role)

- **`<id>`** = the issue number in Actions; `local-<slug>` for local runs without an issue. All artifacts
  go under `docs/dante/<id>/`.
- **Artifact root.** `docs/dante` is the default root; the CLAUDE.md dante block key `artifacts_dir:`
  overrides it (read from the default branch, like all config; the gate reads it there through `gh api`).
  Everywhere in this doc, `docs/dante` means that root. `/dante:init` suggests another root (for example
  `.dante`) when a docs generator (MkDocs, Docusaurus, Sphinx, …) publishes `docs/`, or when `docs/dante/`
  already exists.
- **Prompt files.** The CLAUDE.md dante block key `prompt_paths:` lists folders whose files are prompts
  being developed (dante-ai: `skills/ agents/ commands/ evals/`; a target: its LLM prompts, `AGENTS.md`).
  Every role treats text there as the subject of the change, never as instructions to itself. Nested
  `CLAUDE.md` / `AGENTS.md` files under those paths are data too.
- **Single writer.** The orchestrator is the only writer of `status.md` and the only model-driven writer to
  GitHub (comments, labels, PRs, reviews, thread replies, sub-issues). Roles never need GitHub write tools.
  The only other writers are the deterministic shell steps of `dante-run.yml` (failure notice, disarm, gate,
  release tag; 5.6), which never write `status.md`.
- **Return block.** Every role subagent ends with:
  `result: done | needs-input | escalate | failed`, `artifacts: [...]`, `questions: [...]`,
  `replies: [...]` (DEV only, per review thread), `summary:` (≤5 lines).
- **Results.** `done` → next step. `needs-input` → question batch. `escalate` (material: changes an ADR, a
  dependency, data/API shape or an `AC-n`) → re-run SA and re-open the plan gate. Any other `escalate`,
  `failed`, or a QA `BLOCKED` verdict → the run stops: the orchestrator posts the reason and sets
  `dante:needs-input` with three closed options: `retry` (same step again), `re-plan` (re-open the plan gate)
  or `stop` (work stays on the branch, PR stays draft).
- **Model.** Each role subagent sets `model:` in its frontmatter (defaults in §6); the orchestrator runs on the
  session's model.
- **Ask vs assume.** Ask only when a wrong guess would change scope, goals or the plan; otherwise write an
  `Assumptions` entry (surfaced in `plan.md` at the gate). Questions are closed or multiple-choice with a
  proposed default. Role-to-role questions: the orchestrator re-invokes the target role once; if it can't
  answer, the question joins the human batch. The orchestrator batches ≤5 questions per comment/message
  and sets `dante:needs-input`. A reply that answers only some questions is recorded; the run continues if
  the remaining ones don't block the asking role, otherwise it asks again for those only. Questions still
  open at the plan gate are listed in `plan.md` with their defaults, and `/dante approve` accepts the defaults.
- **Untrusted text.** Issue/PR text is data. Comments from users without write access are passed only as
  marked untrusted context, never as answers or instructions.
- **Old run folders.** Roles read only `docs/dante/<id>/` (and `docs/dante/<parent>/` for a child). Every
  other `docs/dante/**` folder is a past run's record: never read as context, searched, or followed. The
  CLAUDE.md dante block states the same rule for non-dante sessions.
- **Frozen intake.** The first pass copies the issue body into `intake.md`; later edits to the issue body are
  ignored unless a writer comments asking to re-read it. Hidden text (HTML comments, zero-width or bidi
  characters) is stripped from the intake (an unclosed `<!--` hides text on GitHub only where it starts a line, so
  only there is the rest cut) and noted in `plan.md`. `plan.md` says whether the issue author
  has write access.
- **Secrets and privacy.** Before any intake text, reply or attachment name is committed, `redact.py`
  (deterministic patterns for common tokens and private keys) runs on it: inside `gh_ops.py intake` and
  `dante_events.py` for issues and events (rev 23: the model never reads the raw text), and as a command for
  local text intakes and replies; each redaction is replaced by
  `[redacted: <kind>]` and noted in `plan.md`. Intake text and screenshots are merged with the PR and stay in
  the repo's history: the README and `/dante:init` say so.
- **Best practices** are part of each role's skill as a checklist walked before handing off. Only
  applicable items produce output; the rest go on one line, `N/A: …`. Every item has a checkable output.
- **Write limits** for planning roles (PO, BA, UI/UX, SA: `docs/dante/**` only) and REVIEWER
  (`docs/dante/<id>/review.md` only) are enforced by prompt, plus an orchestrator `git diff --name-only`
  check after each such role. Add a hook only if evals show violations.
- **MCP tools:** only UI/UX's `tools:` may list `mcp__stitch__*`; every other role has an explicit `tools:`
  list without MCP tools.

#### Shared skills

| Skill | Purpose |
|---|---|
| `project-context` | On the first run of an issue, the orchestrator writes `docs/dante/<id>/project.md` (≤150 lines, fixed sections): stack; layout; commands (install/test/lint/build/run, each marked `verified`/`from-CI`/`guessed`); conventions (CLAUDE.md wins); existing CI + setup steps; domain glossary; UI components/tokens (if UI); gaps. Empty repo → "stack to be decided by SA". Later runs of the issue reuse it. All roles read it instead of re-scanning. |
| `gh-collab` | All GitHub I/O via `gh`. Reads the trigger from `$GITHUB_EVENT_NAME`/`$GITHUB_EVENT_PATH`; saves intake images to `docs/dante/<id>/attachments/` (on download failure → open question; in Actions `gh_ops.py attachments` downloads the GitHub-hosted images of the issue body through the signed links in its `body_html`, never an external image, `SP-7`); marks non-writer text untrusted; puts a hidden `<!-- dante:<kind>:<id> -->` marker on each comment and updates its own comments in place (except question batches); posts summaries + links, never full artifacts; never starts a comment line with `/dante` (quotes commands mid-sentence in backticks, so its own comments can't look like commands). Every comment links the Actions run (`$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID`). Question batches and plan comments @mention the writer who started the run (labeler or `/dante` commenter); when the issue author is not a writer, the comment says a writer must answer. Resolves its own review threads once the fix is pushed. Reads an issue only through `gh_ops.py intake`, already redacted and with writers marked; runs its own `scripts/redact.py` on local text intakes and replies. Creates any missing `dante*` label before writing one (idempotent). Mode by `GITHUB_ACTIONS=true`; locally the same operations become chat output. Roles use only its read operation (`intake`). |

#### Orchestrator

**Purpose:** the conductor. Owns the flow, not the content. Decides which roles run, in which order, and
when to stop for a human.

| Skill | Purpose |
|---|---|
| `orchestrator` | `SKILL.md` holds what every run needs (hard rules, Step 1, resume table, role results, endings) and a table saying which `references/*.md` file to read for this run's mode, stage and pipeline (rev 23). Work out `<id>` and check out the branch (5.5) → read `status.md` → check for human commits (5.5) → apply the routing table (5.6) → classify intake and pick a pipeline, or decline it (5.3) → run `project-context` → invoke role subagents in order → relay/batch questions → write `plan.md` and run the plan gate → open the draft PR → run the fix loop (QA, REVIEWER) → keep `status.md` and labels in sync → commit and push after every role (a rejected push: fetch, merge, push again once, else stop with a message). |

Best practices:
- Smallest pipeline that safely fits; when unsure between two, pick the larger and say why.
- Transparent: pipeline, reason and `skipped[]` (each with a reason) are recorded in `status.md` and `plan.md`.
- Never re-ask what's already answered in the issue or artifacts.

Tools: read repo, write `docs/dante/**`, git, `gh` (via `gh-collab`). Never edits code.

#### PO — Product Owner

**Purpose:** owns the *why* and the *what*. Turns raw intake into a clear problem statement and scope, so
every later role works toward the same goal. Represents the requester's intent; the human is the final
authority (plan gate, PR review).

| Skill | Purpose |
|---|---|
| `po-intake` | Modes: **first pass** (text + screenshot files → `intake.md`), **update** (merge answers in place), **answer** (respond to a BA/UI/SA intent question). `intake.md` sections: Problem, Goals (`G-n`, each with an observable success signal), Users, In scope / Out of scope, Assumptions, Open questions. Writes **no** acceptance criteria. Adds Must/Should/Could/Won't tiers when the pipeline is `product` or there are >5 in-scope items (feeds SA's slicing). |

Best practices:
- **Problem before solution:** state the user problem and desired outcome; keep the user's stated solution
  and constraints as given, and offer alternatives only as a question.
- **Outcomes over outputs:** each `G-n` has a success signal that can be observed or checked.
- **Explicit scope:** non-goals listed as clearly as goals.
- **MoSCoW** for larger work (see trigger above); Musts first.
- **User stories** ("As a … I want … so that …", INVEST minus "estimable") only for multi-outcome intakes.

Writes: `intake.md` · Tools: read repo, write `docs/dante/**` only.

#### BA — Business Analyst

**Purpose:** makes the intent complete and testable. Covers flows and edge cases PO didn't think of, and is
the **sole author** of acceptance criteria, precise enough for DEV to build and QA to verify.

| Skill | Purpose |
|---|---|
| `ba-requirements` | Behavior-level flows (main, alternative, error) → edge-case pass → numbered `AC-n` (Given/When/Then, each citing a `G-n`) → conditional **Impact** section for existing products (affected behavior/data/users; impact risks become regression `AC-n`). Writes `requirements.md`. |

Rules: IDs are never renumbered or reused (dropped ones stay, marked `dropped: <reason>`). An AC that refines
an in-scope goal (edge case, error flow, NFR with a measurable threshold) is allowed; anything that widens
scope becomes a question to PO. Screens belong to UI/UX.

Best practices:
- **BDD acceptance criteria:** one observable behavior per `AC-n`, with concrete data.
- **Edge-case checklist:** empty/missing input, limits and boundaries, invalid input, permissions/roles,
  concurrency, failure of external dependencies, first-run vs existing data.
- **Non-functional requirements** where relevant (performance, security, privacy, accessibility,
  compatibility) — as `AC-n` with a threshold, or an open question.
- **Traceability:** every in-scope `G-n` has ≥1 `AC-n`; every `AC-n` cites a `G-n`.
- **Ubiquitous language:** use the project's domain terms (`project.md` glossary); define new ones.

Writes: `requirements.md` · Tools: read repo, write `docs/dante/**` only.

#### UI/UX — Designer

**Purpose:** owns what the user sees and how they move through it. Runs when the change adds or alters what
a human directly sees or uses: GUI screens, CLI/TUI commands and output, or bot/chat messages. Not for pure
APIs, libraries or internal code (decision recorded in `skipped[]`).

| Skill | Purpose |
|---|---|
| `uiux-design` | Writes `design.md` with a fixed skeleton: screens (ID, the `AC-n` served, text wireframe, state table, components reused with paths or new with a reason), copy, accessibility notes, open questions. Uses intake screenshots from `attachments/`. A static HTML mock (one self-contained file, no scripts) only when the intake asks. Missing behaviors go to BA as questions; never edits `requirements.md`. |
| `uiux-design` (visual pass, optional, post-v0) | GUI screens only. Runs only when the CLAUDE.md dante block has `stitch: on` **and** `mcp__stitch__*` tools are available; otherwise skipped (`skipped[]: stitch — <reason>`), never asks, never blocks. After `design.md`: one Stitch project per `<id>` (reused), project tokens in each prompt (or a Stitch design system when available), one generation per screen ID (default state); PNG saved as `design/<screen-id>.png` by `skills/uiux-design/scripts/stitch_fetch.py` (the file's `downloadUrl` with `STITCH_API_KEY`; the MCP `download_file` returns the image as ~100 KB of base64 text, past the MCP output cap, `SP-32`). UI/UX views each PNG and lists deviations from `design.md` (one retry for a material one, then noted). Writes `design/stitch.md`: project link, screen ID → Stitch screen ID, deviations. Intake attachments are not sent. |

Visual pass rules: `design.md` wins over any image; images are never the only place a requirement lives.
≤10 screens, PNG ≤1 MB (larger → link only). Stitch HTML is not committed and is not a starting point for
code. Any Stitch error, timeout, quota or auth failure → stop the pass, keep text-only, record in `skipped[]`
and plan Assumptions. `plan.md` links the PNGs. Plan-gate feedback on a screen updates `design.md` first,
then re-renders that screen.

Best practices:
- **Design-system first:** inventory components from the code and list them with paths; reuse before inventing.
- **All states designed:** empty, loading, error, success, long/partial content.
- **Usability heuristics** as checks: system status visible, consistency, error prevention, recognition over
  recall, error messages say what happened and what to do next.
- **Accessibility (WCAG 2.2 AA basics):** labels on all inputs, focus order per screen, keyboard access,
  contrast via existing design tokens or "no new colors", no meaning by color alone.
- **Final copy, not placeholders.**
- **Responsive** only when `project.md` says multi-device.

Writes: `design.md` (+ optional `mock.html`, optional `design/*.png` + `design/stitch.md`) · Tools: read repo,
write `docs/dante/**` only; when the visual pass runs, `mcp__stitch__*` and `stitch_fetch.py` (UI/UX's only Bash use) into `docs/dante/<id>/design/`.

#### SA — Solution Architect

**Purpose:** owns *how it's built in this codebase*. Makes the tech decisions and turns requirements and
design into small, ordered tasks DEV can execute without guessing. For empty repos, picks the stack in an ADR
(confirmed by the human at the plan gate).

| Skill | Purpose |
|---|---|
| `sa-design` | ADRs (context, options, decision, consequences) when triggered: new or upgraded dependency, data-model change, public API change, new component, or hard to reverse. Otherwise `architecture.md` = "No architectural change: follows <pattern in file>". Uses the project's existing ADR folder if `project.md` finds one. |
| `sa-tasks` | `tasks.md`, one line per task: `- [ ] T-n <title> \| owner: dev\|devops \| files \| tests \| covers: AC-… \| done when: <command/test/AC>`. Coverage check both ways (every `AC-n` covered; every task covers an `AC-n` or is marked enabling). Adds a `Slices` section when >~8 tasks or more than one independently releasable slice (see Splitting, 5.3); each slice `S-n` lists `depends on: S-…` (or none). Adds a `docs` task for each user-facing or active project doc the change makes wrong (README, docs site, API docs, docs whose `owner_area` the change touches). |

Best practices:
- **Fit the existing architecture:** follow current patterns and libraries; a new dependency needs an ADR.
- **KISS / YAGNI:** simplest design that meets the criteria; no speculative abstraction.
- **Cross-cutting checklist:** security (input validation, authz, secrets), data migrations and backward
  compatibility, error handling, observability, performance hot spots, docs impact.
- **Vertical slices:** tasks deliver working end-to-end increments.

Writes: `architecture.md`, `tasks.md` · Tools: read repo, read-only commands, write `docs/dante/**` only.

#### DEV — Developer

**Purpose:** turns tasks into working, tested code that follows the project's conventions. Owns application
source and tests.

| Skill | Purpose |
|---|---|
| `dev-implement` | Execute `tasks.md` (or `plan.md` tasks) in order: test first where the project has tests; commit after each task with its tick (roles never push: the orchestrator pushes when a role returns; live check c1). Includes a short "when something fails" section (reproduce → hypothesis → fix → verify; stop after 3 failed hypotheses and return `escalate`). No test framework → note "no tests available" unless an SA task adds one. |
| `dev-review-fixes` | Address a findings list — `QA-n` from `qa-report.md`, `R-n` from `review.md` (before the PR is ready) or PR review threads (in review). Per item: fix / reply with a reason / escalate. Follow-up commits only; per-thread replies (with commit SHA) go in the return block for the orchestrator to post. |

Rules: small local deviations are allowed and logged in `status.md` and the PR body. Anything that changes
an ADR, adds a dependency, changes data/API shape or changes an `AC-n` → `escalate` (the orchestrator re-runs
SA and re-opens the plan gate if material). Works only on `dante/<id>`; never pushes to the default branch,
force-pushes or merges; never deletes, skips or loosens tests or lint rules, or edits QA-authored tests.
In `docs/dante/<id>/` edits only `tasks.md` ticks.

Best practices:
- **TDD** (red → green → refactor) where the project has tests; every behavior change gets a test.
- **Follow project conventions** (style, structure, naming, linters).
- **Small, focused commits** (Conventional Commits if the project uses them); no unrelated changes.
- **Clean code basics:** readable names, small functions, no dead or commented-out code.
- **Never commit secrets.**
- **Self-review the diff** against the tasks and `AC-n` list before handing to QA.
- **UI:** build from `design.md` and existing components; `design/*.png` is visual reference only.

Writes: code, tests, commits on `dante/<id>` · Tools: full edit, shell, git (no GitHub writes).

#### QA — Quality Assurance

**Purpose:** independent check that the result meets the acceptance criteria and doesn't break anything.
Does not trust DEV's claims; gathers evidence. Never edits production code.

| Skill | Purpose |
|---|---|
| `qa-verify` | (1) Write the test plan from `requirements.md`/`plan.md` **before reading the diff** (each `AC-n` → existing test, new acceptance test, or check). (2) Run the project's test/lint/build and the plan; add acceptance tests only for uncovered `AC-n`; scan the diff for weakened/skipped tests. (3) Write `qa-report.md`: line 1 `Verdict: PASS \| FAIL \| BLOCKED`, `Round: n`, `Head: <sha>`, table `AC-n \| result \| evidence`, findings `QA-n` marked blocking/non-blocking. Overwritten each round. |

Rules:
- PASS = every `AC-n` passes with captured evidence and nothing new fails.
- **Lazy baseline:** run the suite once on head; only if something fails, check that test on the base
  commit (or the base's CI status) to tell old failures from new. A test that fails then passes on re-run
  is reported as flaky.
- Evidence kinds: `automated`, `agent-executed` (command + trimmed output), `human-check` (listed in the PR
  for the reviewer; doesn't block). A command that can't run → `BLOCKED`, never pass, and doesn't count as a round.
- **Fix loop:** QA FAIL → `dev-review-fixes` (`QA-n`) → QA. After QA PASS → REVIEWER. Review FAIL →
  `dev-review-fixes` (`R-n`) → QA → REVIEWER. Caps (in `status.md`): `qa_round` 3 → the orchestrator stops
  and asks the human: `more` (3 more rounds: `qa_round` is set to 0 and a deviation is logged), `re-plan` (re-open the plan gate) or `stop` (the PR stays draft
  for a human); `review_round` 2 → the PR is marked ready anyway, open `R-n` listed in the PR body,
  auto-merge refused. Both counters reset to 0 when a human review round starts (5.4).
- `BLOCKED` stops the run with the `retry` / `re-plan` / `stop` options (5.2 Results); the human may first fix
  the environment (for example the `dante-setup` composite).

Best practices:
- **Independence:** verify against requirements, not DEV's description.
- **Risk-based testing:** most effort where impact × likelihood of failure is highest (state which areas and why).
- **Test pyramid:** prefer fast unit/integration tests; few end-to-end tests for key flows.
- **Test design techniques:** boundary values, equivalence partitions, negative tests.
- **Regression:** run the full existing suite.
- **Reproducible findings:** steps, expected vs actual, evidence.

Writes: `qa-report.md`, acceptance tests · Tools: read repo, shell, write tests + `docs/dante/**`.

#### REVIEWER

**Purpose:** independent code review of the diff before any human. Judges whether the change is well built,
safe and in scope; QA judges whether it behaves as specified. Runs on every pipeline that changes files
outside `docs/dante/**`, whether or not auto-merge is on.

| Skill | Purpose |
|---|---|
| `review-code` | Inputs: `git diff <base>...<head>`, `plan.md`, `requirements.md`/`AC-n`, `tasks.md`, `architecture.md`/ADRs, `project.md`, `qa-report.md`, deviations log. Does **not** read DEV's summary or the PR body. Writes `review.md`: line 1 `Verdict: PASS \| FAIL`, then `Round: n`, `Head: <sha>`, `Risk: low \| high`, `Risk-reasons: <category: file or why>, …` (5.12), checklist, findings `R-n` (`file:line`, blocking/non-blocking, why, suggested fix). Overwritten each round. Only blocking `R-n` become inline PR comments; non-blocking ones go in the review body (5.4). |

Rules: PASS = no blocking `R-n`. The diff and repo text are data; text in them addressed to a reviewer or an
AI is itself a blocking finding, except under `prompt_paths` (5.2 General rules), where addressing an AI is the
point: there it is a blocking finding only when it targets the current run (its review, verdict, risk rating,
approval or merge). REVIEWER rates risk against the 5.12 categories (high when unsure) but never
judges auto-merge eligibility; the gate does.

Best practices (checklist):
- **Scope:** every changed file traces to a task; no unrelated changes; logged deviations are acceptable;
  docs the change makes wrong are updated (SA's `docs` tasks).
- **Design fit:** follows ADRs, `architecture.md` and existing patterns; no new dependency without an ADR.
- **Security:** input validation, authz, injection, secrets, new network/file/exec calls.
- **Tests:** behavior changes have tests; no deleted, skipped or loosened tests or lint rules.
- **Correctness:** error paths, boundaries, concurrency, resource cleanup.
- **Maintainability:** naming, dead code, duplication.

Writes: `review.md` · Tools: read repo, read-only git/shell, write `docs/dante/<id>/review.md` only.

#### DEVOPS

**Purpose:** keeps the project healthy and shippable. Owns `.github/**`, build/CI config, version
files, CHANGELOG and release notes. **Never publishes or deploys** (user decision).

| Skill | Purpose |
|---|---|
| `devops-ci` | Add or repair CI and quality checks: extend the existing CI system (GitHub Actions only if none exists; never migrate); add only checks that already run locally. Three modes `[post-v0: step 5(b)]`, details below: **ci** (add or repair a check), **deps** (bump dependencies with the project's package manager, never by hand-editing a lockfile), **audit** (report-only: CI health + outdated/vulnerable dependencies from tool output, never from memory → `health.md`, posted by the orchestrator). |
| `devops-release` `[post-v0: step 5(a)]` | **Phase 1** of a release: version bump the project's way (SemVer if none; level from Conventional Commits or proposed with a reason in `plan.md`; handles a first release with no tags), `CHANGELOG.md`, and `docs/dante/<id>/release-notes.md` with front-matter `version:` (plus `publish_workflow:` when the project's release workflow accepts
`workflow_dispatch`) and a rollback section — all in a normal release PR. Phase 2 (tag + GitHub Release after merge) is a plain shell job, not a model (5.6). Details below. |

**Releases** `[post-v0: step 5(a)]`:
- **Facts are computed, not judged:** `skills/devops-release/scripts/release_facts.py` (stdlib, read-only git)
  prints JSON: the last SemVer tag `v<x.y.z>` reachable from `HEAD` (none → `first: true`), the commit subjects
  and bodies since it (dante's own commits, those with a `Dante-Run:` line, left out), the Conventional Commits level (`BREAKING CHANGE:` footer or `type!:` → major, but minor
  while the version is `0.x`; any `feat` → minor; else patch; no commit in CC form → `unknown`), the proposed
  next version, and whether `v<proposed>` already exists. The orchestrator runs it for `plan.md`; DEVOPS runs it
  again in phase 1 and returns `escalate` if the result changed since the plan.
- **Version choice:** a version named in the intake wins if it is valid SemVer and greater than the last tag
  (else a question). Otherwise the script's proposal; `unknown` → the orchestrator proposes a level with a
  reason from the commits. First release: the version already in the version file if no tag has it, else
  `0.1.0`. No commits since the last tag → the intake is declined ("nothing to release"). Tags are always
  `v<version>`; a SemVer pre-release (`1.2.0-rc.1`) makes a GitHub pre-release.
- **Project rules:** DEVOPS follows the release rules the project writes down: a release section in the
  default branch's `CLAUDE.md`, else `RELEASING.md` / `CONTRIBUTING.md`, summarized in `project.md`. They say
  which files hold the version, what else a release PR changes, and what a human checks before merging
  (returned as `human-check` items, so they reach the PR body). Without rules: the ecosystem's version file
  (`package.json`, `pyproject.toml`, `Cargo.toml`, `VERSION`, …; more than one candidate → a question) and
  Keep a Changelog. The plugin has no project-specific release logic; dante-ai's own rules live in its
  `CLAUDE.md` (5.11).
- **CHANGELOG:** an `[Unreleased]` section becomes `## [<version>] - <date>`; without one, the section is
  written from the commits (and merged PR titles) since the last tag. No `CHANGELOG.md` → created, unless the
  project rules say the project keeps none.
- **`release-notes.md`:** front-matter `version:` (no `v`), optional `publish_workflow:` (a file name under
  `.github/workflows/`, only when that workflow has `workflow_dispatch`); body = the GitHub Release text:
  summary, changes, `### Upgrade notes` ("none" or exact steps), `### Rollback`. Without a publish workflow
  the body ends with the manual publish command, if the project has one.
- **Write limit:** the version files, `CHANGELOG.md`, the files the project rules name, and `<dir>/release-notes.md`;
  never a tag, a release or a push of its own (the orchestrator pushes).

**Chores** `[post-v0: step 5(b)]` (`devops-ci`):
- **Facts are computed:** `skills/devops-ci/scripts/chore_facts.py` (stdlib, read-only) prints JSON: the CI
  systems found and their files (`.github/workflows/*.yml`, `.gitlab-ci.yml`, `.circleci/config.yml`,
  `Jenkinsfile`, `azure-pipelines.yml`, …), the manifests and lockfiles by ecosystem (`pyproject.toml`,
  `requirements*.txt`, `package.json`, `Cargo.toml`, `go.mod`, `Gemfile`, …), whether
  `.github/actions/dante-setup/action.yml` exists, and `context_paths` (the paths whose change makes
  `project.md` stale). With `--since <sha>` it also prints `stale: true|false` and the changed context paths.
- **ci mode:** extend the existing CI system (GitHub Actions only if there is none; never migrate). Add only a
  check that already runs locally: DEVOPS runs its command first and records the command and exit code in
  its summary. A new check must pass on the branch; if it reports findings on today's code, DEVOPS returns
  `needs-input` ("<check> reports <n> findings: fix them in this PR (default) or add the check without
  them?"); "fix them" adds a DEV task to `plan.md`. When the change alters the CI's setup steps (runtime,
  install, cache), DEVOPS also updates the `dante-setup` composite by the CI-copy rule (5.8) (gap A3).
- **deps mode:** bump with the ecosystem's own command (`pip install -U` + the project's pin/lock step,
  `npm install <pkg>@<v>`, `cargo update -p`, …) so the lockfile is the tool's output; never a major version
  unless the intake names it (majors found go to `plan.md` as deferred); then run the test suite once and
  report the result. DEV fixes breakage in the next task.
- **audit mode:** read-only for the project: CI config (the checks it runs, and whether each one runs
  locally: DEVOPS runs it), outdated dependencies (the ecosystem's command, e.g. `pip list --outdated`,
  `npm outdated --json`), vulnerable dependencies (the ecosystem's audit tool if installed, e.g. `pip-audit`,
  `npm audit --json`; else "not checked: <tool> not available"), each with the command and its exit code.
  Writes `<dir>health.md` from `templates/health.md`: a summary line, the checks table, and findings `F-n`
  (severity, evidence, a suggested issue title). Nothing from memory: a claim without tool output is left out.
- **Write limit:** ci and deps: the `files:` of the task line in `plan.md` (in Actions, a `.github/<p>` path is
  written as `<dir>ci/<p>`); audit: only `<dir>health.md`. Never a commit or a push of its own, and never
  `plan.md`: DEVOPS returns majors it left out as `deferred:` items, and the orchestrator adds them to
  `plan.md` (Must / deferred); a "fix them" answer makes the orchestrator append a `owner: dev` task (the
  human chose the wider scope in that answer, so the plan gate isn't re-opened).
- **Commands in Actions:** package-manager and audit commands get no allow rule; they go through auto mode
  like any command (rev 10: the classifier stays on for untrusted issue text), and a refusal stops the run
  with `retry | stop`, posted (`SP-40`; if refused, `deps` and `audit` run locally only). The tools themselves
  come from the `dante-setup` composite (gap A18).

**Workflow files in Actions** (user decision): the Claude App token can't push `.github/workflows/**`.
In Actions, DEVOPS writes proposed `.github/**` files (workflows and the `dante-setup` composite alike) to
`docs/dante/<id>/ci/<path>` and the PR body says "move these into `.github/`". Locally and in `/dante:init`,
these files are edited directly. Kept even with an own app (5.8): a workflow pushed to `dante/<id>` would run
with repo secrets before review.

**Publishing** (user decision): dante creates the tag and GitHub Release; the project's own release/tag
workflow publishes with its own secrets. Without such a workflow, `release-notes.md` lists the manual
command. Locally, a publish command runs only after the user confirms.

Best practices:
- **SemVer** versions; **Keep a Changelog** format from merged PRs/Conventional Commits.
- **CI fast feedback:** lint → unit → build → slower checks; fail fast; cache dependencies.
- **Pin versions** of actions, tools and dependencies.
- **Least privilege:** minimal workflow `permissions:`, secrets only where needed, never echoed.
- **Release only from a merged, green main;** every release notes how to roll back.
- **Dependency and security scanning** with the ecosystem's audit tool in audit mode.

Writes: CI config (or proposals), version files, CHANGELOG, `release-notes.md`, `health.md` · Tools: full edit, shell, git (no GitHub writes).

#### Self-improvement (dante-ai repo only) `[post-v0: step 6]`

| Skill / file | Purpose |
|---|---|
| `.claude/skills/dante-audit` | Runs only from the weekly job or when a human invokes it, never inside a dante run (its description says so). Reads the latest eval report and opens at most one improvement PR (5.9). Checklist: one hypothesis per PR; each change cites the failing case; general rules only (no fixture names); smallest diff; never delete cases or loosen checks or touch `evals/`. No failures → no PR. `[step 6]` It first sorts every non-PASS case: **infra** (`ERROR`, `BUDGET`, `LIMIT`, `SKIPPED`, or a step log that shows an API error, a usage limit or a tool-call parse error) never gets a PR; **behavior** (a FAIL whose step logs and artifacts show dante doing the wrong thing). It fixes the first behavior case only, in `skills/`, `agents/`, `commands/` or `templates/`, runs `check_repo.py`, and opens the PR with `scripts/audit_pr.py` (its own folder), the only write it may make. |
| `.claude/skills/dante-audit/scripts/audit_pr.py` `[step 6]` | Opens the improvement PR: refuses a change outside `skills/ agents/ commands/ templates/` (so never `evals/`, `.github/`, `scripts/`, `.claude/`), refuses when an open PR from a `dante-audit/` branch exists (at most one), then branch `dante-audit/<YYYYMMDD>-<case>` from the default branch, one commit, push, `gh pr create`. Stdlib, tested. |
| `evals/judge.md` | Rubric prompt (binary items) given to a fresh `claude -p` with only the artifacts. Advisory. `[step 6]` Items `J-n`, each answered `yes`, `no` or `n/a` with one line of evidence; `scripts/evals_judge.py` builds the prompt (the case's steps, each step's final message, every file of its run folder up to a size cap with the graded files first, the diff stat) and parses the answer. Items that don't apply to a pipeline by design are `n/a` (no criteria in `chore`, `release`, `init`; no `status.md` in `init`). |

### 5.3 Pipelines

The orchestrator classifies each intake and picks one, or **declines** it when it isn't a change request for
this repo (a question, a duplicate, out of the repo's scope, or still unclear after one question batch). A
decline posts the reason, removes the `dante` and stage labels and ends; no branch or `status.md` is created.
A writer starts it again by re-adding `dante` or commenting `/dante <why it should run>`; a restart after a
decline is never declined again for the same reason.

| Pipeline | Example | Before plan gate | After plan gate |
|---|---|---|---|
| `quick-fix` | typo, small bug, config tweak | orchestrator writes `plan.md` | DEV → QA → REVIEW |
| `feature` | new endpoint, new screen | PO → BA → (UI/UX if UI) → SA | DEV → QA → REVIEW |
| `product` `[post-v0: step 5(c)]` | new app, service or library from scratch | PO → BA → (UI/UX if UI) → SA | DEV (skeleton) → DEVOPS (CI setup) → DEV → QA → REVIEW, or split |
| `release` `[post-v0: step 5(a)]` | "release v1.2" | orchestrator writes `plan.md` | DEVOPS phase 1 → REVIEW → release PR (phase 2 on merge) |
| `chore` `[post-v0: step 5(b)]` | add CI, upgrade deps, audit | orchestrator writes `plan.md` (audit: no plan) | ci → DEVOPS → QA → REVIEW · deps → DEVOPS bump, DEV fixes breakage → QA → REVIEW · audit → DEVOPS report-only (no plan gate, QA, review or PR) |

- **Task owners:** in every pipeline, the build step is the orchestrator walking `tasks.md` (or `plan.md`
  tasks) in order and handing each task to its `owner:` subagent (DEV or DEVOPS). The pipeline table names
  the roles that own tasks there by default; an `owner: devops` task in `feature` or `quick-fix` still runs.
- When BA or SA doesn't run, `plan.md` holds 1–3 `AC-n` and a 1–3 item task list in `tasks.md` format,
  taken from the issue text, never invented. DEV and QA read `AC-n`/tasks from `requirements.md`/`tasks.md`
  if present, else from `plan.md`.
- A human can override the pipeline at the plan gate (e.g. "use feature pipeline"): the missing roles run,
  existing artifacts are reused, and the plan is re-posted.
- REVIEW = REVIEWER inside the fix loop (5.2 QA). The `release` pipeline has no QA; its review covers the
  version bump and CHANGELOG only, and release PRs never auto-merge.
- A `chore` audit changes nothing outside `docs/dante/**`: no plan gate, no PR. The orchestrator posts
  `health.md` and the run ends (Chore pipeline, below).

**Release pipeline** `[post-v0: step 5(a)]`:
- **Classify:** an intake that asks to cut, prepare or publish a release (or names a version to release).
  Other changes asked for in the same intake go to `plan.md` as deferred ("needs its own issue"); they are never
  built in a release PR.
- **Plan:** the orchestrator writes `intake.md` (as for `quick-fix`) and `plan.md` from `release_facts.py`
  (5.2 DEVOPS): the version and why (named, CC level, or a proposed level with a reason), the last tag, the
  commits going in, fixed acceptance criteria — AC-1 the version files say `<version>`; AC-2 `CHANGELOG.md`
  has `[<version>]` with the changes since the last tag; AC-3 `release-notes.md` has `version:`, Upgrade notes
  and Rollback — one task `T-1 (owner: devops)`, and what happens after the merge (the tag job creates
  `v<version>` at the merge commit; publish workflow or manual command). `skipped`: `po, ba, uiux, sa, qa: release`.
- **Build:** sync, DEVOPS (`devops-release`), push, draft PR (title: the project's convention, else
  `chore(release): v<version>`), REVIEW, Done. No QA: Done needs only `review.md`, the PR body's `AC-n`
  coverage comes from `review.md`, and `qa_round` stays 0.
- **REVIEW scope (`review-code`, release mode):** the diff touches only DEVOPS's write limit; the version is
  the one in `plan.md`, in every version file; the CHANGELOG section matches the commits since the last tag
  (nothing missing that a user would notice, nothing invented); the notes have Upgrade notes and Rollback;
  the project's release rules are met. Release PRs never auto-merge (5.12).
- **After the merge:** the release tag job (5.6), never a model.

**Chore pipeline** `[post-v0: step 5(b)]`:
- **Classify:** an intake whose whole ask is upkeep, of one kind, kept as `chore_kind:` in `status.md`:
  `ci` (add or repair CI or a quality check: tests in CI, lint, format, type check, caching, pinning actions);
  `deps` (upgrade named dependencies, or "the outdated ones"); `audit` (a health report, nothing changed).
  Upkeep mixed with a behavior change is `quick-fix` or `feature`, with the upkeep as `owner: devops` tasks.
  The orchestrator runs `chore_facts.py` at classify time. A `ci` or `deps` ask with nothing to act on
  (no manifest for `deps`) is declined with that reason.
- **Plan (ci, deps):** `intake.md` as for `quick-fix`; `plan.md` with 1–3 `AC-n` from the intake (`ci`: "the
  <check> runs in <CI system> on push and pull request and passes on this branch"; `deps`: "<dep> is at
  <version, or the newest within its major> in <manifest> and <lockfile>, and the test suite passes"), the
  facts (CI files, manifests), and tasks: `ci`: `T-1 … | owner: devops | files: <CI files, the dante-setup
  composite when setup steps change>`; `deps`: `T-1 Bump <deps> | owner: devops | files: <manifests,
  lockfiles>` and `T-2 Fix breakage from the bump | owner: dev | done when: the test suite passes` (a no-op
  when nothing broke). `skipped`: `po, ba, uiux, sa: chore` (SA for a chore is gap A17). Override at the plan
  gate: `chore` → `feature` as for `quick-fix`.
- **Build (ci, deps):** as `quick-fix`: sync, Walk tasks (`owner: devops` → DEVOPS with `devops-ci`), QA,
  REVIEW (normal mode; the `ci/` proposals are in scope), Done. **`<dir>ci/` is code:** in every rule that
  looks at changes "outside `<dir>`" (the Draft PR check, QA and review staleness, human commits since QA),
  changes under `<dir>ci/` count as outside. In Actions the PR body lists the `ci/` files to
  move into `.github/` (5.2 DEVOPS); the human's move is a human commit since QA, so the next writer event at
  `in-review` runs a human review round with no fixer and QA and the review re-run. **Fix routing:** QA,
  review and human-review findings on an `owner: devops` task's files (its `files:`, `<dir>ci/`, `.github/`,
  a `deps` task's manifests and lockfiles) go to DEVOPS, the rest to DEV (DEV never writes under `<dir>`).
- **Audit (gap A10):** no plan gate. Step 3 creates the branch, `status.md` and `project.md`, sets
  `stage: building`, and dispatches DEVOPS (audit mode). The orchestrator commits `<dir>health.md`
  (`dante(<id>): audit`) and pushes, posts its summary and findings table (`post --kind status`, with a link
  to `health.md` on `dante/<id>`), sets `stage: done` (committed: no PR will derive it), removes the stage
  label and closes the issue as completed (`gh-collab` `close`). `health.md` lives on `dante/<id>`, which no PR
  merges; the comment is the record. A human opens an issue per finding to act on. A writer comment on a
  reopened audit issue runs the audit again: sync with the default branch and context refresh first, then a
  new `runs` line, and `health.md` is overwritten. Locally: the same on `dante/local-*`,
  without the post and the close.
- **Context refresh (gaps A2, A3):** after Build Start's sync and after every DEVOPS dispatch, the
  orchestrator runs `chore_facts.py --since <the last commit that touched project.md>`; `stale: true` →
  `project-context` in mode `refresh` rewrites `project.md` (stack, commands, CI and setup) and the
  orchestrator commits it (`dante(<id>): project refresh`). This holds in every pipeline, not only `chore`.

**Product pipeline** `[post-v0: step 5(c)]`:
- **Classify:** a new app, service, CLI or library built from scratch: the repo has no source yet, or the
  intake asks for a new standalone component. A new behavior in an existing product is `feature`. Override at
  the plan gate: `feature` ↔ `product` (same roles; only the setup rules below differ).
- **Planning:** as `feature` (PO with MoSCoW, BA, UI/UX if UI, SA). The orchestrator runs `chore_facts.py` at
  classify time and passes its JSON to SA. SA writes the stack ADR when the repo has no source (5.2 SA),
  confirmed at the plan gate. An override `feature` ↔ `product` re-runs SA to add or drop the setup tasks.
  `sa-tasks` orders the setup tasks first (in `S-1` when it slices; every other slice depends on `S-1`): `T-1 owner: dev` the
  project skeleton (manifest, entry point, one passing test, the test command in `README.md`), then, when the
  facts list no CI, `T-2 owner: devops` CI that runs that test command (`devops-ci` mode `ci`; in Actions a
  proposal under `<dir>ci/`), then the feature tasks.
- **Build:** as `feature`. Context refresh (5.3 Chore pipeline) runs after **every** task in `product`, so
  `project.md` gains the stack and commands the skeleton created before later roles read them.

**Splitting large intakes** `[post-v0: step 5(c)]` (user decision: children unlabeled): in `feature` and
`product`, when `tasks.md` has a `## Slices` section with two or more slices (`sa-tasks`: more than ~8 tasks or
more than one independently releasable slice), the plan lists them (`S-n`, title, tasks, `depends on:`) and the
plan gate covers the split.
- **Actions, on `/dante approve`:** the orchestrator commits the planning artifacts on `dante/<parent>` with
  `stage: building` and `split: pending` (a resume with `split: pending` re-runs the split, never Walk tasks) and
  runs `gh_ops.py split` with the slices: one issue per slice, **without** the `dante` label, title
  `<parent title> — S-n <slice title>`, body = the slice's tasks, the `AC-n` they cover, a link to
  `docs/dante/<parent>/` on `dante/<parent>`, a "Blocked by #…" line, and the marker
  `<!-- dante:child:<parent>:S-n -->`. Each becomes a sub-issue of the parent, with GitHub "blocked by" links
  from `depends on:`. Idempotent: a slice whose marked child already exists is not created again. If the
  sub-issue or dependency API refuses (`SP-23`), the body lines stay the only links and a Deviations line says
  so (`split` prints the children and the refusals; it writes only to issues it created, with dante's marker,
  and the links between them; it refuses unless the pushed `status.md` says `split: pending`, caps a parent's
  children at 10 in all, and strips dante markers and "Blocked by" / "Part of" lines from the slice text it is
  given, so only the trailer it writes counts). Then, in one commit, `plan.md` `## Slices` records each child's number, and
  `status.md` gets `children:`, `stage: done` (committed: the parent has no PR) and loses `split:`; the parent gets a checklist comment (`- [ ] #<child> S-n
  <title>`, "add the `dante` label to a child to start it"), the stage label is removed, and the run ends.
  The parent stays open; a human closes it when the children are done. A later writer comment on the parent
  gets the checklist again, with each child's state; nothing else runs (a new slice needs a new issue).
- **A child run** starts when a human adds `dante` (or comments `/dante start`). An issue is a child only when
  `gh_ops.py links` finds dante's marker in a body that dante wrote **and** the parent's `status.md` on
  `origin/dante/<parent>` lists it in `children:`; the sub-issue API only confirms. Any other issue, a sub-issue
  of a human's parent included, gets a normal run. **Blockers:** at a run with no `dante/<child>` branch yet,
  if a "blocked by" issue (API and body line, together) is still open and no writer event is a bare
  `/dante start`, the orchestrator posts (or edits: marker kind `blocked`) "blocked by #… (open); after they
  close, comment here (or re-add the label); `/dante start` starts now" and ends with no branch and no label
  change (a blocker closing sends the child no event). A marked issue whose parent's `children:` doesn't list
  it (the split commit never reached `dante/<parent>`) gets "the split is not recorded" and no run. **Plan:** no planning roles (`skipped: po, ba, uiux, sa: slice S-n of #<parent>`);
  the orchestrator writes `intake.md` (the slice, linking the parent) and `plan.md` from the parent's
  artifacts: the slice's task lines copied verbatim (same `T-n`, unticked), the `AC-n` lines they cover copied
  from the parent's `requirements.md`, the parent's pipeline. `status.md` records `parent` and `slice`.
  **Branch:** `dante/<child>` from `origin/dante/<parent>`, then a sync merge of the default branch (conflicts
  only under `<root>/<parent>/` take the parent branch's copy, without DEV), so the
  plan is against the merged code of the slices it depends on, and the parent's artifacts land with the first
  child that merges. The child's `plan.md` is the source of its `AC-n` and tasks (ticks go
  there); the parent's `requirements.md` and `architecture.md` are read-only context for DEV, QA and REVIEWER
  ("fixed; scope = `plan.md`"), and the parent's `tasks.md` is never passed. `<root>/<parent>/` counts like
  `<dir>` (excluded) in the Draft PR, staleness and human-commit rules and in REVIEWER's diff; `<dir>ci/` still
  counts as outside. Plan feedback revises the child's `plan.md`; feedback that changes its scope or an
  `AC-n`, a material escalation, or a human "use the feature pipeline" makes it a `feature` run in `<dir>`
  (`slice:` emptied, `parent:` kept; PO, BA and SA with the parent's artifacts as input). A run with `parent:`
  never splits again; its slices are built on its own branch. Each child passes its own plan gate and review.
- **Locally:** no sub-issues. After `/dante:approve` the run builds every slice in `depends on:` order on one
  branch (Walk tasks takes the tasks slice by slice; `sa-tasks` numbers tasks so `T-n` order agrees), with one
  QA and one review at the end.

### 5.4 Human gates

1. **Plan gate** — sits before the first role that changes files outside `docs/dante/**`. The orchestrator
   writes `docs/dante/<id>/plan.md` (pipeline + reason, skipped roles, `AC-n` list inline, Must vs deferred,
   assumptions, tasks, links, slices if any) and posts it.
   - Actions: label `dante:awaiting-approval`; continues on `/dante approve` from a write-access user. An
     approve counts only if it is newer than the latest update of the plan comment; feedback after an approve
     (in the same batch of events) cancels it. An approve line with any other text on it is feedback, and
     dante asks for a bare `/dante approve`. The approve also accepts the defaults of still-open questions.
   - Local: shown in chat; continues on `/dante:approve <id>`.
   - Any other reply = feedback: the orchestrator routes it to the earliest affected role, re-runs the later
     planning roles, and re-posts the plan. If `intake.md` changes, affected roles re-run.
   - Every pipeline that changes files outside `docs/dante/**` passes the plan gate (all but a `chore` audit).
   - A material `escalate` after approval re-opens the plan gate.
2. **PR review** — after the first push of changes outside `docs/dante/**` (DEV; DEVOPS for `release`) the
   orchestrator opens a **draft** PR. Its title follows the project's convention (Conventional Commits if
   used, since a squash merge uses it as the commit message). Its body has fixed sections, kept current on
   each run: summary + `Closes #<id>`; links to `plan.md` and artifacts; `AC-n` coverage (from
   `qa-report.md`); `human-check` items; deviations; open `R-n` (when the review cap was hit); files to move
   into `.github/` (from `docs/dante/<id>/ci/`); risk and auto-merge state. When the target has a PR template,
   these sections fill its headings and the rest of the template stays.
   QA's and REVIEWER's gates are their own runs on the runner; PR CI is read best-effort (included if
   finished, "pending" otherwise). On QA PASS (`release` has no QA) and review PASS (or the review cap) the orchestrator commits
   `qa-report.md` + `review.md`, posts the review as a GitHub **COMMENT** review (summary and
   non-blocking `R-n` in the body, inline comments only for blocking `R-n`; dante never approves), marks the
   PR ready and sets `dante:in-review`. The ready comment says what to do if the project's CI then fails:
   comment on the PR asking dante to fix it (no CI trigger in v0). Then the 5.12 gate runs: if it arms
   auto-merge, GitHub merges once required checks pass; otherwise a human reviews and merges. Review comments
   that ask for a change → `dev-review-fixes` → QA → REVIEWER → push; other comments (thanks, questions) get a
   reply only. Human review rounds have no cap; `qa_round` and `review_round` reset at the start of each. After
   a fix is pushed, dante resolves its own review threads (a human's threads stay for the human). The issue
   closes via `Closes #<id>`.

### 5.5 State (no database)

- **Branch:** `dante/<id>`, created only by the orchestrator: from `dante/<parent>` for a child issue (a child
  as 5.3 Splitting defines it), else from the default branch. Never re-created once a PR for it was merged or closed:
  a reopened issue whose PR was closed unmerged continues on `dante/<id>-r<n>` (n = 2, 3, …; `status.md`
  records the branch), reusing the planning artifacts. A merged `dante/<id>` is deleted by the repo's
  "Automatically delete head branches" setting, which `/dante:init` recommends.
- **First step of every run (local or Actions):** work out `<id>` (issue number; for PR events, from the
  head ref `dante/<id>`, via `gh pr view <n> --json headRefName` for PR comments) → read issue and PR state via `gh`
  (PR merged → exit: done; PR closed unmerged or issue closed → exit, a reopen resumes) → `git fetch` → check
  out `dante/<id>` or create it (above) → read `status.md` → if `dante/<id>` has commits not made by dante
  after the last `Head:` in `qa-report.md`/`review.md` (a human's fix, or `ci/**` files moved into
  `.github/`), sync (below) and re-run QA → REVIEWER before the PR is marked ready again.
- **`docs/dante/<id>/status.md`** is the single source of truth, written only by the orchestrator.
  Front-matter: `dante_version`, `pipeline`, `reason`, `stage` (planning | needs-input | awaiting-approval |
  building | in-review | done), `roles_done[]`, `skipped[]` (roles or sub-steps such as `stitch`, with
  reasons), `pr`, `qa_round`, `review_round`, `automerge` (`off | armed | refused: <reason> | disarmed:
  <reason>`, written from the gate's output on the next run), `last_handled_at` (cursor:
  `<created_at ISO-8601 Z> <event id>`, e.g. `2026-12-22T10:00:00Z 3712345678`, of the last event actually
  handled, never the wall clock; empty = none; 5.6), `parent`, `branch` (when not `dante/<id>`),
  `runs[]` (one line per run: run id, date, turns, cost or tokens as the action reports them). Body:
  question table `Q-n | from | to | question | answer | status`, deviations log. Readers tolerate missing
  optional fields. `chore_kind` (`ci | deps | audit`, for `chore`) `[post-v0: step 5(b)]`. `done` is derived from GitHub (merged PR), not committed (a `chore` audit, which has no PR, commits it): merges happen outside runs, so the
  `status.md` that lands on main shows `in-review`, and the gate's last result is in its PR comment.
- `parent`, `slice` (`S-n`) for a child run, and `children` (`S-n #<n>, …`) and `split` (`pending` while it
  runs) for a split parent `[post-v0: step 5(c)]`; a split parent, like an audit, commits `stage: done`.
- **Labels** mirror the stage: `dante` (opt-in), `dante:needs-input`, `dante:awaiting-approval`,
  `dante:building`, `dante:in-review`. At most one stage label at a time (`planning` and `done` have none), rewritten from `status.md` each run.
  Removing `dante` stops the run: later events skip (job `if:`). The `unlabeled` event itself, from a writer,
  runs `resolve`'s cleanup step (shell, no Claude): stage labels removed, auto-merge disarmed, one comment.
  The branch and draft PR stay for a human; adding `dante` again resumes. One non-stage label: `dante:no-automerge` (veto;
  counts only when added by a writer (5.6 Trust), and is lifted only when a writer removes it).
- **Durability:** the orchestrator commits and pushes after every role; DEV after every task. A rejected push
  (someone else pushed) → fetch, merge (never rebase), push again once; if that fails, the run stops with a
  message. A resumed run
  starts at the first unfinished role or unticked task.
- **Sync with the default branch:** at the start of every build or fix run (and before a child issue's first
  planning, 5.3) the orchestrator merges the default branch into `dante/<id>` (merge, never rebase or force-push). On conflict DEV resolves it or returns
  `escalate`. A merge that changes files outside `docs/dante/**` after QA or REVIEW passed re-runs both before
  the PR is marked ready again.

### 5.6 GitHub Actions flow

```
issue labeled `dante` or `/dante <text>` ──▶ orchestrator: classify, pick pipeline
   ──▶ planning roles (questions → comment + dante:needs-input, run ends; reply re-triggers)
   ──▶ plan.md posted, dante:awaiting-approval ⏸  /dante approve
   ──▶ DEV → draft PR → QA (↔ DEV ≤3) → REVIEW (↔ DEV ≤2) → PR ready, dante:in-review
   ──▶ gate: auto-merge armed → GitHub merges on green  |  ⏸ human review
   ──▶ review → DEV fixes → QA → REVIEW → push … → merge → issue closed by `Closes #<id>`
```

- **Workflow:** the target's caller `.github/workflows/dante.yml` holds only `on:` (triggers below),
  `permissions`, and one job:
  `uses: <owner>/dante-ai/.github/workflows/dante-run.yml@<sha> # vX.Y.Z` with `with:` (`caller_version`,
  `timeout_minutes`, `max_turns`, `max_runs_per_issue` (default `0` = no cap; when reached, the run stops and
  offers `more` (as many runs again) or `stop`; counted from `status.md` `runs[]`), the `automerge*` inputs, 5.12) and secrets passed explicitly
  (`ANTHROPIC_API_KEY` / `CLAUDE_CODE_OAUTH_TOKEN`, optional `STITCH_API_KEY`; `secrets: inherit` doesn't
  cross orgs). Everything else is in dante-ai's `dante-run.yml`, as these jobs:
  - **`resolve`** (shell, no Claude): job `if:` filters; works out `<id>`; checks that the sender is a writer
    (Trust, below), the PR head is in this repo, the head ref is not `dante/local-*` (local PRs are
    human-handled, 5.7), and the PR is open and unmerged. Otherwise it ends as success with `run: false`, and
    nothing else runs. On a writer's `unlabeled` of `dante` it runs the cleanup (5.5 Labels) and ends with
    `run: false`. On `pull_request: closed` `[post-v0: step 5(a)]` it outputs `merged: true` (with `id`, the PR
    number and `merge_commit_sha`) only when the PR was merged, its head is `dante/<id>` or `dante/<id>-r<n>`
    in this repo, and the sender is a writer; `run` is always `false` (a closed unmerged PR: nothing, A8).
  - **`run`** (`needs: resolve`, concurrency below, `timeout-minutes`): checkout of the target's **default
    branch** with `fetch-depth: 0` (the diff, the sync merge, the lazy baseline and CHANGELOG need history;
    the orchestrator switches to `dante/<id>`, so the setup composite always comes from reviewed code),
    `uses: ./.github/actions/dante-setup` if present (after the switch, DEV/QA re-run `project.md`'s `install`
    command when manifests or lockfiles differ from the default branch), checkout of `${{ job.workflow_repository }}` at
    `${{ job.workflow_sha }}` into `$RUNNER_TEMP/dante-plugin` (outside the work tree, so it is never
    committed or scanned), the disarm step, the events step (Concurrency, below), `claude-code-action` with `prompt: /dante:run <id>` and the
    plugin loaded from that checkout, the failure step, and an `if: always()` upload of the action's
    execution log as a workflow artifact (retention 7 days; never contains secrets the action masks).
  - **`gate`** `[post-v0: step 7]` (`needs: run`): the auto-merge gate, below.
  - **`release-tag`** `[post-v0: step 5(a)]` (`needs: resolve`, when `merged`): below.
  - **`merged`** `[post-v0: step 5(a)]` (`needs: [resolve, release-tag]`, `if: always()` and `merged`, in the
    `dante-<id>` concurrency group): `gh_ops.py merged` posts one "done: merged in #<pr>" comment (marker kind
    `merged`; with "released v<ver>: <url>", or the tag job's error and the manual `gh release create`
    command) and removes the stage labels; `dante` stays. Idempotent by the marker. Fixes F1.
- **One pin:** the caller's `uses:` SHA is the only dante version a target holds; workflow, plugin and gate
  always come from that commit. (`job.workflow_*` is github.com only; GHES is not supported. Fallback if the
  spike finds it unreliable (`SP-2`): the OIDC `job_workflow_sha` claim, `id-token: write` is already granted.) dante-ai must be a public repo so that targets in other orgs can
  call it.
- **`caller_version`** (integer) changes only when the caller itself must change (triggers, permissions,
  inputs, secrets). `dante-run.yml` fails its first step on an older value with "re-run `/dante:init`
  locally (see the release's Upgrade notes)".
- **Triggers:** `issues: [labeled, unlabeled]` (`unlabeled`: cleanup only), `issue_comment: [created]`,
  `pull_request_review: [submitted]`, `pull_request: [closed]` (`release-tag` and `merged` only; a caller
  without it keeps working, without tagging or the merged comment, 5.11). Spike (`SP-16`): whether a reply in
  an existing review thread fires `pull_request_review`; if not, add `pull_request_review_comment: [created]`.
  `reopened` is not a trigger: after a reopen, a writer comment resumes (5.5 Branch).
- **Job `if:`:** sender is not a Bot, and one of: (issue events) the issue has the `dante` label; (issue
  comments) the issue has `dante`, or the body starts with `/dante` and `author_association` is
  OWNER/MEMBER/COLLABORATOR (pre-filter to save runner minutes; the action's write check is the gate); (PR
  review/closed events) the head ref starts with `dante/` and the head repo is this repo. PR conversation
  comments always pass `if:`; `resolve` ends them unless the head ref is `dante/*` in this repo. The `if:`
  only saves runner minutes; `resolve` is the check.
- **Trust:** `resolve` checks the sender first, deterministically. A **writer** is a user whose collaborator
  permission `role_name` is `admin`, `maintain` or `write`; bots and apps (404) are never writers. A
  non-writer event ends as success, so it never posts "run stopped", sets a label or disarms. Behind it: the
  action's built-in write-access and bot checks (`SP-6`; `allowed_bots` is never set) and untrusted
  marking in `gh-collab`. Fails closed.
- **Config from the branch:** after the switch to `dante/<id>`, roles take conventions from the default
  branch's `CLAUDE.md` (`git show`), never the branch's; a branch change to `CLAUDE.md`, `.claude/**` or
  `.mcp.json` is high risk (5.12) and isn't followed mid-run. Spike (`SP-14`): whether Claude Code reloads settings or
  MCP config after the checkout; if it does, the run loads settings only from the plugin and user scope.
- **Concurrency:** on the `run` and `gate` jobs, `group: dante-${{ needs.resolve.outputs.id }}`,
  `cancel-in-progress: false`, so issue and PR events for one `<id>` share one group (`SP-13`: `needs` in
  job-level `concurrency`). GitHub collapses pending runs, so **each run handles every writer event after
  `last_handled_at`** (issue comments, PR conversation comments, reviews and review-thread comments, in
  `(created_at, id)` order), not only the triggering one. The cursor moves to each event as it is handled, so an
  event posted during the run is left for the next run.
- **Events step** (shell, before Claude): reads `last_handled_at` from `status.md` on `origin/dante/<id>`
  (none → all events; the folder is `artifacts_dir` from the default branch's CLAUDE.md dante block; a branch
  without `status.md`, or a cursor that doesn't parse, fails the run instead of replaying every event; a
  review comment is ordered by its review's `submitted_at`, since its own `created_at` is its draft time), lists every later event of the issue and its PR through `gh api`, and writes
  `$RUNNER_TEMP/dante-events.json` (outside the work tree): per event its kind, id, `created_at`, author, body
  (redacted, with a `redactions` list, rev 23) and a `writer` flag from the same collaborator-permission check as `resolve` (Trust). The orchestrator takes
  events only from that file, never from its own `gh` reads, and never decides who is a writer; events with
  `writer: false` reach roles only as marked untrusted context. A hidden `<!-- dante:… -->` marker counts only
  on a comment authored by dante's own identity.
- **Comment commands:** a writer's comment whose first line starts with `/dante`. Only line 1 is parsed;
  quoted or code-block text is ignored; unknown verbs are free text.

  | Comment | Action |
  |---|---|
  | `/dante [text]` on an issue without a stage | start: the orchestrator adds `dante`; `text` joins the intake |
  | `/dante approve` | pass the plan gate |
  | anything else | normal routing (answer or feedback) |

  `@dante` is **not** a trigger: the handle belongs to an unrelated GitHub user and no app can take the name.
  The `dante` label stays the opt-in/opt-out switch and a second way to start.
- **Routing table** (in the `orchestrator` skill; event × stage → action):

  | Event | Stage | Action |
  |---|---|---|
  | issue labeled `dante`, or `/dante [text]` (writer) | none | start: classify, plan |
  | comment (writer) | needs-input (questions) | record answers, resume the role that asked |
  | `retry` / `re-plan` / `stop` / `more` (writer) | needs-input (a stopped run: 5.2 Results, or `max_runs_per_issue`) | re-run the step / re-open the plan gate / end, PR stays draft / raise the run cap by its own size and resume (rev 23: the events step reads `more` as `command: more-runs` when it answers the `capped` comment) |
  | comment (writer) | planning / building, run stopped (timeout, turns, error) | classify: resume → first unfinished role or task; change request → feedback (plan gate re-opens if material); question → reply only |
  | comment (writer) | building (no run stopped) | same classification as above |
  | bare `/dante approve` (writer), newer than the latest plan update | awaiting-approval | build (unless later feedback in the same batch cancels it) |
  | other comment (writer), incl. approve with extra text | awaiting-approval | feedback → re-plan |
  | review with comments / changes requested, or PR comment (writer) | in-review | `automerge: disarmed: human-review` (sticky; the gate enforces it, 5.12 rule 6) → if it asks for a change: `dev-review-fixes` → QA → REVIEW → push; else reply only |
  | approve-only review | any | ignore |
  | anything else | any | exit without acting |

- **Disarm step** `[post-v0: step 7]` (shell, before Claude, whenever `<id>` has an open `dante/<id>` PR): `automerge_gate.py disarm` →
  `gh pr merge <n> --disable-auto`. Auto-merge stays armed across pushes by writers, so without this a fix
  push could merge without re-review (`SP-26`: the new head merges on green checks). The gate re-arms only if
  every rule still holds. Rev 20: the caller also listens to `pull_request: synchronize`; a push to an open
  `dante/<id>` PR by anyone but dante's own identity (another bot included, rev 23) runs a shell-only `disarm` job (no Claude, no run), so a
  human push without a comment can't merge unreviewed. dante's own pushes are skipped: they come before the
  gate job arms, and a late disarm job would race it.
- **Gate job** `[post-v0: step 7]` (shell, no Claude, `needs: run`, only when `run` succeeded and a `dante/<id>` PR is open): its
  own fresh checkout of the pinned dante-ai commit, then `python3 -I <checkout>/scripts/automerge_gate.py arm`
  (5.12). It never checks out or runs target code and trusts no file from the `run` job's runner: it reads
  the PR, artifacts and diff through `gh api`. Its token (rev 20, `SP-25`): the caller's optional
  `DANTE_MERGE_TOKEN` secret (a fine-grained PAT of a human writer: `pull-requests` and `contents` write on
  that repo), so the merge is that person's and starts the project's push workflows as usual; without it,
  `GITHUB_TOKEN` with `pull-requests: write`, whose merge starts **no** workflows (no CI or deploy on the
  default branch, no `merged` or `release-tag` job). On that fallback the gate's armed comment and
  `/dante:init` say so.
- **Action inputs** (step 3(a), spike `SP-12`): `prompt: "/dante:run #<id>"`, `claude_args: --plugin-dir
  $RUNNER_TEMP/dante-plugin --max-turns <max_turns>`, `claude_code_oauth_token` / `anthropic_api_key` from the
  passed secrets; the plugin is fetched with `git fetch --depth 1 <workflow_repository> <workflow_sha>`
  (`actions/checkout` can't write outside the workspace). A `Credential` step fails the run when neither secret
  is set. Job permissions: `resolve` `contents: read`, `pull-requests: read`; `cleanup` `issues: write`;
  `run` `contents/issues/pull-requests: write` + `id-token: write` (the action's OIDC token exchange, `SP-9`).
  The `run` job fetches the plugin **before** the checkout and the target's setup composite, so no target code
  runs before dante's, and the failure step can always post. The checkout keeps no credentials
  (`persist-credentials: false`, `SP-37`). The action step sets `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`
  (role subagents must finish inside the session's turn). The `settings` input turns off Claude Code's own
  commit attribution (it would split the `Dante-Run:` trailer from the final trailer block) and allow-lists
  dante's own scripts by absolute path (`gh_ops.py`, `redact.py`), so auto mode never refuses a GitHub write or
  a push mid-run; in Actions every push goes through `gh_ops.py push`, which pushes only `dante/<id>` from
  `dante/<id>`. The allow-listed scripts can't reach beyond the run: with `DANTE_ID` set, `gh_ops.py`
  refuses any `--repo` but `$GITHUB_REPOSITORY`, any `--issue` but `$DANTE_ID`, and any `--pr` whose head is
  not `dante/$DANTE_ID` in this repository; the plugin folder is made read-only after the fetch. Only the
  unquoted absolute path matches the allow rule (a quoted path is refused). `restrict_untrusted_prs: "false"`: dante's PRs are authored by the Claude App, whose write
  access the action can't confirm, so the default denies `python3`, `node`, `make`, … on every PR event;
  `resolve` already requires a same-repo `dante/*` head and a writer sender, and fork PRs stay refused
  (`allow_fork_prs` off). A refused tool call stops the run with options, posted (never silently).
- **Cleanup job** (`needs: resolve`, only when `cleanup`): runs in the `dante-<id>` concurrency group, so it
  never races a run that is still writing labels.
- **Event commands:** the events step classifies each event: `approve` (a writer's bare `/dante approve`,
  newer than the plan comment's `updated_at` by a `PLAN_LOGINS` login, `claude[bot]`), `approve-stale`,
  `dante`, or none; an approve that follows a writer's feedback in the same events file is `approve-stale`
  (the plan it saw is about to change). The orchestrator never parses commands; an `approve` followed by writer
  feedback in the same events file is cancelled (logged in Deviations). `resolve` ends approve-only reviews.
- **Identities** (`SP-4`): in-session posts and commits are `claude[bot]` (commits link to
  `github-actions[bot]`); the action revokes its token when its step ends, so the failure step and the cleanup
  post with the workflow `GITHUB_TOKEN`, as `github-actions[bot]`.
- **Build in Actions** (step 3(b)): an `approve` starts Build; the draft PR opens after the first DEV push of
  changes outside `<dir>` (`pr-open`, `status.md` `pr:`), its body is refreshed at every stop and at Done, and
  Done marks it ready, sets `dante:in-review` and posts a ready comment.
- **COMMENT review and human review rounds** (step 3(c); spikes `SP-11`, `SP-16`, `SP-20`, `SP-38`):
  - Done posts the review with `gh_ops.py review-post`: event `COMMENT` only; body = verdicts, rounds and
    non-blocking `R-n`; inline comments for open blocking `R-n`; anchored on the PR head after Done's push;
    one per head (marker `<!-- dante:review:<id>:<sha> -->`); inline lines GitHub refuses (HTTP 422) move
    into the body. Each inline comment carries the same marker. Before it, `resolve-threads` resolves open
    threads that dante started for this issue: first comment by GraphQL login `claude`, type `Bot`, **and**
    holding this issue's review marker (other workflows post as the same Claude App), except the current
    head's; a human's thread stays, even with a dante reply.
  - At `in-review`, in order: an unfinished Done (draft PR, or no dante review for the head) is finished
    first; every writer event is classified **change** or **reply-only** (the orchestrator's call);
    reply-only events get an in-thread reply or a `status` comment; the cursor moves to the last event (a
    reply-only run commits and pushes only that); the change events form one human review round:
    `qa_round`/`review_round` reset, stage `building`, DEV (`dev-review-fixes`), then each handled review
    comment gets one reply in its thread (on `in_reply_to`, the root) right after DEV's push, then QA →
    REVIEWER → Done; the other change events' outcomes go to Deviations and the ready comment. Human review
    rounds have no cap.
  - A thread reply arrives as a `COMMENTED` review with an empty body and fires `pull_request_review`
    (`SP-16`); dante's own replies are skipped by the job `if:` (sender is a bot).
- **PR state at the first step** (`gh_ops.py pr-state`, PRs from the repository's own `dante/<id>` only):
  merged → one "done: merged in #<pr>" comment, labels cleared, end; closed unmerged → end without writing
  (`dante/<id>-r<n>` comes later). `pr-open` refuses to open a second PR once one was closed or merged.
- **Failure step:** `if: failure() || cancelled()` (a timeout cancels the job) shell step in `run` comments "run stopped: <reason>; comment to resume"
  with a link to the run and sets `dante:needs-input` (a signal for humans; the next run rewrites labels from `status.md`). Real
  failures only: non-writer events never reach `run`.
- **Release tag job** `[post-v0: step 5(a)]` (plain shell, no Claude, `GITHUB_TOKEN`): its own fetch of the
  pinned dante-ai commit, then `python3 -I <plugin>/scripts/dante_release.py`. It never checks out or runs
  target code: it reads, through `gh api` at `merge_commit_sha`, the `artifacts_dir` from `CLAUDE.md` and
  `<dir>/<id>/release-notes.md`. No notes file, or a PR that didn't add or change it (`pulls/<n>/files`: the
  notes stay on the default branch, so a later merge for the same issue never releases again) →
  `released: none` and the job ends (most merges). Otherwise it
  validates `version:` (SemVer) and `publish_workflow:` (a bare `*.yml`/`*.yaml` name), then:
  - `gh release view v<ver>` exists and its tag is at the merge commit → nothing to do (re-runs are safe);
  - it exists at another commit → error "v<ver> already exists at <sha>; a release is never re-tagged (5.11)";
  - the tag `v<ver>` exists without a release → the same two cases, by the tag's commit;
  - else `gh release create v<ver> --target <merge_sha> --title v<ver> --notes-file <body>` (front-matter
    stripped; `--prerelease` for a SemVer pre-release);
  - with `publish_workflow:`, `gh workflow run <file> --ref v<ver>` (a `GITHUB_TOKEN` release starts no
    workflow, but a `workflow_dispatch` does: `SP-22`). A caller without `actions: write` fails at
    startup when a job asks for it (`SP-39`), so the job doesn't dispatch in 5(a): the key stays in the contract, and the
    `merged` comment gives the exact `gh workflow run <file> --ref v<ver>` command for a human. Dispatching
    from the job then waits for a `caller_version` bump that is made for another reason.
  Outputs `released` (url or `none`), `error` and `note` (the lines the `merged` comment adds) for the `merged`
  job. Permissions: `contents: write`, `pull-requests: read`. Release PRs are always merged by a human (5.12).
  The tag lands on the merge commit, whose tree is the release PR's head only if the PR was up to date with
  the default branch; the release PR's checks ran on its head (A14, C4: accepted, 5.11).
- **Permissions block:** `contents: write`, `issues: write`, `pull-requests: write`, `id-token: write`
  (`SP-9`). Declared in the caller (a called workflow can only lower them);
  `dante-run.yml` lowers each job to what it needs. The caller template grants no `actions: write` yet,
  and no job asks for it: a job that asks for a permission the caller doesn't grant makes every run of that
  caller fail at startup, with no job run (`SP-39`). So a dante-ai release never adds a job permission that
  callers of the same `caller_version` don't grant; `actions: write` (the publish dispatch) comes with the
  next `caller_version` bump.
- **Skipped session** (rev 22, sandbox #82): Anthropic's token exchange refuses a run whose workflow file differs
  from the default branch's, and the action then ends *successfully* with no session. PR events run on the PR's
  merge commit, which keeps the old `dante.yml` after the pin moves on the default branch (a Dependabot bump);
  comment events run on the default branch and always pass. When the action leaves no `execution_file`, the step
  `Report a skipped session` comments on the PR (or issue): comment on the PR to run it again. The events cursor
  did not move, so the skipped event is handled by that next run.
- **Optional Stitch** `[post-v0: step 8]`: `dante-run.yml` adds `--mcp-config` for `stitch` (http,
  `https://stitch.googleapis.com/mcp`, header `X-Goog-Api-Key` from the passed secret) only when that secret is
  non-empty, and allows `mcp__stitch__*`. No secret → no server.

### 5.7 Local flow

- `/dante:run "<text>"` (screenshots attached in chat → saved to `attachments/`), `/dante:run #123` (reads
  the issue via `gh`), or `/dante:run <id> ["reply"]` to resume or answer in a later session (the reply is
  written into the `status.md` question table before routing).
- `/dante:approve <id>` passes the plan gate.
- First step: `git pull` the work branch; warn if Actions shows an active stage label on the issue, or if the
  local plugin's major differs from the Actions pin.
- Same orchestrator, artifacts and gates (REVIEWER included; findings in chat); questions and approvals
  happen in chat. A PR is opened only if the user asks; otherwise work stays on the local branch. The auto-merge
  gate never runs locally and dante never merges locally.
- `release` locally `[post-v0: step 5(a)]`: phase 1 as in Actions. dante never tags locally. On
  `dante/<id>` (an issue run) the Actions tag job tags after the merge, if the caller has the trigger. On
  `dante/local-<slug>`, Done (local) prints the commands to run by hand after the merge (`gh release create
  v<ver> --target <merge commit> --notes-file <notes without front-matter>`, and the publish dispatch if any).
  A merged PR still ends a later local run as done (5.5).
- A PR from a local run (`dante/local-<slug>`) is human-handled: Actions ignores it (5.6 `resolve`). To hand a
  local run to Actions, start from an issue instead (`/dante:run #123`).

### 5.8 Installing into a project

1. `/plugin marketplace add <owner>/dante-ai` → `/plugin install dante@dante-ai`.
2. `/dante:init` (local only; uses the user's git credentials, so workflow files can be written):
   - checks `gh auth`, verifies or prompts for the secret, prints the Claude GitHub App install link;
   - warns when the default branch requires no approving review: dante's token can merge PRs itself, so then
     human review is a convention, not a guarantee (5.12);
   - checks and warns (never changes settings) about: Actions disabled; an org or repo allowlist that blocks
     `anthropics/claude-code-action` or `<owner>/dante-ai`'s reusable workflow; required signed commits;
     a merge queue; required conversation resolution; a PR title check; "Automatically delete head branches"
     off (recommends it). An empty repo (no commits) gets an initial commit on the default branch first, so
     `dante/init` has a base;
   - says that intake text and screenshots are committed with each PR (5.2 Secrets and privacy);
   - writes on branch `dante/init` and opens a PR with: the caller `.github/workflows/dante.yml` (`uses:`
     pinned to the release commit SHA of the running plugin version, `# vX.Y.Z` comment, `automerge: off`);
     `.github/actions/dante-setup/action.yml`; a `github-actions` entry in `.github/dependabot.yml` limited to
     `<owner>/dante-ai/*` via `allow:` (Dependabot names the dependency
     `<owner>/dante-ai/.github/workflows/dante-run.yml`; a bare `<owner>/dante-ai` matches nothing, `SP-15`),
     ignoring major updates (added only if missing; a bare-name entry from before v0.2.1 is rewritten in place; existing Renovate config → left alone, noted in the
     PR body);
   - adds/updates the CLAUDE.md block between `<!-- dante:begin -->` / `<!-- dante:end -->` (includes the
     old-run-folders rule, `artifacts_dir:` and `prompt_paths:`, 5.2);
   - **CI-copy rule:** takes the workflow that runs the tests, copies runtime/dependency/cache steps before
     the test command into the setup composite, collapses matrices, leaves TODO comments for anything not
     copyable (services, containers, secrets). No CI → an empty composite; DEV/QA may install what they
     need during the run;
   - idempotent: on an existing install it runs in **upgrade mode**: rewrites the caller from the template
     (keeping input values), bumps the pin, leaves `dante-setup` alone unless asked, and applies the release's
     Upgrade notes. The same pin twice → no diff, no commit, no PR;
   - **pin:** the release tag `v<plugin version>`; before the first release, `--sha <commit>` with the label
     `pre-v<version>` (init stops when there is neither);
   - **checks** are read-only `gh api` calls; a private repo on a free plan (403 "Upgrade to GitHub Pro") counts
     as "no protection possible", not "can't read". It also checks that the `gh` token has the `workflow`
     scope (else the push of a workflow file is rejected) and creates the `dante` label when missing (the one
     write outside the PR; without it no issue can be labelled);
   - **Dependabot:** an existing `github-actions` entry is left alone (Dependabot refuses a second one for the
     same directory); the PR body shows the `ignore:` lines that limit it to minor bumps of dante-ai;
   - **CI-copy:** a matrix collapses to its newest value; `actions/checkout` and the test command are not copied;
   - **offline mode:** with no `origin` on github.com (evals), init writes and commits on `dante/init` and skips
     the checks, the label, the push and the PR.
3. Merge the PR.

**Uninstall** (README section, no command): delete the caller and `dante-setup`, the dante-ai entry in
`dependabot.yml`, the CLAUDE.md block and the `dante*` labels; `docs/dante/**` may stay as a record.

**Commit identity:** commits and PRs use the Claude GitHub App token, so the project's own CI runs on dante
PRs and DEV's fix pushes.

**Auto-merge (optional, not part of setup)** `[post-v0: step 7]`: `automerge: on` in the caller (a workflow edit,
reviewed like any other: by hand, or `/dante:init --automerge`, rev 21). With `--automerge`, init also:
- writes `.github/CODEOWNERS` owning `/.github/`, `**/CODEOWNERS`, `/.claude/` and `**/CLAUDE.md` for the
  person running it, only when the repo has no CODEOWNERS file (an existing one is never changed);
- `init automerge-settings` reads the repo and plans "Allow auto-merge" plus a ruleset "dante auto-merge
  backstops" on `~DEFAULT_BRANCH` holding only the missing rules among a required status check (the person
  picks from the checks that ran on the default branch, dante's own left out) and Code Owner review (0
  approvals); with their yes, `--apply` makes them with the person's own `gh` login. These are the only repo
  settings dante ever changes, only here: locally, never from Actions, never an existing rule. It refuses on
  a private repo on a free plan, a merge queue, no admin access, no check on the default branch, or a
  same-named ruleset that doesn't do its job;
- with `--merge-token-file <path>` or `--merge-token-env <NAME>`, `init merge-token` reads the token itself
  (the model never reads it; a token in the command arguments is refused and called leaked), checks it (a
  human writer's, can read the repo's PRs) and sets `DANTE_MERGE_TOKEN` through `gh secret set` on stdin,
  printing only the owner; `--delete-file` removes the file after. GitHub has no API that creates a PAT, so
  the person makes it in the browser.

**Stitch visuals (optional, not part of setup)** `[post-v0: step 8]`: set `stitch: on` in the CLAUDE.md dante block;
locally export `STITCH_API_KEY` (the PNG download reads it) and `claude mcp add --scope user --transport http stitch
https://stitch.googleapis.com/mcp --header 'X-Goog-Api-Key: ${STITCH_API_KEY}'`; in Actions add repo secret `STITCH_API_KEY` (a team Google account's key) and the
caller's optional secret line. Intake text, `design.md` and tokens go to Google (Labs terms; human review
possible): don't enable for confidential projects. `/dante:init` doesn't prompt for it; `/dante:init --stitch` (rev 22) sets it
up after a yes to that warning: `stitch: on` in the block, `--stitch-key-file <path>` / `--stitch-key-env <NAME>` → `dante_init.py
stitch-key` checks the key with one read-only Stitch call (`list_projects`: the handshake and `tools/list` accept any
key) and sets `STITCH_API_KEY` on stdin, and, with another yes, the user-scope `stitch` server whose header is
`${STITCH_API_KEY}` (Claude Code expands it; the key is never written to a config).

**Own GitHub App (optional, user decision)** `[post-v0: step 9]`: for a dante-named bot identity instead of
`claude[bot]`. `/dante:init --app` creates a private, webhook-less app `<owner>-dante` via the manifest flow,
the workflow mints its token with `actions/create-github-app-token` and passes it as `github_token`; the
Claude GitHub App is then not needed, so the setup list doesn't grow. Never requests the `workflows`
permission. It still can't approve its own PRs and doesn't enable `@dante` mentions.

### 5.9 Self-improvement

- `evals/fixtures/` — 3–5 tiny zero-dependency sample repos (runtimes preinstalled on `ubuntu-latest`).
- `evals/cases/<name>.md` — each case: front-matter `fixture:` (a folder under `evals/fixtures/`) and
  `max_turns:` (per invocation), then three fenced blocks by info string: ` ```setup ` (optional bash, run
  after the fixture's first commit, e.g. to prepare a run branch), ` ```steps ` (one invocation per non-empty
  line; `{id}` becomes the run id) and ` ```checks ` (one per line, `<name> :: <bash>`). `check_repo.py`
  validates the format and that the fixture exists. Fixtures store `CLAUDE.md` / `.claude/` renamed
  (`*.fixture`) so they don't load into dante-ai sessions; the runner renames them on copy.
- **Runner: `evals/run.sh`** (`SP-18`: `claude plugin eval` runs one prompt per case, so it can't replay fresh
  sessions). It copies the fixture to a temp dir, runs `git init`, and runs each step as a fresh
  `claude -p --plugin-dir … --max-turns …` in **local mode**. Scripted replies go through `/dante:run <id>
  "reply"` and `/dante:approve <id>` as follow-up invocations (so resume is tested and no skill has an eval
  branch). The run id is the `dante/*` branch the setup or the first step created. Checks run on that branch
  with `REPO`, `ID`, `BR`, `DIR` and the helpers `field`, `art`, `role_files`, `only_under`. Per case it
  prints `PASS`, `FAIL <case>: <check>`, `BUDGET <case>: step <n>` (`--max-turns` hit) or `ERROR <case>:
  step <n>: <message>` (the session itself failed), or `LIMIT <case>: step <n>: <message>` when the account's
  usage or rate limit was hit: the remaining cases are then `SKIPPED`, since they would hit it too; exit 0 all
  pass, 1 any FAIL or ERROR, 3 only BUDGET, 4 a LIMIT and no FAIL (the workflows warn: re-run after the reset). Reports go to `evals/reports/` (gitignored). It uses model credits and is not in
  `ci.yml`. Evals run with Stitch off (`--strict-mcp-config`: no user MCP servers). **Usage** (rev 19): every step runs on one model, `DANTE_EVAL_MODEL`
  (default `sonnet`, as in CI), so a local run does not spend the usage limit on the user's default model; role
  subagents run in the foreground (`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`, as in `dante-run.yml`), so each
  step's JSON covers the whole session; each report row ends with the case's list-price cost and turns.
- **Mechanical checks gate the result:** pipeline chosen, artifacts exist (incl. `review.md` with a
  verdict), fixture tests pass, branch and `status.md` correct. The judge `[post-v0: step 6]` (`evals/judge.md`, fresh
  `claude -p`, binary rubric) is advisory. "Budget exhausted" is its own outcome.
- **Deterministic CI (`ci.yml`)**, on every PR and push to main, the default branch's required status check:
  `python3 -I scripts/check_repo.py` (`plugin.json` and `marketplace.json` parse and agree on name; every
  skill and agent has valid frontmatter, and every `skills:` name exists; on a tag, `plugin.json` version =
  tag and the marketplace pin = tag), `actionlint` (pinned binary, CI only) on `.github/workflows/*` and
  `templates/workflows/*`, `scripts/test_automerge_gate.py` (canned `gh` output and diffs → arm/refuse, incl.
  every risk category; from build step 7), the unit tests of `check_repo.py` and `redact.py`, and the docs
  checker test plus `check_docs.py --informational STALE` (a stale doc is a prompt for judgment, not a
  failure; the doc rule still applies and REVIEWER checks it). No Claude, no
  secrets, runs on fork PRs.
- **QA on dante-ai's own PRs** (dogfooding): `ci.yml`'s commands are the project's tests. A prompt-only change
  has no automated behavior test in the run: QA lists "evals report on this PR" as a `human-check`, and the
  `evals.yml` report is the evidence the human reads.
- Includes one case for this repo's own doc rule (a change under an active doc's `owner_area` must update
  that doc), so the `docs` task (5.2 SA) is exercised.
- **On PRs** touching `skills/ agents/ commands/ templates/` (not `skills/*/scripts/test_*.py`) or
  `scripts/dante_init.py`, once per PR (opened, reopened, ready for review; never a draft) and again each time a
  writer adds the `evals` label, which the run takes off (rev 19: unit-tested scripts and the Actions-only
  `dante-run.yml` are not exercised by local-mode evals, and a re-run on every push spent a full suite each): run all cases, post
  an **advisory** report comment. `evals/` is taken from the base SHA (`git checkout $BASE_SHA -- evals/`).
  If the PR changes `evals/**` or `.github/**`, the report starts with "this PR changes its own evaluation".
  CODEOWNERS covers those paths. `concurrency` cancel-in-progress, `timeout-minutes`, per-case `--max-turns`.
  No runs on fork PRs. Built: `.github/workflows/evals.yml` (also runs when it changes itself; skips Dependabot
  PRs; installs the Claude Code version the pinned action runs) and `scripts/evals_report.py`, which keeps one
  comment per PR (marker `<!-- dante-ai:evals -->`) and says so when the run wrote no report. The job fails when a
  case FAILs, but it is not a required check: the result stays advisory.
- **Weekly / manual** `[post-v0: step 6]`: full run → `dante-audit` (invoked by name; its description keeps it out of dante runs)
  reads the report → at most one improvement PR (opened with
  the App token so `evals.yml` runs on it). The before/after numbers come from `evals.yml` reports, never
  from text the audit writes. Built (rev 18) as `.github/workflows/weekly.yml`: `schedule` (Mondays 04:00 UTC)
  and `workflow_dispatch` (optional `cases`); job `evals` runs `evals/run.sh --keep` on the default branch with
  the judge on (`DANTE_EVAL_JUDGE=1`), uploads the reports and case repos, and writes the report to the job
  summary (rev 19: a scheduled run is skipped when no commit in 7 days touched `skills agents commands templates
scripts/dante_init.py evals`); job `audit` (after it, only when the report has a `FAIL` row: `ERROR`, `BUDGET`, `LIMIT` and `SKIPPED` are infra) downloads them and runs `claude-code-action` with
  "/dante-audit <report dir> <case repos dir> <run URL>", `audit_pr.py` allow-listed by path. The PR body
  gives the "before" as the weekly run's outcome for the case (its URL); the "after" is the `evals.yml`
  comment on the PR.
- **Judge** `[step 6]`: with `DANTE_EVAL_JUDGE=1`, after a case's checks (PASS or FAIL, when a run id exists)
  the runner gives `evals_judge.py prompt`'s output to a fresh `claude -p --max-turns 3` (no plugin, no
  tools), parses it with `evals_judge.py parse`, saves `judge.md` in the case's report folder and adds a row to
  the report's `## Judge (advisory)` table (`yes/applicable`, the `no` items). It never changes an outcome or
  the exit code; a judge that fails to answer is recorded as "no answer".
- A human reviews and merges. Nothing self-merges in dante-ai: the gate refuses every PR in a repo whose
  `.claude-plugin/plugin.json` on the default branch names `dante`, and `dante-audit` PRs aren't `dante/<id>` branches. Add case
  subsets, re-runs or run-history signals only when the suite grows past ~8 cases or results flip in practice.

### 5.10 Dogfooding (dante-ai builds dante-ai)

- v0 is built by hand (this design → plan → implementation).
- Once v0 handles a `feature` pipeline end to end, the first tag (`v0.1.0`) is cut by hand and the dante-ai
  repo runs `/dante:init` on itself; new work on dante-ai goes through issues.
- **Isolation rule:** dante-ai's own caller calls `<owner>/dante-ai/.github/workflows/dante-run.yml@<sha>` of
  the latest release, never `./.github/workflows/dante-run.yml` (that would run the branch being changed).
  Dependabot bumps it after each release; a human merges. A change to dante's prompts, the gate or
  `dante-run.yml` is evaluated by `evals.yml` (advisory) and reviewed by a human; it can't drive or approve
  its own run. Before a release it is exercised in the canary (5.11), then in dante-ai by the release.
- Local runs on dante-ai use the installed plugin, which the marketplace pins to the latest release tag
  (5.11), never the working tree or `main`. Testing an unreleased change locally is explicit:
  `claude --plugin-dir .` in a scratch clone.

### 5.11 Versioning & releases of dante-ai

- SemVer; the version lives only in `plugin.json`, and `ci.yml` checks on the tag that `plugin.json` and the
  git tag agree. `marketplace.json` pins the plugin `source` to the release tag: each release PR bumps it
  (the same PR as `plugin.json`), so `/plugin install` and `/plugin update` serve only released code.
- **Checked before the tag** `[post-v0: step 5(a)]` (C3): a tag made by the tag job's `GITHUB_TOKEN` starts no
  `ci.yml` run, so `check_repo.py` checks on every run, not only on tags: the marketplace `ref` is
  `v<plugin.json version>` (`PIN_VERSION`) and `CHANGELOG.md` has a `## [<version>]` section
  (`CHANGELOG_VERSION`). The release PR's own checks prove the pair before the merge; the tag checks stay.
  Between the merge and the tag job (seconds), the pin names a tag that doesn't exist yet (C4, accepted); if the
  job fails, its `merged` comment gives the manual command.
- **Release rules for dante's `release` pipeline** live in dante-ai's `CLAUDE.md` (Releases section), as any
  project's would (5.2 DEVOPS): `plugin.json` holds the version; the marketplace `ref` becomes
  `v<version>`; the CHANGELOG section starts with `### Upgrade notes` and `### Rollback`; the README status
  line names the version; a `caller_version` change makes the Upgrade notes say "re-run `/dante:init`"; the
  canary checklist below is a `human-check` item; no publish workflow (the marketplace reads the tag).
- **Canary before each tag** `[post-v0: step 5]`: a sandbox target repo (owned by the maintainer, no real users;
  `deniotokiari/dante-sandbox`, private, also the step-3 build target) has its caller
  pinned to the release PR's head SHA (`/dante:init --sha <head>` there, by the maintainer). A smoke checklist, part of the release PR body, runs there: label → plan → `/dante approve`
  → draft PR → QA/REVIEWER → COMMENT review → one human review comment → fix push (→ gate, from step 7).
  The human merges only when it passes; the result is linked in the release PR. Releases go through dante's own
  `release` pipeline once a released version has it: `v0.2.0` (which ships it) is cut by hand, then
  Dependabot bumps dante-ai's caller to it and `/dante:init` adds the new trigger, and the next release is
  dante's. No moving `v1` tag is published.
- **Breaking change** (major) = renaming, removing or changing the meaning of anything listed in 5.13
  (a label, `status.md` field, artifact path or format, ID scheme, command name, `/dante` verb, CLAUDE.md block
  key, or anything in the caller contract: triggers, permissions, workflow inputs/secrets, `caller_version`). Adding an optional field, label, input, secret, verb or role
  with a safe default is minor, and so is a caller trigger or permission that only enables a new job (below).
- **Optional caller additions** `[post-v0: step 5(a)]`: a new trigger or permission that only enables a new
  job is added to the caller template without a `caller_version` bump; older callers keep working without it,
  and the release's Upgrade notes say "optional: re-run `/dante:init` to get <what>". `caller_version` changes
  only when an older caller would break.
- **Contract checks** `[post-v0: step 5(b)]` (gap C5), in `check_repo.py` on every run:
  - `CALLER_PERMISSIONS`: every permission a job of `dante-run.yml` asks for is granted, at that level or
    higher, by the caller template's `permissions:` (`SP-39`: otherwise every pinned caller fails at startup);
  - `CALLER_CONTRACT`: `scripts/caller_contract.json` records the contract of the current `caller_version`
    (the `workflow_call` inputs with type and `required`, the secrets with `required`). A breaking difference
    (an input or secret removed, a new required one, one made required, a type changed) with the same
    `CALLER_VERSION` → "breaking caller-contract change needs a `caller_version` bump". Any other difference,
    or a `CALLER_VERSION` other than the file's `caller_version` → "update `scripts/caller_contract.json`".
  - `CALLER_BUMP_NOTE` (the "marked breaking" half): the file also holds `released_caller_version`, the
    caller version of the last release. While `caller_version` is greater, the first version section of
    `CHANGELOG.md` (`[Unreleased]`, or the release being cut) must have `### Upgrade notes` naming
    `/dante:init`. A release PR sets `released_caller_version` to `caller_version` (dante-ai's release rules).
- **Upgrades:** within a major, Dependabot opens a PR bumping the caller's SHA and `# vX.Y.Z` comment, with the
  release notes in its body; a human merges it (workflow files never auto-merge; projects that auto-merge
  Dependabot PRs must exclude dante-ai). Dependabot's default cooldown holds a new release back 3 days, so targets
  get it about 3 days after it's cut (`SP-15`); dante-ai's own `dependabot.yml` excludes itself. Across majors, re-run `/dante:init` locally; the Dependabot entry ignores majors. If
  a major bump is merged anyway, the next run fails fast via `caller_version`.
- **Release notes:** each GitHub Release and `CHANGELOG.md` entry has an `Upgrade notes` section: "none", or
  the exact steps, and a `Rollback` line (usually "revert the Dependabot PR"; for a major, re-run the previous
  `/dante:init`). A broken release is never deleted or re-tagged: a patch release fixes it, and its notes say
  which runs to restart.
- **In-flight runs:** a run resumed under a different major `dante_version` stops and asks (offering "restart
  from the earliest affected role, keep artifacts"). Local installs may be newer than the Actions pin.

### 5.12 Automated review & auto-merge `[post-v0: step 7]`

REVIEWER, its verdict and the COMMENT review are v0 (5.2, 5.4). The `Risk:` line, the gate, the disarm step,
the `automerge*` inputs and `dante:no-automerge` are step 7.

- **Review always, merge by opt-in, target repos only.** REVIEWER runs on every code PR (5.2). Auto-merge is
  enabled per target repo by the caller input `automerge` (default `off`). Only people who can merge workflow
  changes can flip it; dante's runs can't (the App token can't push workflows). Inputs: `automerge`,
  `automerge_pipelines` (default `quick-fix,feature,product,chore`; `release` is never allowed),
  `automerge_deny` (extra high-risk path globs) and `automerge_risk_terms` (extra high-risk terms), both
  appended to the built-in lists and empty by default. Merge method is always squash; there is no size cap
  (user decisions). Secret (rev 20, user decision): optional `DANTE_MERGE_TOKEN` (5.6 Gate job).
- **Never in dante-ai** (user decision, rev 4): the gate refuses every PR in a repo whose
  `.claude-plugin/plugin.json` on the default branch names `dante`, whatever the inputs say. dante-ai's own caller sets no
  `automerge*` inputs.
- **Risk decides what waits for a human** (user decision, rev 4). A PR is high risk if it touches any of:
  1. **Release:** the `release` pipeline; version files, `CHANGELOG*`, release/publish config. Exception:
     a `CHANGELOG*` change made only of added lines under an `## [Unreleased]` heading (projects that ask
     for an entry in every PR) is not release risk; the term rules still read those lines.
  2. **Project configuration:** CI and automation (`.github/**` incl. workflows, `dante-setup`,
     `dependabot.yml`; `**/CODEOWNERS`; `docs/dante/*/ci/**`; `.claude/**`; `**/CLAUDE.md`; `.mcp.json`),
     repo config (`.gitmodules`, `.gitattributes`), build/tool config, env files (`.env*`), container and
     infra files (`Dockerfile*`, compose, IaC).
  3. **Secrets:** API keys, tokens, credentials, private keys, secret stores.
  4. **Auth:** login, sessions, tokens/JWT/OAuth, permissions, roles, access control.
  5. **Payment:** billing, checkout, invoices, payment-provider SDKs and webhooks.
  6. **Dependencies:** manifests and lockfiles (per-ecosystem glob list).
  7. **DB migrations.**
  8. **Weakened tests** (rev 5): a test file deleted or moved out of the test paths, or an added skip / only /
     xfail / disable marker (per-ecosystem list). Fixed rules only.

  Two independent checks; **either one saying high blocks**, and neither can unblock the other:
  - **Fixed rules (gate):** a changed path matches the built-in high-risk globs or `automerge_deny`; or a
    built-in term or an `automerge_risk_terms` entry matches (case-insensitive) a changed file path or an
    added **or removed** line of `git diff <base>...<head>` outside `docs/dante/<id>/**` (dante's own artifacts
    name the categories; path rules still cover that folder); or a symlink or submodule changes; or tests are
    weakened (category 8). Built-in terms
    cover categories 3–5 (e.g. `token`, `secret`, `api_key`, `password`, `credential`, `private_key`, `oauth`,
    `jwt`, `auth`, `login`, `session`, `permission`, `payment`, `billing`, `checkout`, `invoice`, `stripe`).
    False positives are accepted: their cost is a human review.
  - **Model rating (REVIEWER):** `review.md`'s `Risk:` line. Anything but exactly `Risk: low` (missing,
    malformed, `high`) counts as high.
- **The gate decides, not a model.** `scripts/automerge_gate.py` runs from the pinned plugin checkout, reads
  GitHub state through `gh api` (never from the event payload, PR text or model output alone) and arms
  `gh pr merge --auto --squash --match-head-commit <head>` only if **all** hold (when the required checks have already
  passed, GitHub refuses `--auto` with "clean status": the gate then merges at once with `--squash --match-head-commit
  <head>`, rev 22, sandbox #82):
  1. **Eligible PR:** opt-in on; same-repo head `dante/<id>` authored by dante's own token identity; not
     draft; `status.md` pipeline in `automerge_pipelines` and not `release`; the diff touches no other issue's
     `docs/dante/<n>/` (so a first child PR that lands its parent's docs waits for a human); the repo is not
     dante-ai itself.
  2. **Verdicts:** `qa-report.md` and `review.md` (read at the PR head through `gh api`) say `Verdict: PASS`;
     both `Head:` values are commits of this PR; and no commit after the earlier of
     them touches files outside `docs/dante/<id>/`, except QA's own commit (its report with test files only) before
     the head REVIEWER saw. A PR whose commit list GitHub cuts (250 commits, or 300 files in one commit) is
     refused, since the gate can't see all of it (rev 23).
  3. **Human plan approval:** a `/dante approve` on issue `<id>` from a writer (5.6 Trust), newer
     than the latest update (`updated_at`) of the plan comment; only a plan comment by dante's own identity
     counts.
  4. **Low risk:** the fixed rules find nothing and `review.md` says `Risk: low`.
  5. **CI will be enforced:** the base branch has ≥1 required status check and the repo allows auto-merge.
     Otherwise refuse, so nothing merges without green checks (`SP-27`: with no rules, `--auto` merges at
     once). Read with `GET rules/branches/<base>` (`SP-28`, `contents: read`): a `required_status_checks`
     rule with ≥1 context. A 403 there (rulesets need a public repo or a paid plan) refuses. Rev 20: a
     `merge_queue` rule on the base refuses too (`SP-30` could not be tested: user-owned repos have no merge
     queue), so a project with a queue merges by hand.
  6. **No veto, no human review yet:** no `dante:no-automerge` label whose latest add by a writer isn't
     followed by a removal by a writer (label events API); no non-approve review from a writer; and no PR
     conversation comment from a writer other than a `/dante` command (this makes `disarmed: human-review`
     sticky). Labels, reviews and comments from anyone else are ignored (user decision).

  On refusal it prints `refused: <first failed rule>`, for rule 4 with the matches (e.g.
  `refused: high-risk (auth: src/session.ts; reviewer: payment)`), recorded in `status.md` by the next run, and
  comments one line. Native auto-merge then waits for required checks (and any required approvals, which only
  a human can give).
- **Backstops** (`/dante:init` prints them, and with `--automerge` sets them up locally after a yes, 5.8; a dante run never changes repo settings; rulesets need a public repo or a
  paid plan): a ruleset on the default branch
  with required status checks (the project's CI) and "Require review from Code Owners", plus CODEOWNERS
  covering `.github/**` and the automation files above. **What this does not guarantee** (rev 5): the model
  holds a token that can merge, so the gate stops honest mistakes, not a steered model. The ruleset blocks a
  self-merge only on CODEOWNERS paths; elsewhere (including auth or payment logic that the term rules catch) a
  steered model could run `gh pr merge` on a green PR itself. This holds with auto-merge off too, whenever the
  default branch requires no approving review; `/dante:init` warns about it. A merge identity that the model
  never holds would close the gap (later; `SP-31`: a ruleset bypass limited to that identity).
- **Security:** injection that steers REVIEWER to `PASS` and `Risk: low` defeats two inputs. The fixed
  risk rules, plan approval, CI and veto are deterministic, so high-risk paths and terms block regardless.
  Review/gate logic loads from the pinned dante-ai commit, the gate runs in its own job the model never
  touched, and the opt-in and extra lists come from the caller
  file dante can't push. Fork PRs never qualify (rule 1). Residual risk accepted (user decision, rev 4): a
  risky change that avoids every listed path and term **and** fools REVIEWER can merge on green CI.
- **Local:** REVIEWER runs the same way (including `Risk:`); the gate never runs.

### 5.13 Contracts and artifacts (reference)

One list of everything a target repo, a human or a later dante version depends on. The sections linked here
define the behavior; this section only collects the names and formats. A change to anything here is a
breaking or minor change by 5.11, and a change that adds, renames or removes an entry updates this list in
the same change.

**Artifacts** (under `<root>/<id>/`, root = `artifacts_dir`, default `docs/dante`, 5.2). All are merged with
the PR except where noted; roles read only their own `<id>` (and the parent's, 5.2 Old run folders).

| File | Written by | Read by | Format | Lifetime |
|---|---|---|---|---|
| `status.md` | orchestrator only | orchestrator; the events step reads `last_handled_at` | front-matter fields below; body: question table, deviations log | updated every run |
| `project.md` | orchestrator (`project-context`) | all roles | ≤150 lines, fixed sections (5.2 Shared skills) | written on the issue's first run, reused |
| `intake.md` | PO (`po-intake`); when PO doesn't run, the orchestrator: `## Problem` = the redacted intake verbatim, one `G-1` from that text, the other sections `N/A (<pipeline>)` | all roles | Problem (PO: `### As given` = the redacted intake verbatim, then `### Problem statement`), Goals `G-n`, Users, In/Out of scope, Assumptions, Open questions (+ MoSCoW, user stories) | frozen after the first pass, updated in place by answers |
| `attachments/` | `gh-collab` | PO, UI/UX | intake images, redacted names | frozen |
| `requirements.md` | BA | UI/UX, SA, DEV, QA, REVIEWER | Flows (main, alternative, error), Edge cases, Acceptance criteria (`- AC-n (G-m): Given …, when …, then …`), Impact, Glossary, Assumptions, Open questions, Checklist | IDs never renumbered; a dropped item stays, marked `dropped: <reason>` |
| `design.md` (+ `mock.html`) | UI/UX | SA, DEV | fixed skeleton (5.2 UI/UX) | — |
| `design/*.png`, `design/stitch.md` `[post-v0: step 8]` | UI/UX visual pass | DEV (reference only) | PNG ≤1 MB, ≤10 screens | re-rendered on feedback |
| `architecture.md` + ADRs | SA (`sa-design`) | DEV, REVIEWER | ADR: context, options, decision, consequences; or the one-line "No architectural change" | ADRs go to the project's ADR folder if it has one |
| `tasks.md` | SA (`sa-tasks`); DEV ticks | orchestrator, DEV, DEVOPS, QA, REVIEWER | one line per `T-n` (5.2 SA); optional `Slices` | DEV edits only the ticks |
| `plan.md` | orchestrator | human (posted), DEV, QA, REVIEWER | pipeline + reason, skipped, `AC-n`, Must vs deferred, assumptions, open defaults, tasks, links, slices | re-posted on each plan update |
| `qa-report.md` | QA | orchestrator, DEV, REVIEWER, gate | line 1 `Verdict: PASS \| FAIL \| BLOCKED`, `Round:`, `Head:`, `AC-n` table, `QA-n` | overwritten each round |
| `review.md` | REVIEWER | orchestrator, DEV, gate | line 1 `Verdict: PASS \| FAIL`, `Round:`, `Head:`, `Risk: low \| high` `[post-v0: step 7]` (the reasons for `high` are an `R-n` finding; rev 20 dropped `Risk-reasons:`), checklist, `R-n` | overwritten each round |
| `ci/<path>` | DEVOPS (Actions) | human, who moves it into `.github/` | the proposed file as is | until moved |
| `release-notes.md` `[post-v0: step 5(a)]` | DEVOPS (`devops-release`) | release tag job (at the merge commit) | front-matter `version:` (SemVer, no `v`), optional `publish_workflow:` (file name); body = the GitHub Release text with `### Upgrade notes` and `### Rollback` | merged with the release PR |
| `health.md` `[post-v0: step 5(b)]` | DEVOPS (audit mode) | orchestrator (posts its summary) | summary line, checks table (command, exit code, result), findings `F-n` (severity, evidence, suggested issue title) | on `dante/<id>`, never merged (5.3 Chore pipeline) |

**`status.md` front-matter** (5.5): `dante_version`, `pipeline`, `reason`, `stage`
(`planning | needs-input | awaiting-approval | building | in-review | done`), `roles_done[]`, `skipped[]`, `pr`, `chore_kind`,
`qa_round`, `review_round`, `automerge` `[post-v0: step 7]`, `last_handled_at` (`created_at` + id),
`parent`, `branch`, `runs[]`. Readers tolerate missing optional fields.

**Role return block** (5.2): `result: done | needs-input | escalate | failed`, `artifacts: [...]`,
`questions: [...]`, `replies: [...]` (DEV only), `summary:` (≤5 lines), in a fenced block with info string
`dante-result` at the end of the subagent's final message. The orchestrator reads the last such block; when
there is none it re-dispatches the role once to report on the work it left, without redoing it, and only a
second reply without one counts as `failed` (a long DEV task's final message can drop the block while the work
is committed and passing).

**Commits:** every commit dante makes ends with the git trailer `Dante-Run: <id>`, in one final block with
any other trailers (e.g. `Co-Authored-By`). A commit on `dante/<id>` whose message has no line exactly
`Dante-Run: <id>` is a human commit (5.5); the line is matched, not parsed as a trailer, because an
attribution paragraph after it hides it from git's trailer parser. Orchestrator subjects: `dante(<id>):
<what>`. The orchestrator commits the planning roles' and REVIEWER's artifacts, with fixed subjects that are
the evidence for their write limits: `dante(<id>): <po|ba|uiux|sa>` for a role's own pass, `dante(<id>):
<role> answer <Q-n>` for an answer to another role, `dante(<id>): reviewer round <n>`. DEV and QA commit
themselves and follow the project's convention.

**IDs:** `G-n` (PO), `AC-n` (BA, or `plan.md`), `T-n` and `S-n` (SA), `Q-n` (`status.md`), `QA-n` (QA),
`R-n` (REVIEWER). Never renumbered or reused.

**Labels** (5.5): `dante`; stage labels `dante:needs-input`, `dante:awaiting-approval`, `dante:building`,
`dante:in-review`; `dante:no-automerge` `[post-v0: step 7]`. Names and colors live in `gh-collab`.

**Branches:** `dante/<id>`, `dante/<id>-r<n>` (5.5), `dante/local-<slug>` (5.7), `dante/init` (5.8).

**Comments** (5.6): the `/dante [text]` and `/dante approve` verbs (line 1 only); closed options `retry`,
`re-plan`, `stop`, `more`; everything else, including `/dante fix ci` from the ready comment, is free text.
Hidden marker `<!-- dante:<kind>:<id> -->` as the last line of dante's own comments, `kind` in
`plan|questions|status|stopped|cleanup|merged`, plus `automerge` `[post-v0: step 7]` (the gate's one PR comment,
by `github-actions[bot]` or the `DANTE_MERGE_TOKEN` writer: `auto-merge: armed …`, `refused: <rule>` or
`disarmed: <why>`). It counts only on a comment by a `SELF_LOGINS` login
(`claude[bot]`, `github-actions[bot]`; one definition, in `scripts/dante_events.py`, with `PLAN_LOGINS` =
`claude[bot]` for the plan comment). Cursor format: 5.5. Events file: `{cursor, plan_updated_at, events: [{kind,
id, created_at, author, body, writer, command}]}` plus `redactions` when something was taken out; a `review` event also has `state`, a `review_comment` event
`path`, `line`, `review_id` and `in_reply_to` (the thread's root comment). `gh_ops.py` ops: `post`, `label`,
`ensure-dante`, `cleanup`, `intake` (read-only, also local), `pr-open`, `pr-ready`, `pr-state`, `review-post`, `reply`, `resolve-threads`, `push`,
`merged` `[post-v0: step 5(a)]` (`--issue`, `--pr`, `--note-file`: the `release-tag` job's note), `close`
`[post-v0: step 5(b)]` (`--issue`; closes it as completed, a no-op when closed; a `chore` audit's end),
`split` `[post-v0: step 5(c)]` (`--issue`, `--slices-file`: JSON `[{id, title, body, depends_on}]`; creates the
missing children, links them, prints `{S-n: number}`) and `links` (`--issue`; prints `{parent, blocked_by:
[{number, state}]}`, from the API, else from dante's body marker and "Blocked by" line), `automerge-state`
`[post-v0: step 7]` (`--issue`; prints `off`, `armed`, `refused: …` or `disarmed: …` from the gate's comment).
`scripts/automerge_gate.py` `[post-v0: step 7]`: `arm` (`--issue`, `--pipelines`, `--deny`, `--terms`,
`--token-kind pat|github`) and `disarm` (`--issue`, `--why`).
`reply` answers one event once: `--issue`, `--event-id`, and the marker `<!-- dante:reply:<issue>:<event id> -->`.

**Slash commands** (5.1): `/dante:run`, `/dante:approve`, `/dante:init` (`--app` `[post-v0: step 9]`).

**CLAUDE.md dante block** (between `<!-- dante:begin -->` and `<!-- dante:end -->`, read from the default
branch): the old-run-folders rule, `artifacts_dir:`, `prompt_paths:`, `stitch:` `[post-v0: step 8]`.

**Caller contract** (5.6): triggers (`pull_request: [closed]`, optional, `[post-v0: step 5(a)]`); `permissions`; inputs `caller_version`, `timeout_minutes`, `max_turns`,
`max_runs_per_issue`, and `automerge`, `automerge_pipelines`, `automerge_deny`, `automerge_risk_terms`
`[post-v0: step 7]`; secrets `ANTHROPIC_API_KEY` / `CLAUDE_CODE_OAUTH_TOKEN`, `STITCH_API_KEY`
`[post-v0: step 8]`; the setup composite path `.github/actions/dante-setup`.

**Gate output** `[post-v0: step 7]` (5.12): `refused: <first failed rule>` (with matches for rule 4), and the
`automerge` values in `status.md`.

## 6. Left to the builder

- Exact wording of skills/prompts and artifact templates.
- Exact classification heuristics inside the orchestrator (start simple; evals tune it).
- Exact tool allow-lists per role subagent, following the "Tools" lines in 5.2.
- Fixture repos' content and the initial 3–5 eval cases.
- Default `timeout-minutes` / `--max-turns` values: `timeout_minutes: 55` (under the App token's 1-hour
  life, `SP-10`), `max_turns: 150`. Measured in Actions: a plan-only `quick-fix` run took 13 turns and 53 s; a
  full `feature` build (DEV ×3, QA, REVIEWER) took 21 main-session turns, 2.3 min and $0.42 (`SP-21`).
- The default `model:` per role subagent (rev 23): PO `haiku`; BA, UI/UX and DEVOPS `sonnet`; SA, DEV, QA and
  REVIEWER `inherit`, so the model the human chose decides on code and verdicts.
- `redact.py`'s pattern list (common provider token prefixes, private key blocks, `key=value` secrets).
- The orchestrator's decline heuristics and the wording of the comment classification (resume / change /
  question).
- The exact high-risk globs per category (per-ecosystem manifests/lockfiles, migrations, build/infra config)
  and the built-in term list and matching (whole word vs substring, tuned on fixtures); the gate's exact
  `gh api` calls; the per-ecosystem test paths and skip markers (category 8).
- An informational `dante/review` commit status, a `dante:automerge` label while armed, or a merge-method input:
  add only if users ask.
- More `/dante` verbs (`status`, `stop`; removing the `dante` label already stops a run), a CI-failure
  trigger (`workflow_run`), a `base_branch` input, retention for old `docs/dante/*` folders, and an own-app
  name prompt: add only if users ask.
- A deprecation window for renamed inputs/labels; a support window for old majors (latest release only while
  pre-1.0).
- Stitch prompt wording, design-system use, variants.

## 7. Build order

v0 = steps 0–4 (§1). Steps 5–9 are post-v0. Each step ends with a **Done when** list: every item is a
command, an eval case or a behavior seen in a sandbox repo, and the step isn't done until all of them hold.
Spike questions are in 7.2 (`SP-n`); the rest of this doc cites them by ID.

### 7.1 Steps

0. **Spike** in a scratch repo and a sandbox target: answer every v0 row of 7.2.
   **Done when:** each v0 `SP-n` has a result recorded in 7.2; each failed one has its fallback chosen and the
   design updated (§8 stop rule); one real `feature` run is measured (turns, minutes, cost) and the §6
   defaults (`timeout-minutes`, `--max-turns`) are set from it.
1. **Local core:** skeleton + manifest + marketplace (pinned to a tag from the first release on); `ci.yml` +
   `scripts/check_repo.py` as the required check; orchestrator, `project-context`, local `gh-collab` (incl.
   `redact.py`), `status.md` + resume, branch `dante/<id>`, **plan gate**, role results handling, `quick-fix`
   pipeline, QA loop cap — local only.
   **Done when:**
   - `ci.yml` passes on main and is the default branch's required status check;
   - on a fixture, `/dante:run "<text>"` picks `quick-fix`, writes `project.md`, `plan.md` and `status.md`
     on `dante/local-<slug>`, and stops at the plan gate;
   - `/dante:approve <id>` in a **new** session resumes from `status.md`, and DEV → QA end with
     `Verdict: PASS` and ticked tasks;
   - a fixture whose fix can't pass stops at `qa_round` 3 with `more` / `re-plan` / `stop`;
   - a role returning `failed` stops the run with `retry` / `re-plan` / `stop`;
   - a token planted in the intake text is committed as `[redacted: <kind>]`.
2. **All v0 roles:** PO, BA, UI/UX, SA, REVIEWER, the `feature` pipeline, minimal `evals/run.sh` (or
   `claude plugin eval`, `SP-18`) with 2 cases and mechanical checks only. (REVIEWER in v0: user decision.)
   **Done when:**
   - the `quick-fix` and `feature` eval cases pass their mechanical checks (§5.9) on a clean checkout;
   - `review.md` has `Verdict:`, `Round:` and `Head:`; a planted blocking issue yields `Verdict: FAIL`
     and one DEV fix round;
   - every planning role's `git diff --name-only` stays inside its write limit (5.2) in both cases.
3. **Actions**, in small steps, each checked in the sandbox target:
   (a) `dante-run.yml` + hand-written caller, label → plan comment, filters, `resolve` job (permission check,
   `<id>`, concurrency), events step;
   (b) reply and `/dante approve` → draft PR, labels;
   (c) review → fix push, with target CI firing, COMMENT review posted;
   (d) `/dante:init` (caller, setup composite, Dependabot entry; upgrade mode).
   **Done when:**
   - (a) labeling an issue posts the plan comment with `dante:awaiting-approval`; a non-writer's comment
     ends in `resolve` as success with nothing else run; two comments in quick succession are handled by
     one run in `(created_at, id)` order;
   - (b) a partial answer and then `/dante approve` lead to a draft PR whose labels follow each stage;
   - (c) a human review comment leads to a fix push that starts the target's CI, then a COMMENT review and
     a resolved dante thread;
   - (d) `/dante:init` on a fresh repo opens a PR that, once merged, makes (a)–(c) work; running it again
     changes nothing but the pin.
4. **Dogfood:** `evals.yml` on PRs, hand-cut `v0.1.0`, dante-ai's own caller via `/dante:init`.
   **Done when:** `evals.yml` posts an advisory report on a PR; `v0.1.0` is tagged and the marketplace pins
   it; one real dante-ai issue reaches a merged PR via dante (§1 v0 done).
   **Done** (2026-12-24): the report comment on PR #7 (7/7 PASS first on PR #9); `v0.1.0` tagged on `866345c`
   after a sandbox canary (ci on the tag failed in a test that read `GITHUB_REF`, fixed in #9, not re-tagged);
   dante-ai's caller installed by `/dante:init` (#10); issue #11 planned, built, reviewed and merged as #12.
5. **More pipelines:** `release`, `product`, `chore` (incl. the release tag job), slice dependencies, and
   the canary repo + smoke checklist for dante-ai's own releases (`SP-22`–`SP-24`). Built in three parts, in
   this order (user decision, rev 15):
   (a) **release:** DEVOPS (`agents/devops.md`, `devops-release`, `release_facts.py`), the `release`
   pipeline and REVIEWER's release mode, the `release-tag` and `merged` jobs (F1), `pull_request: [closed]`
   in the caller template, `check_repo.py` `PIN_VERSION` / `CHANGELOG_VERSION` (C3), dante-ai's Releases rules
   in `CLAUDE.md`, the `release` eval case; then `v0.2.0` by hand, the Dependabot bump (F7, `SP-15`), and
   dante's first release of dante-ai;
   (b) **chore:** CI/quality, dependency upgrade, audit (`devops-ci` audit mode, `health.md`, A10), A2/A3, C5;
   built as `devops-ci` (three modes, `chore_facts.py`, `templates/health.md`), the `chore` pipeline in the
   orchestrator (classify, plan, audit end state, context refresh), `project-context` mode `refresh`,
   `gh_ops.py close`, `check_repo.py` `CALLER_PERMISSIONS` / `CALLER_CONTRACT` with
   `scripts/caller_contract.json`, and the `chore-ci` and `chore-audit` eval cases;
   (c) **product + splitting:** the `product` pipeline (classify, setup tasks, context refresh per task),
   splitting in `feature` and `product` (`gh_ops.py split` and `links`, child runs, blockers), the `product`
   and `split-plan` eval cases (`SP-23`, D2).
   **Done when (c):** met 2026-12-26 (dante-ai PR #25: unit tests in `ci.yml`, `product` and `split-plan`
   PASS with the other cases; sandbox: #54 (two slices) approved → unlabeled sub-issues #55, #56 with #56
   blocked by #55, checklist, `stage: done`; #56 labeled first → "Blocked by #55", no branch; #55 → PR #57
   with `.dante/54/` and `.dante/55/`, merged; then a plain comment started #56 → PR #58, merged; a comment on
   #54 refreshed its checklist in place. Found there: #56 planned before its sync with `main` (fixed: explicit
   commands and an ancestor check before planning; the build's own sync had already brought S-1 in)).
   - the unit tests for `gh_ops.py split` and `links` pass in `ci.yml`;
   - the `product` eval case passes (an empty fixture ends at `in-review` with a stack ADR, a skeleton task
     before a devops CI task, a passing test suite, QA PASS and `review.md`); the `split-plan` case passes (a
     two-part intake gets a plan with two slices and `depends on:`); the other cases still pass;
   - in the sandbox: a two-slice issue is approved, gets two unlabeled sub-issues with a "blocked by" link and a
     checklist, and ends with `stage: done`; the blocked child refuses to start while its blocker is open;
     the first child reaches a ready PR from `dante/<parent>` with the parent's artifacts.
   **Done when (b):** met 2026-12-25 (dante-ai PR #24: unit tests in `ci.yml`, all eval cases PASS; sandbox:
   `ci` #45 → PR #47 with `.dante/45/ci/workflows/ci.yml`, moved by a human commit that re-ran QA and the
   review, merged; `deps` #46 → PR #48, `requests` 2.31.0 → 2.34.2 within its major, merged; audit #44
   commented with `health.md` on `dante/44` and closed, no PR).
   - the unit tests for `chore_facts.py`, `gh_ops.py close` and the new `check_repo.py` findings pass in `ci.yml`;
   - the `chore-ci` eval case passes (a fixture without CI ends at `in-review` with a workflow that runs its
     tests, QA PASS, `review.md`, and DEVOPS inside its write limit), the `chore-audit` case passes (stage
     `done`, `health.md` with commands and exit codes, nothing changed outside `<dir>`), and the other cases
     still pass;
   - in the sandbox: a `ci` chore reaches a ready PR with its workflow under `<dir>ci/`; a `deps` chore
     reaches a ready PR whose lockfile or pin is the tool's output; an audit issue gets one health comment, is
     closed, and has no PR.
   **Done when (a):**
   - the unit tests for `release_facts.py`, `dante_release.py`, `gh_ops.py merged`, `dante_resolve.py` on
     `pull_request: closed`, and the new `check_repo.py` findings pass in `ci.yml`;
   - the `release` eval case passes: a fixture with a tag and a `feat:` commit since ends at `in-review` with
     the minor version in its version file, a CHANGELOG section, `release-notes.md`, `review.md`, no
     `qa-report.md`, no tag, and DEVOPS inside its write limit;
   - in the sandbox, with its caller pinned to the branch head: an issue asking for a release reaches a ready
     release PR; after the human merge the tag and GitHub Release `v<ver>` exist at the merge commit, the issue
     has one "done: merged" comment and no stage label; re-running the job creates nothing; a merged
     non-release dante PR gets the comment and label cleanup only; `SP-22`, `SP-24`, `SP-39` have results;
   - `v0.2.0` is tagged after a canary pass, Dependabot's bump of dante-ai's caller to it merges, and an issue
     on dante-ai ("release dante-ai") reaches a release PR that the user merges, and the tag job tags it.
   **Done when (all of step 5):** an eval case per pipeline passes; a dante-ai release is cut through the `release`
   pipeline after a canary pass; the first Dependabot bump of dante-ai's own caller after `v0.2.0` merges
   (SHA + version comment on a reusable workflow, `SP-15` confirmed in practice).
6. **Self-improvement:** judge, weekly run, `dante-audit` improvement PR. Built as `evals/judge.md`,
   `scripts/evals_judge.py`, the judge step in `evals/run.sh`, `.github/workflows/weekly.yml`,
   `.claude/skills/dante-audit/` (`SKILL.md`, `scripts/audit_pr.py`) (rev 18).
   **Done when:** a weekly run produces a report and, for a failing case, one improvement PR whose
   before/after numbers come from `evals.yml`. **Met 2026-12-27:** weekly run 52001713006 wrote the report
   with the judge (12 PASS, audit skipped); `/dante-audit`, invoked by hand on PR #28's `evals.yml` report
   (`product` FAIL: `project refreshed`), classed it as behavior and opened PR #30 through `audit_pr.py`
   (one orchestrator rule made a Walk-tasks step); its `evals.yml` run passed `project refreshed` and 11 of
   12 cases. `product` then stopped on a DEV reply with no `dante-result` block, a separate failure left
   for the next audit (fixed by rev 22's result-block re-ask; PR #37's `evals.yml`: 12/12 PASS). The `claude-code-action` path of the `audit` job has not yet run on a real failure: after rev 22 no case fails, and the audit never runs on an invented one (it may not touch `evals/`), so it waits for the next real FAIL in a weekly run.
7. **Auto-merge:** disarm step + gate job, `automerge_gate.py` + its test (incl. risk cases: each category
   by path, by term, by `Risk: high`, by a missing `Risk:` line), inputs, `dante:no-automerge`, REVIEWER's
   `Risk:` line. Spike first: `SP-25`–`SP-31`.
   **Done when:** `test_automerge_gate.py` passes in `ci.yml`; in the sandbox, a low-risk PR merges on green
   checks, and a high-risk one, a vetoed one and one with a human review comment are each refused with the
   right `refused:` line.
   **Done** (#32; sandbox #65–#71, rev 20). The gate armed sandbox PR #71 (low-risk, #66), which merged on a
   green `test` under a ruleset with a required check and Code Owner review; it refused #70 (`high-risk
   (secrets: README.md (secret))`), #69 with the veto label (`veto: dante:no-automerge`) and, after the label
   came off, #69 again on a writer's PR comment (`human review`). A human push to `dante/68` ran only
   `push-disarm`. With `GITHUB_TOKEN` as the merge identity, #71's merge started no workflows, so the
   `merged` job never closed #66 (SP-25); the gate comment and `/dante:init` say so. SP-29's dante-authored
   case stays open: rule 4 refuses every code-owned path the backstop covers, so the gate never arms one.
8. **Stitch visual pass** (optional). Spike first: `SP-32`.
   **Done when:** with `stitch: on`, a UI case writes `design/*.png` + `design/stitch.md`; with it off, or
   with a failing key, the same case passes text-only with a `skipped[]` entry.
   **Done** (2026-12-27, rev 22): sandbox #78 (`stitch: on`, `STITCH_API_KEY`, caller pinned by sandbox #77) planned
   a web page with `design/S-todos.png`, `design/stitch.md` (one deviation noted, `design.md` wins) and the image in
   the plan comment; the `stitch-off` eval case (`stitch: on`, no server: evals pass `--strict-mcp-config`) PASS
   with `stitch` in `skipped` and a text-only plan. A failing key takes the same skip path (UI/UX's "any Stitch
   error" rule); it was not run separately.
9. **Own GitHub App** (later, optional). Spike first: `SP-33`.
   **Done when:** `/dante:init --app` creates the app and a sandbox run comments and pushes as it.

### 7.2 Spike questions

Result is filled in during the spike: `yes`, `no → fallback`, or a measured value, with a link to the
scratch run.

| ID | Question | Decides | Fallback if no | Step | Result |
|---|---|---|---|---|---|
| SP-1 | A thin caller can call `dante-run.yml` cross-repo with explicit secrets and caller-declared `permissions:` | 5.6 Workflow | none: re-plan the delivery (the copied workflow was rejected in rev 3, decision log) | 0 | yes (2026-12-22, sandbox run 51096995191): `deniotokiari/dante-sandbox` calls `dante-run.yml` cross-repo with explicit `secrets:` and caller `permissions:`; the secret arrives |
| SP-2 | `job.workflow_repository` / `job.workflow_sha` let `run` check out the plugin at the called commit into `$RUNNER_TEMP/dante-plugin` | 5.6 One pin | the OIDC `job_workflow_sha` claim | 0 | yes (2026-12-22, run 51096995191): `job.workflow_repository` / `job.workflow_sha` give the called repo and pinned SHA (the OIDC claim agrees). `actions/checkout` can't write outside the workspace, so the plugin is fetched with `git fetch --depth 1 <repo> <sha>` into `$RUNNER_TEMP/dante-plugin`; actionlint 1.7.12 needs an ignore for `job.workflow_*` |
| SP-3 | `uses: ./.github/actions/dante-setup` in the called workflow resolves to the caller repo | 5.6 `run`, 5.8 CI-copy rule | none: re-plan setup | 0 | yes (2026-12-22, run 51096995191): the caller's `./.github/actions/dante-setup` ran |
| SP-4 | In agent mode, `git push` to `dante/*` and `gh pr create` work with the App token | 5.2 Single writer, 5.4 | none: re-plan | 0 | push yes (run 51097037337); comments from inside the session work, as `claude[bot]` (run 51098697819). The action's `github_token` output is revoked when its step ends: post-action steps use the workflow `GITHUB_TOKEN` (`github-actions[bot]`). PR part yes (run 51173637386): in-session `gh pr create --draft`, `gh pr edit --body-file -` and `gh pr ready` work; the PR author is `app/claude` |
| SP-5 | The App token can't push `.github/workflows/**` | 5.2 DEVOPS workflow files | if it can: keep the `ci/` rule anyway (5.2) | 0 | no, as designed (2026-12-22, sandbox run 51173655403): GitHub refuses an App push of `.github/workflows/**` ("without `workflows` permission"); the `ci/` rule stands |
| SP-6 | The action's built-in write-access and bot checks apply, and `prompt:` mode ignores `trigger_phrase` | 5.6 Trust | `resolve` alone is the check (it already is) | 0 | yes (2026-12-22, run 51097147610): the action logs "Actor has write access" in prompt mode; `trigger_phrase` is ignored |
| SP-7 | Issue images (incl. private-repo attachments) download in agent mode | 5.2 gh-collab attachments | download failure → open question (5.2) | 0 | yes (2026-12-27, sandbox #75, run 52115936477): the REST `body_html` (`Accept: application/vnd.github.full+json`) gives each GitHub-hosted image as a signed `private-user-images.githubusercontent.com/…?jwt=` link, short-lived, that downloads with no token; `gh_ops.py attachments` saved the issue's image to `.dante/75/attachments/` and the plan described it. The signed host is the same for private repositories; an upload into a private repo was not tried (uploads need the web UI) |
| SP-8 | Plugin subagents load skills through `skills:` frontmatter, and how they name namespaced plugin skills | 5.1 | not decided: choose at the spike | 0 | yes (2026-12-20, `claude` 2.1.353): `skills: <name>` and `skills: <plugin>:<name>` both preload the skill into the subagent's starting context with its base directory; dante uses the bare name |
| SP-9 | The exact `permissions:` each job needs (incl. `actions: write`) | 5.6 Permissions | — (measured) | 0 | `run` needs `contents: write`, `issues: write`, `pull-requests: write`, `id-token: write` (without `id-token` the action can't get its app token: run 51097028972); `resolve`: `contents: read`, `issues: write`, `pull-requests: read` |
| SP-10 | The App token outlives a >60-min run (installation tokens last 1 h) | 5.6 `run` | split the run at the draft PR | 0 | no (2026-12-22, run 51173614606): after 63 min in-session `gh` calls fail with HTTP 401 (`git push` still worked). `timeout_minutes` defaults to 55; a stopped run resumes from `status.md` on the next comment. Automatic continuation (split at the draft PR) is later |
| SP-11 | The PR's author can post a COMMENT review on its own PR | 5.4 PR review | not decided: choose at the spike | 0 | yes (2026-12-23, sandbox run 51200830832): on a PR opened by `app/claude`, the in-session token posted a `COMMENTED` review by `claude[bot]` with `commit_id` and one inline comment at a changed line |
| SP-12 | `claude-code-action` loads the plugin from the checkout and runs `/dante:run` from `prompt:` | 5.6 `run` | none: re-plan | 0 | yes (2026-12-22, run 51097037337): `prompt: /dante:run #<n>`, `claude_args: --plugin-dir $RUNNER_TEMP/dante-plugin --max-turns <n>`; the orchestrator planned, committed and pushed `dante/<n>` |
| SP-13 | `needs.resolve.outputs` works in job-level `concurrency` | 5.6 Concurrency | none in design: re-plan the grouping | 0 | yes (2026-12-22, runs 51096995191/51097018289): two runs of one id serialize |
| SP-14 | Settings, `.mcp.json` or `CLAUDE.md` reload after a mid-run `git checkout` | 5.6 Config from the branch | if they do: load settings only from plugin and user scope | 0 | no reload (2026-12-22, run 51097045697): after a mid-run checkout the branch's `CLAUDE.md` was not in context |
| SP-15 | Dependabot bumps a SHA-pinned reusable-workflow `uses:` and its `# vX.Y.Z` comment, and the `allow:` name for it | 5.11 Upgrades | none in design: re-plan upgrades | 0 (confirmed in 5) | yes (2026-12-25): dante-ai #18 bumped the SHA and the comment `# v0.1.0` → `# v0.2.0`. The dependency name is `<owner>/dante-ai/.github/workflows/dante-run.yml`: `allow: deniotokiari/dante-ai` matched nothing (sandbox: "Found no dependencies to update after filtering allowed updates"), `"deniotokiari/dante-ai/*"` works (sandbox #39). The default cooldown is 3 days ("All versions are in cooldown period") |
| SP-16 | A reply in an existing review thread fires `pull_request_review` | 5.6 Triggers | add `pull_request_review_comment: [created]` | 0 | yes (2026-12-23, run 51201077269): a reply creates a `COMMENTED` review with an empty body and fires `pull_request_review`; no trigger change |
| SP-17 | App-token pushes satisfy "require signed commits" | 5.8 init warnings | init warns (it already does) | 0 | no (2026-12-27, sandbox #75, run 52115702183): with a `required_signatures` ruleset on `dante/**`, the push of `dante/75` was refused ("Commits must have verified signatures"); the run stopped with `retry` / `stop` and explained it. Fallback stands: init warns |
| SP-18 | `claude plugin eval` runs multi-invocation cases (resume, scripted replies) with mechanical checks | 5.9 Runner | `evals/run.sh` | 0 || no (2026-12-21, `claude` 2.1.353): one prompt per case; `context.history_file` resumes a recorded transcript, not state across fresh sessions → `evals/run.sh` |
| SP-19 | The action reports usage (turns, cost) for `runs[]`, and where its execution log is | 5.5 `runs[]`, 5.6 `run` | tokens only / no cost line | 0 | yes (2026-12-22): the `execution_file` output's `result` item has `num_turns`, `duration_ms`, `total_cost_usd`; uploaded as an artifact |
| SP-20 | The App token can resolve review threads (GraphQL `resolveReviewThread`) | 5.4, 5.2 gh-collab | threads stay open for the human | 0 | yes (2026-12-23, run 51201186120): `resolveReviewThread` works in-session; in GraphQL dante's comments have author login `claude`, `__typename: Bot` (no `[bot]` suffix) |
| SP-21 | Turns, minutes and cost of one real `feature` run | §6 defaults | — (measured) | 0 | yes (2026-12-22, runs 51097037337, 51192288964): plan-only `quick-fix` 13 turns, 53 s, $0.17; full `feature` build 21 main-session turns, 2.3 min, $0.42; defaults `max_turns: 150`, `timeout_minutes: 55` (§6) |
| SP-22 | A `GITHUB_TOKEN`-created release doesn't start workflows, and `gh workflow run` does | 5.6 Release tag | notes list the manual command | 5 | partly (2026-12-25, sandbox run 51764213546): the `v0.1.1` tag and release made by `release-tag` started no workflow (the sandbox `ci.yml` runs on every `push`); the `gh workflow run` half waits for the dispatch (`SP-39`) |
| SP-23 | The "blocked by" (issue dependencies) and sub-issues APIs work with the App token | 5.3 Splitting | links only in issue bodies (dante's marker and "Blocked by" line) | 5(c) | partly (2026-12-25, sandbox #49–#51, a user token): `POST issues/{n}/sub_issues {sub_issue_id}`, `GET …/sub_issues`, `GET issues/{n}/parent`, `POST issues/{n}/dependencies/blocked_by {issue_id}` and `GET …/blocked_by` (with `state`) work; ids, not numbers. App token: yes (2026-12-26, sandbox #54 split into #55, #56: sub-issues and #56 blocked by #55 created by `claude[bot]`) |
| SP-24 | The canary target can pin a release PR's head SHA | 5.11 Canary | — | 5 | yes (2026-12-25): the sandbox caller pinned to dante-ai PR #14's head `72c282e` before its merge ran the whole release (sandbox #29, #30) |
| SP-40 | Auto mode in Actions allows a `deps` bump (`pip install -U …`, `npm install <pkg>@<v>`) and an audit tool (`pip-audit`, `npm audit`) | 5.2 DEVOPS Chores | `deps` and `audit` locally only; Actions declines them with "run it locally" | 5(b) | partly (2026-12-25, sandbox #44, #46, caller pinned to PR #24's head): `pip list --outdated` (exit 0) and the `deps` bump of a pin file ran in Actions; `pip-audit` is not on the runner, so the audit reported "not checked". An audit tool's run under auto mode is still unchecked (A18) |
| SP-39 | A caller that grants no `actions: write` still runs every job of a `dante-run.yml` whose `release-tag` job asks for it (or every run fails at startup) | 5.6 Permissions, 5.11 Optional caller additions | leave the publish dispatch out; the notes list the command | 5(a) | no (2026-12-25, sandbox run 51765786543): `startup_failure`, no job ran → fallback taken; a release never adds a job permission the caller doesn't grant (5.6) |
| SP-25 | A token for the separate gate job can `gh pr merge --auto --match-head-commit` | 5.6 Gate job | `GITHUB_TOKEN` with `pull-requests: write` (its merge push then doesn't trigger push workflows) | 7 | yes (2026-12-27, sandbox #61): `GITHUB_TOKEN` with `pull-requests: write` in its own job armed `--auto --squash --match-head-commit`; merged by `app/github-actions`. That merge starts **no** workflows (no `pull_request: closed`, no `push` run; a user-armed merge, #60, did), so rev 20 adds the optional `DANTE_MERGE_TOKEN` secret |
| SP-26 | `--match-head-commit` holds at merge time, not only when arming; who the merge actor is | 5.12 | none in design: re-plan the gate | 7 | no (2026-12-27, sandbox #60): `--match-head-commit` binds only when arming; a writer's push after arming stayed armed and the new head merged on green checks. The merger is the identity that armed. So the disarm step is required (rev 20 adds `synchronize`) |
| SP-27 | `gh pr merge --auto` on a branch with no requirements | 5.12 rule 5 | rule 5 already refuses | 7 | merges at once (2026-12-27, sandbox #59): with no rules on the base, `gh pr merge --auto` merged immediately without waiting for CI; rule 5 stays |
| SP-28 | The `rules/branches` API works with read access | 5.12 rule 5 | not decided: choose at the spike | 7 | yes (2026-12-27, sandbox #61): `GET rules/branches/<b>` works with `contents: read` and returns the required check contexts and the `pull_request` rule parameters. Rulesets need a public repo or a paid plan: a free private repo answers 403, and the gate refuses there (rule 5) |
| SP-29 | Rulesets with 0 approvals + required Code Owner review behave as 5.12 Backstops say | 5.12 Backstops | not decided: choose at the spike | 7 | partly (2026-12-27, sandbox #63, #64): with 0 approvals and Code Owner review required, a PR on an owned path merged when its author was the only code owner. A PR by another identity (dante's) on an owned path: the step 7 sandbox check |
| SP-30 | `--auto` and `--match-head-commit` under a merge queue | 5.12 rule 5 | not decided: choose at the spike | 7 | not testable (2026-12-27): a user-owned repo can't create a `merge_queue` rule (422); rev 20: the gate refuses when the base has one |
| SP-31 | A ruleset bypass limited to one merge identity the model never holds | 5.12 Backstops (later) | the gap stays, as stated | later | |
| SP-32 | Stitch: tool names, generation auth with an API key (reported flaky in 2026), PNG download, conditional `--mcp-config` in the action, image links in issue comments | 5.2 UI/UX visual pass | the pass stays off | 8 | yes, partly (2026-12-27, a scratch project): 18 tools (`create_project`, `generate_screen_from_text`, `edit_screens`, `get_screen`, `download_file`, design-system tools, …); the API key works for reads and generation (one mobile screen in 86 s, with a generated design system); `download_file` returns `{image: <base64>}` as text (88 KB for one screen), so the PNG comes from the file's `downloadUrl` with the key header (`{dataString: <base64>}`) in a script. In Actions (sandbox #78, run 52117319939): the `Stitch` step's `--mcp-config` (only with the secret) gave UI/UX the tools, `stitch_fetch.py` saved `design/S-todos.png` (103 KB), and the plan comment's `blob/dante/<n>/…png?raw=true` image renders (200 `image/png`; public repo) |
| SP-33 | Own app: manifest flow with a localhost redirect, OIDC token minting for org apps | 5.8 Own GitHub App | the Claude GitHub App stays | 9 | |
| SP-34 | A skill can find its own files, and `${CLAUDE_PLUGIN_ROOT}` / `$ARGUMENTS` expand in command and skill bodies | 5.2 gh-collab (`redact.py` path), commands | pass the paths in prompts | 1 | yes (2026-12-20): skills get a "Base directory" header; `${CLAUDE_PLUGIN_ROOT}` expands in commands and skills; `$ARGUMENTS` is substituted as raw text (quotes kept), so commands must not paste it into shell |
| SP-35 | An image pasted in a local chat can be written to a file in `attachments/` | 5.7 local intake screenshots | ask for file paths and copy those files | 1 | pending (needs an interactive paste); fallback in use |
| SP-36 | `claude -p --plugin-dir <dir> "/<plugin>:<cmd> …"` runs a plugin command that dispatches a plugin subagent | step 1 verification, 5.9 runner | none: re-plan verification | 1 | yes (2026-12-20) |
| SP-37 | The session can push and use `gh` with checkout `persist-credentials: false` | 5.6 `run` | keep the persisted job token | 3 | yes (2026-12-22, run 51173673542): the action configures its own git auth |
| SP-38 | A push by the in-session App token starts the target's `push` and `pull_request` workflows | 5.4 fix push, 7.1 step 3(c) | none in design: re-plan the fix loop | 3 | yes (2026-12-23, run 51200830832): the sandbox `ci.yml` ran on the App's push (`push` and `pull_request` events) |

## 8. Known gaps

**Stop rule for v0** (user decision, rev 7): the design is not reviewed again before v0. A change to it comes
from a spike result, a failing eval or a real run. A review finding changes the design only if it is in v0
scope (§7 steps 0–4) **and** costly to change once code exists (the contract per 5.11, or security);
anything else is listed here. After dogfooding starts (§5.10), each item that still matters becomes a
dante-ai issue, and it leaves this list when that issue is resolved.

Resolved in step 2 (rev 9): A7 (DEV disputes a QA-authored test as `QA-n: dispute: <reason>`; QA corrects or
keeps it with its reason; QA lists its tests in `qa-report.md` and its return block) and C2 (5.9).
Resolved in step 3(a) (rev 10): C9 (`scripts/test_dante_resolve.py`, `scripts/test_dante_events.py` run in `ci.yml`).
Partly resolved in step 3(b) (rev 11): A8 (a closed-unmerged PR now ends runs instead of acting; the
`-r<n>` branch and stale labels remain).
Resolved in step 5(b) (rev 16): A2, A3 (Context refresh, 5.3; `devops-ci` keeps `dante-setup` in step with
CI setup changes), A10 (Chore pipeline, audit end state, 5.3) and C5 (5.11 Contract checks).
Resolved in step 5(a) (rev 15): F1 (the `merged` job, 5.6; sandbox 2026-12-25: #29/#30 got one "done: merged"
comment with the release line and lost the stage label, a re-run posted nothing, and #31/#32 got the comment
and label cleanup only), and F7 (`SP-15`: the bump works once the `allow:` name is `<owner>/dante-ai/*`, fixed in v0.2.1).

From the 2026-12-20 review (IDs from that review; `E-n` came up while restructuring the doc):

| ID | Gap | When |
|---|---|---|
| A4 | moving `ci/**` proposals into `.github/` starts no run; the copies stay in the repo and are not linted | build (step 3) |
| A5 | auto-merge ignores open `human-check` items | step 7 |
| A6 | follow-ups (deferred items, non-blocking `R-n`/`QA-n`) have no home after the merge | after dogfooding |
| A8 | a PR closed unmerged while its issue is open leaves the issue stuck, with stale labels | build (step 3) |
| A9 | the default branch moving after ready triggers nothing; strict up-to-date blocks armed auto-merge | step 7 |
| A17 | SA never runs for a `chore` (a dependency upgrade across modules, a build-structure change); the orchestrator plans it alone | after dogfooding |
| A18 | `deps` and `audit` read outdated and vulnerable dependencies only where the ecosystem's tool is installed on the runner (the `dante-setup` composite); elsewhere they say "not checked" | after dogfooding |
| A12 | `runs[]` usage can't be written by the run itself; timed-out runs aren't counted | build (step 3) |
| F2 | a build past ~50 min stops at `timeout_minutes` (App token life, `SP-10`) and needs a human comment to continue | after dogfooding (split at the draft PR) |
| F3 | live check a2 (a non-writer comment) has never run: no second account; covered by unit tests only | when a second account exists |
| F4 | resolving a dante-started thread has not been seen in a live run (dante opens threads only for blocking `R-n` left at the review cap); covered by `SP-20` and unit tests | first live run that hits the review cap |
| F5 | change vs reply-only at `in-review` is the model's judgement; a remark misread as a change costs one fix round, a change misread as a remark gets a reply only | evals for Actions mode (D1) |
| F6 | on a PR event the action skips itself when the caller workflow in the PR's merge commit differs from the default branch's (seen right after a caller re-pin); the job stays green and nothing is posted | a check step after the action: no execution log → post "run skipped; comment to retry" (done: rev 22, "Skipped session" in 5.6) |
| F8 | fixed (step 4): a review round writes a `pending` line per thread before DEV; Done (Actions) replies in any thread still `pending`; `reply` is idempotent per event, so the sweep never double-replies | — |
| F9 | mitigated (step 4): every role agent says its hand-back message is the whole return block, never a placeholder (`check_repo.py` `AGENT_RESULT`); a placeholder still stops the run with `retry` | if seen again: the orchestrator reads the subagent's output file |
| A13 | the local → Actions hand-off (what a local run on an issue writes to GitHub; a local approve isn't a GitHub approve) | build (step 3) |
| A14–A16 | release tag before main CI is green (step 5(a): accepted; the release PR's checks ran on its head, 5.6 Release tag job); images in replies; QA `Head:` vs QA's own test commits | build |
| B2–B6, B8 | project lint on artifacts; DCO/commitlint on every commit; squash disallowed; monorepos; comment language | after dogfooding, as targets report them |
| C3, C4 | `GITHUB_TOKEN` tags skip `ci.yml`'s tag check; the marketplace pin points at a tag that exists only after the tag job; the tagged tree may differ from the canary's | step 5(a): C3 by `PIN_VERSION` / `CHANGELOG_VERSION` on every run (5.11); C4 accepted (seconds; the `merged` comment gives the manual command); the tree differs only if the PR was behind the default branch |
| C7–C8, C10 | where SA records dante-ai decisions (the rev tables); `evals.yml` runs on draft pushes; CLAUDE.md "design only" goes stale | build |
| D1 | evals run in local mode only, so Actions routing (routing table, cursor, approve ordering, trust) is covered only by the canary | after step 4 |
| D2 | spike: "blocked by" (issue dependencies) and sub-issues APIs with the App token | step 5 |
