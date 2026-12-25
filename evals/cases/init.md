---
fixture: py-ci
max_turns: 80
---

# init: install, re-run with the same pin, re-run with a new pin (offline)

`/dante:init` on a repo with no GitHub remote (offline mode): it writes the caller, the setup composite copied
from CI, the Dependabot entry and the CLAUDE.md block, and commits on `dante/init`. The same pin again changes
nothing; a new pin changes one line (design §7 step 3(d) "changes nothing but the pin").

```steps
/dante:init --sha 0123456789abcdef0123456789abcdef01234567
/dante:init --sha 0123456789abcdef0123456789abcdef01234567
/dante:init --sha 89abcdef0123456789abcdef0123456789abcdef
```

```checks
caller pinned :: grep -qxE '    uses: deniotokiari/dante-ai/\.github/workflows/dante-run\.yml@89abcdef0123456789abcdef0123456789abcdef # pre-v[0-9]+\.[0-9]+\.[0-9]+' .github/workflows/dante.yml && ! grep -q __DANTE .github/workflows/dante.yml && grep -qxE '      caller_version: 1' .github/workflows/dante.yml
install then pin commit :: [ "$(git rev-list --count main..dante/init)" = 2 ]
second pin changes one line :: [ "$(git diff --numstat HEAD~1 HEAD)" = "$(printf '1\t1\t.github/workflows/dante.yml')" ]
only install files :: ! git diff --name-only main..dante/init | grep -vxE '\.github/workflows/dante\.yml|\.github/actions/dante-setup/action\.yml|\.github/dependabot\.yml|CLAUDE\.md'
setup composite :: f=.github/actions/dante-setup/action.yml && grep -qE 'using: *composite' $f && grep -q 'actions/setup-python' $f && grep -qE "python-version: *['\"]?3\.12['\"]?" $f && grep -q 'pip install -r requirements.txt' $f
setup skips tests and matrix :: f=.github/actions/dante-setup/action.yml && ! grep -q 'matrix\.' $f && ! grep -q 'unittest' $f && grep -iE '#.*TODO' $f | grep -qi redis
dependabot entry :: f=.github/dependabot.yml && grep -qE "dependency-name: *[\"']?deniotokiari/dante-ai/\\*" $f && grep -q 'version-update:semver-major' $f && grep -qE 'package-ecosystem: *github-actions' $f
claude-md block :: [ "$(grep -c '<!-- dante:begin -->' CLAUDE.md)" = 1 ] && [ "$(grep -c '<!-- dante:end -->' CLAUDE.md)" = 1 ] && grep -qx 'artifacts_dir: docs/dante' CLAUDE.md && grep -q 'dante run records' CLAUDE.md
main untouched :: [ "$(git rev-list --count main)" = 1 ]
fixture tests :: python3 -m unittest -q
```
