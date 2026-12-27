#!/usr/bin/env bash
# dante eval runner (design 5.9). Replays each case as fresh `claude -p` sessions on a copy of its fixture,
# then runs the case's mechanical checks on the run's branch. Uses model credits; not run in ci.yml.
#
# Usage: bash evals/run.sh [--keep] [<case> ...]      (default: every case in evals/cases/)
#   --keep                 keep each case's temp repo (its path is printed)
#   DANTE_EVAL_CASES_DIR   read cases from this directory instead of evals/cases/
#   DANTE_EVAL_MODEL       the model every step and the judge run on (default: sonnet, as in CI; a local default such
#                          as Opus would spend the usage limit several times faster and test a different model)
#   DANTE_EVAL_JUDGE=1     also run the advisory judge (evals/judge.md) on each case with a run id; its results go to
#                          the report's "Judge (advisory)" section and never change an outcome or the exit code
#
# Per case it prints one of: PASS <case> | FAIL <case>: <check> (one line per failed check) | BUDGET <case>: step <n>
#   | ERROR <case>: step <n>: <message> (the session itself failed; counts as a failure)
#   | LIMIT <case>: step <n>: <message> (the account's usage limit was hit; the remaining cases are skipped, since
#     they would hit it too, and listed as SKIPPED)
# Report: evals/reports/<UTC stamp>/report.md, with each step's JSON output next to it.
# Exit: 0 all PASS · 1 any FAIL or ERROR · 3 no FAIL but some BUDGET · 4 no FAIL but a LIMIT (re-run after the reset).
set -euo pipefail
# Evals test local mode: the orchestrator and gh_ops switch to Actions mode on GITHUB_ACTIONS=true (a CI runner).
unset GITHUB_ACTIONS
# Role subagents run in the foreground, as in dante-run.yml: then each step's JSON is the whole session (its cost
# and turns include the roles), not only the last result after a background notification.
export CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1
MODEL="${DANTE_EVAL_MODEL:-sonnet}"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CASES_DIR="${DANTE_EVAL_CASES_DIR:-$ROOT/evals/cases}"
KEEP=0
if [ "${1:-}" = "--keep" ]; then KEEP=1; shift; fi

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
REPORT_DIR="$ROOT/evals/reports/$STAMP"
mkdir -p "$REPORT_DIR"
REPORT="$REPORT_DIR/report.md"
printf '# dante eval report %s (model %s)\n\n| case | outcome | detail |\n|---|---|---|\n' "$STAMP" "$MODEL" > "$REPORT"

# --- case parsing -------------------------------------------------------------------------------
frontmatter() {  # frontmatter <file> <key>
  awk -v k="$2" 'NR==1 && $0!="---" {exit} NR>1 && $0=="---" {exit}
                 NR>1 { if (index($0, k":")==1) { sub("^"k":[ \t]*", ""); print; exit } }' "$1"
}
block() {  # block <file> <info string>: the body of the first fenced block with that info string
  awk -v b="$2" '$0=="```"b {on=1; next} on && $0=="```" {exit} on {print}' "$1"
}

# --- helpers for setup and checks (sourced in every setup/check shell) ---------------------------
HELPERS="$(mktemp "${TMPDIR:-/tmp}/dante-eval-helpers.XXXX")"
cat > "$HELPERS" <<'EOF'
field() {  # value of a status.md front-matter key
  awk -v k="$1" 'NR==1 && $0!="---" {exit} NR>1 && $0=="---" {exit}
                 NR>1 { if (index($0, k":")==1) { sub("^"k":[ \t]*", ""); print; exit } }' "$DIR/status.md"
}
art() { cat "$DIR/$1"; }
role_files() {  # files changed by commits whose subject starts with "dante(<id>): <role>"
  git log --format='%H%x09%s' "$BR" | awk -F'\t' -v p="dante($ID): $1" 'index($2, p)==1 {print $1}' |
    while read -r h; do git show --name-only --format= "$h"; done | sed '/^$/d' | sort -u
}
only_under() {  # only_under <role> <prefix>: the role has commits, and all their files start with <prefix>
  local files; files="$(role_files "$1")"
  [ -n "$files" ] || { echo "no commits for role $1" >&2; return 1; }
  ! printf '%s\n' "$files" | grep -v "^$2" >&2
}
EOF

