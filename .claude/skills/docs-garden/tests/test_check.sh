#!/usr/bin/env bash
# Builds a throwaway git repo with one planted problem per check, runs check_docs.py on it,
# and asserts every finding appears (and the healthy docs produce none).
# Usage: bash tests/test_check.sh
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
script="$here/../scripts/check_docs.py"
repo="$(mktemp -d)"
trap 'rm -rf "$repo"' EXIT

cd "$repo"
git init -q
git config user.email t@t
git config user.name t

mkdir -p docs/old docs/dante/7 src lib
commit() { GIT_COMMITTER_DATE="$1T12:00:00" GIT_AUTHOR_DATE="$1T12:00:00" git commit -qm "$2"; }

# Healthy active doc, linked from CLAUDE.md, code unchanged since its date.
cat > docs/good.md <<'EOF'
---
status: active
owner_area: [lib/]
updated: 2026-12-10
---
# Good
EOF
echo "x" > lib/a.py
# Active doc whose owner_area gets a later commit -> STALE.
cat > docs/stale.md <<'EOF'
---
status: active
owner_area: [src/]
updated: 2026-12-01
---
# Stale
EOF
echo "v1" > src/main.py
# Frozen doc edited later -> FROZEN_EDITED.
cat > docs/frozen.md <<'EOF'
---
status: frozen
updated: 2026-12-01
---
# Frozen
EOF
# No header -> NO_HEADER.
echo "# Naked" > docs/naked.md
# Bad status -> BAD_STATUS.
printf -- '---\nstatus: wip\nupdated: 2026-12-01\n---\n' > docs/badstatus.md
# Superseded pointing to a missing file -> BROKEN_SUPERSEDED.
printf -- '---\nstatus: superseded\nsuperseded_by: docs/gone.md\nupdated: 2026-12-01\n---\n' > docs/old/replaced.md
# Superseded without pointer -> BROKEN_SUPERSEDED.
printf -- '---\nstatus: superseded\nupdated: 2026-12-01\n---\n' > docs/old/nopointer.md
# Active doc with no owner_area -> NO_OWNER_AREA. Also unlinked -> UNLINKED.
printf -- '---\nstatus: active\nupdated: 2026-12-01\n---\n' > docs/orphan.md
# owner_area path that does not exist -> MISSING_OWNER_PATH (not stale: nothing to compare).
printf -- '---\nstatus: active\nowner_area: [ghost/]\nupdated: 2026-12-01\n---\n' > docs/ghost.md
# Run artifacts are out of scope even without headers.
echo "# run" > docs/dante/7/plan.md
# Stray md outside docs/ and outside known source paths -> STRAY.
echo "# notes" > NOTES.md

cat > CLAUDE.md <<'EOF'
See docs/good.md, docs/stale.md, docs/frozen.md, docs/naked.md, docs/badstatus.md,
docs/old/replaced.md, docs/old/nopointer.md and docs/ghost.md.
EOF
git add -A && commit 2026-12-01 init

echo "v2" > src/main.py
echo "edit" >> docs/frozen.md
git add -A && commit 2026-12-15 later

# Uncommitted change in an owner_area -> also counts (dated today).
out="$(python3 -I "$script" --root "$repo" || true)"
echo "$out"

fail=0
expect() { grep -qE "$1" <<<"$out" || { echo "MISSING: $1"; fail=1; }; }
reject() { ! grep -qE "$1" <<<"$out" || { echo "UNEXPECTED: $1"; fail=1; }; }

expect '^STALE +docs/stale\.md'
expect '^FROZEN_EDITED +docs/frozen\.md'
expect '^NO_HEADER +docs/naked\.md'
expect '^BAD_STATUS +docs/badstatus\.md'
expect '^BROKEN_SUPERSEDED +docs/old/replaced\.md'
expect '^BROKEN_SUPERSEDED +docs/old/nopointer\.md'
expect '^NO_OWNER_AREA +docs/orphan\.md'
expect '^UNLINKED +docs/orphan\.md'
expect '^NOTE_MISSING_OWNER_PATH +docs/ghost\.md'
expect '^STRAY +NOTES\.md'
reject 'docs/good\.md'
reject 'docs/dante/'
reject '^STALE +docs/ghost\.md'

# Exit code: 1 when findings exist, 0 on a clean tree.
python3 -I "$script" --root "$repo" >/dev/null && { echo "expected exit 1"; fail=1; } || true

clean="$(mktemp -d)"; trap 'rm -rf "$repo" "$clean"' EXIT
cd "$clean" && git init -q && mkdir docs
printf -- '---\nstatus: frozen\nupdated: 2026-12-01\n---\n' > docs/a.md
printf -- '---\nstatus: active\nowner_area: [not-built/]\nupdated: 2026-12-01\n---\n' > docs/b.md
echo "docs/a.md docs/b.md" > CLAUDE.md
python3 -I "$script" --root "$clean" >/dev/null || { echo "expected exit 0 on clean repo (NOTE_ lines must not fail)"; fail=1; }

# --informational KIND demotes that kind to NOTE_<KIND> (CI runs with --informational STALE).
out="$(python3 -I "$script" --root "$repo" --informational STALE || true)"
expect '^NOTE_STALE +docs/stale\.md'
reject '^STALE '
expect '^FROZEN_EDITED +docs/frozen\.md'

staleonly="$(mktemp -d)"; trap 'rm -rf "$repo" "$clean" "$staleonly"' EXIT
cd "$staleonly" && git init -q && git config user.email t@t && git config user.name t && mkdir docs src
printf -- '---\nstatus: active\nowner_area: [src/]\nupdated: 2026-12-01\n---\n' > docs/s.md
echo "docs/s.md" > CLAUDE.md; echo v1 > src/m.py
git add -A && commit 2026-12-01 init
echo v2 > src/m.py && git add -A && commit 2026-12-15 later
python3 -I "$script" --root "$staleonly" >/dev/null && { echo "expected exit 1 with STALE as a failure"; fail=1; } || true
python3 -I "$script" --root "$staleonly" --informational STALE >/dev/null || { echo "expected exit 0 with --informational STALE"; fail=1; }

[ $fail -eq 0 ] && echo "PASS" || { echo "FAIL"; exit 1; }
