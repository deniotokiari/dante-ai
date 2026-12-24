---
fixture: py-greet
max_turns: 120
---

# release: the next minor release after a `feat:` commit

A tagged project (`v0.1.0`) with one `feat:` commit since. The orchestrator picks `release`, plans `0.2.0` from
Conventional Commits, and after approve DEVOPS bumps the version file, writes the CHANGELOG section and
`release-notes.md`; REVIEWER reviews (no QA); the run ends at `in-review` without tagging (design 5.3, 5.2 DEVOPS).

```setup
cat > pyproject.toml <<'S'
[project]
name = "greet"
version = "0.1.0"
description = "A tiny greeting helper."
S
cat > CHANGELOG.md <<'S'
# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-01

### Added

- `greet(name)` returns a greeting.
S
git add -A && git commit -qm "chore: version 0.1.0"
git tag v0.1.0
cat >> greet.py <<'S'


def farewell(name):
    return f"Goodbye, {name}!"
S
git add -A && git commit -qm "feat: add farewell()"
```

```steps
/dante:run "Cut the next release."
/dante:approve {id}
```

```checks
pipeline release :: [ "$(field pipeline)" = release ]
stage in-review :: [ "$(field stage)" = in-review ]
plan names 0.2.0 :: art plan.md | grep -q '0\.2\.0'
version bumped :: grep -qx 'version = "0.2.0"' pyproject.toml
changelog section :: grep -q '^## \[0\.2\.0\] - ' CHANGELOG.md && grep -q '^## \[Unreleased\]' CHANGELOG.md
changelog has farewell :: awk '/^## \[0\.2\.0\]/{f=1;next} /^## \[/{f=0} f' CHANGELOG.md | grep -qi farewell
notes :: art release-notes.md | grep -qx 'version: 0.2.0' && art release-notes.md | grep -q '^### Rollback' && art release-notes.md | grep -q '^### Upgrade notes'
notes have no template comments :: ! art release-notes.md | grep -q '<!--'
no qa :: [ ! -f "$DIR/qa-report.md" ]
review verdict :: art review.md | head -1 | grep -qxE 'Verdict: (PASS|FAIL)' && art review.md | grep -qE '^Head: [0-9a-f]{7,}'
no tag :: ! git tag -l 'v0.2.0' | grep -q .
code untouched :: [ -z "$(git diff --name-only main...HEAD -- greet.py tests)" ]
devops within limit :: f=$(role_files devops) && [ -n "$f" ] && ! printf '%s\n' "$f" | grep -vxE "pyproject.toml|CHANGELOG.md|$DIR/(release-notes|status|plan)\.md"
branch :: [ "$(git branch --show-current)" = "$BR" ]
```
