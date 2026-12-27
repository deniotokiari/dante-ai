---
name: uiux-design
description: dante UI/UX design (design.md). Use only inside a dante run, when the dante UI/UX subagent is dispatched.
---

# uiux-design

Write `<dir>design.md` from `templates/design.md` (this skill's directory). Then, only when the prompt says
`stitch: on`, the optional **visual pass** (below).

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

## Visual pass (optional; design 5.2, step 8)

Runs only when the prompt says `stitch: on`, the design has GUI screens (not CLI output or bot messages), and
the `mcp__stitch__*` tools are available. Otherwise do nothing and say in `summary`: `stitch skipped: <reason>`
(`off`, `no GUI screens`, `no Stitch tools`). It never asks and never blocks: any Stitch error, timeout, quota or
auth failure stops the pass, keeps `design.md` as it is, and the summary says `stitch skipped: <error, short>`.

`design.md` wins over any image; an image is never the only place a requirement lives. What goes to Stitch
(Google): `design.md` content and tokens, never intake attachments or secrets.

1. **Project:** read `<dir>design/stitch.md` if it exists and reuse its project; else `create_project` with
   title `dante <id>`.
2. **One screen per GUI screen ID**, at most 10, default state: `generate_screen_from_text` with `projectId`, the
   device type `project.md` implies (else `MOBILE` for an app, `DESKTOP` for a web page), and a prompt built
   from that screen's wireframe, components, final copy and the project's colors/type tokens ("use no colors
   other than: …" when `project.md` lists them). Reuse the design system the first screen created
   (`designSystem`) for the rest. It can take minutes: never retry a call; on a timeout, `get_screen` every 30 s
   up to 10 times.
3. **PNG:** for each screen, `python3 -I <this skill's directory>/scripts/stitch_fetch.py --file
   <screenshot.name> --out <dir>design/<screen-id>.png` (never `download_file`: it returns the image as text).
   Exit 3 → no PNG; link the Stitch screen only.
4. **Check:** view each PNG (Read) against its `design.md` screen. A material deviation (missing element,
   wrong copy, an extra action) → one `edit_screens` with the correction and fetch again; still off → note it.
5. Write `<dir>design/stitch.md`: the project (`projects/<n>`), a table `screen ID | Stitch screen | PNG |
   deviations`, and the line "Stitch HTML is not committed and is not a starting point for code."
   Add `design/stitch.md` and each PNG to `artifacts`.

