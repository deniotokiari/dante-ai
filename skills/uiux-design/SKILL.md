---
name: uiux-design
description: dante UI/UX design (design.md). Use only inside a dante run, when the dante UI/UX subagent is dispatched.
---

# uiux-design

Write `<dir>design.md` from `templates/design.md` (this skill's directory). Text only in this build; the Stitch
visual pass is not built (design step 8): never mention or attempt it.

## Steps

1. Read `requirements.md` (`AC-n`), `intake.md` and `project.md` (`UI` section). Use intake screenshots in
   `<dir>attachments/` if any.
2. **Inventory** the existing components, styles or output conventions in the code, with their paths. Reuse
   before inventing; a new component needs a reason.
3. For each screen (a GUI screen, a CLI command and its output, or a bot message) write: an ID `S-<name>`,
   the `AC-n` it serves, a text wireframe (for CLI: the exact output lines), a **state table** (empty, loading
   if any, error, success, long or partial content), and the components reused (with paths) or new (with a reason).
4. **Copy:** final text for every label, message and error, never placeholders.
5. **Accessibility notes:** labels, focus order and keyboard access (GUI); for CLI: errors on stderr, a
   non-zero exit code, no meaning by color alone, output that screen readers and pipes can parse.
6. A static HTML mock (`mock.html`, one self-contained file, no scripts) only when the intake asks for one.

## Rules

- `requirements.md` is BA's: never edit it. A missing behavior is a question `to: ba`.
- Only applicable screens; a screen that serves no `AC-n` is out of scope.

## Checklist (applicable items produce output; the rest on one `N/A: …` line)

Design-system first · all states designed · usability heuristics (status visible, consistency, error
prevention, recognition over recall, errors say what happened and what to do next) · accessibility (WCAG 2.2
AA basics for GUI) · final copy · responsive only if `project.md` says multi-device.
