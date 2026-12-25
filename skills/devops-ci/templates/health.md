# Health: <repo name>

<!-- One line: the overall state, from the checks below only (for example "CI runs tests only; 3 outdated
dependencies, 1 major; vulnerabilities not checked: pip-audit not available"). -->
<summary line>

## Checks

<!-- One row per command you ran. Exit code as the command returned it. "not checked: <tool> not available"
rows have no exit code (write "-"). -->

| area | command | exit | result |
|---|---|---|---|
| CI | <command a workflow runs, run locally> | <code> | <passes / fails: why> |
| outdated | <ecosystem command> | <code> | <n outdated: x major, y minor or patch> |
| vulnerable | <audit tool command, or "not checked: <tool> not available"> | <code or -> | <n advisories> |

## Findings

<!-- One F-n per problem, most severe first. Evidence: the command and the lines of its output that show it.
"none" when every check passed. -->

- F-1 (<high | medium | low>): <what> · evidence: `<command>`: <output lines> · suggested issue: "<title>"