# --- one case -----------------------------------------------------------------------------------
FAILS=0; BUDGETS=0; LIMITED=0
run_case() {
  local file="$1" name; name="$(basename "$file" .md)"
  local fixture max_turns; fixture="$(frontmatter "$file" fixture)"; max_turns="$(frontmatter "$file" max_turns)"
  local out="$REPORT_DIR/$name"; mkdir -p "$out"
  local repo; repo="$(mktemp -d "${TMPDIR:-/tmp}/dante-eval-$name.XXXX")"

  cp -R "$ROOT/evals/fixtures/$fixture/." "$repo"
  # Stored-renamed config (design §8 C2): CLAUDE.md.fixture -> CLAUDE.md, .claude.fixture/ -> .claude/
  find "$repo" -depth -name '*.fixture' | while read -r p; do mv "$p" "${p%.fixture}"; done
  git -C "$repo" init -q -b main
  git -C "$repo" config user.name fixture
  git -C "$repo" config user.email fixture@example.invalid
  git -C "$repo" add -A && git -C "$repo" commit -qm init

  local setup; setup="$(block "$file" setup)"
  if [ -n "$setup" ]; then
    (cd "$repo" && ID="" BR="" DIR="" REPO="$repo" bash -c "set -euo pipefail; source '$HELPERS'; $setup") \
      > "$out/setup.log" 2>&1 || { echo "FAIL $name: setup"; echo "| $name | FAIL | setup (see $name/setup.log) |" >> "$REPORT"; FAILS=$((FAILS+1)); return; }
  fi

  local id="" n=0 step before after new
  # A case whose setup made exactly one dante/* branch runs on that id.
  before="$(git -C "$repo" for-each-ref --format='%(refname:short)' 'refs/heads/dante/')"
  if [ "$(printf '%s' "$before" | grep -c .)" = 1 ]; then id="${before#dante/}"; fi

  while IFS= read -r step; do
    [ -n "${step// }" ] || continue
    n=$((n+1))
    step="${step//\{id\}/$id}"
    before="$(git -C "$repo" for-each-ref --format='%(refname:short)' 'refs/heads/dante/')"
    (cd "$repo" && claude -p --plugin-dir "$ROOT" --model "$MODEL" --permission-mode bypassPermissions --strict-mcp-config \
       --max-turns "$max_turns" --output-format json "$step" </dev/null) > "$out/step-$n.json" 2> "$out/step-$n.err" || true
    if grep -q '"subtype":"error_max_turns"' "$out/step-$n.json"; then
      echo "BUDGET $name: step $n"; echo "| $name | BUDGET | step $n hit --max-turns $max_turns |" >> "$REPORT"
      BUDGETS=$((BUDGETS+1)); return
    fi
    if grep -q '"is_error":true' "$out/step-$n.json" || [ ! -s "$out/step-$n.json" ]; then
      local why; why="$(python3 -I -c 'import json,sys
try: print(json.load(open(sys.argv[1])).get("result","")[:120].replace("|","/"))
except Exception: print("no JSON output")' "$out/step-$n.json" | head -1)"
      # A usage or rate limit is the account's state, not dante's behavior: stop the run (design 5.9).
      if printf '%s' "$why" | grep -qiE "hit your .*limit|usage limit|rate limit"; then
        echo "LIMIT $name: step $n: $why"; echo "| $name | LIMIT | step $n: $why |" >> "$REPORT"
        LIMITED=1; return
      fi
      echo "ERROR $name: step $n: $why"; echo "| $name | ERROR | step $n: $why |" >> "$REPORT"
      FAILS=$((FAILS+1)); return
    fi
    if [ -z "$id" ]; then
      after="$(git -C "$repo" for-each-ref --format='%(refname:short)' 'refs/heads/dante/')"
      new="$(comm -13 <(printf '%s\n' "$before" | sort) <(printf '%s\n' "$after" | sort) | sed '/^$/d')"
      case "$(printf '%s' "$new" | grep -c .)" in
        0) ;;
        1) id="${new#dante/}" ;;
        *) echo "FAIL $name: ambiguous id"; echo "| $name | FAIL | ambiguous id after step $n: $new |" >> "$REPORT"; FAILS=$((FAILS+1)); return ;;
      esac
    fi
  done < <(block "$file" steps)

  if [ -z "$id" ]; then
    echo "FAIL $name: no run id"; echo "| $name | FAIL | no dante/* branch was created |" >> "$REPORT"; FAILS=$((FAILS+1)); return
  fi
  git -C "$repo" checkout -q "dante/$id" 2>/dev/null || true

  local failed=() check cname cmd
  while IFS= read -r check; do
    [ -n "${check// }" ] || continue
    cname="${check%% :: *}"; cmd="${check#* :: }"
    if ! (cd "$repo" && REPO="$repo" ID="$id" BR="dante/$id" DIR="docs/dante/$id" \
          bash -c "set -o pipefail; source '$HELPERS'; $cmd") >> "$out/checks.log" 2>&1; then
      failed+=("$cname"); echo "-- failed: $cname" >> "$out/checks.log"
    fi
  done < <(block "$file" checks)

  if [ "${DANTE_EVAL_JUDGE:-0}" = 1 ]; then judge_case "$file" "$name" "$repo" "$id" "$out"; fi

  local spent; spent="$(case_cost "$out")"
  if [ ${#failed[@]} -eq 0 ]; then
    echo "PASS $name ($spent)"; echo "| $name | PASS | id \`$id\` · $spent |" >> "$REPORT"
  else
    for c in "${failed[@]}"; do echo "FAIL $name: $c"; done
    echo "| $name | FAIL | $(IFS=';'; echo "${failed[*]}") · $spent |" >> "$REPORT"; FAILS=$((FAILS+1))
  fi
  if [ $KEEP = 1 ]; then echo "  kept: $repo"; else rm -rf "$repo"; fi
}

# --- what a case spent: list-price cost and turns of its steps (the usage limit scales with them) -----------
case_cost() {  # case_cost <out dir>
  python3 -I - "$1" <<'PY'
import glob, json, sys
cost = turns = 0
for f in glob.glob(sys.argv[1] + "/step-*.json"):
    try:
        j = json.load(open(f))
    except ValueError:
        continue
    cost += j.get("total_cost_usd") or 0
    turns += j.get("num_turns") or 0
print(f"${cost:.2f}, {turns} turns")
PY
}

# --- the advisory judge (design 5.9) -------------------------------------------------------------
judge_case() {  # judge_case <case file> <name> <repo> <id> <out>
  local file="$1" name="$2" repo="$3" id="$4" out="$5" empty row
  python3 -I "$ROOT/scripts/evals_judge.py" prompt --case "$file" --repo "$repo" --dir "docs/dante/$id" \
    --steps-dir "$out" > "$out/judge-prompt.md" 2> "$out/judge.err" || true
  empty="$(mktemp -d "${TMPDIR:-/tmp}/dante-judge.XXXX")"
  (cd "$empty" && claude -p --model "$MODEL" --tools "" --max-turns 3 < "$out/judge-prompt.md") > "$out/judge.md" 2>> "$out/judge.err" || true
  rm -rf "$empty"
  row="$(python3 -I "$ROOT/scripts/evals_judge.py" parse --in "$out/judge.md" --case "$name" 2>/dev/null |
         python3 -I -c 'import json,sys; print(json.load(sys.stdin)["row"])' 2>/dev/null)" || true
  echo "${row:-| $name | no answer | - |}" >> "$REPORT_DIR/judge.rows"
}

# --- main ---------------------------------------------------------------------------------------
cases=()
if [ $# -gt 0 ]; then for c in "$@"; do cases+=("$CASES_DIR/$c.md"); done
else for c in "$CASES_DIR"/*.md; do cases+=("$c"); done; fi
for c in "${cases[@]}"; do
  [ -f "$c" ] || { echo "FAIL $(basename "$c" .md): no such case"; FAILS=$((FAILS+1)); continue; }
  if [ $LIMITED = 1 ]; then
    echo "SKIPPED $(basename "$c" .md): usage limit"; echo "| $(basename "$c" .md) | SKIPPED | usage limit hit earlier |" >> "$REPORT"
    continue
  fi
  run_case "$c"
done
rm -f "$HELPERS"
if [ -s "$REPORT_DIR/judge.rows" ]; then
  printf '\n## Judge (advisory)\n\n| case | yes / applicable | no |\n|---|---|---|\n' >> "$REPORT"
  cat "$REPORT_DIR/judge.rows" >> "$REPORT"
fi
echo "report: $REPORT"
if [ $FAILS -gt 0 ]; then exit 1; elif [ $LIMITED = 1 ]; then exit 4; elif [ $BUDGETS -gt 0 ]; then exit 3; else exit 0; fi
