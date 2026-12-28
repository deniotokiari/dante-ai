#!/usr/bin/env python3
"""Deterministic secret and hidden-text redaction for intake text and replies (design 5.2). Stdlib only.

Usage: python3 -I redact.py < in > out
Writes the redacted text to stdout and one line per kind to stderr: `redacted: <kind> x<count>`. Exit 0.
Secrets become `[redacted: <kind>]`; hidden text (HTML comments and Unicode format characters: zero-width,
bidi, tag characters) is removed
and counted as `hidden-text`.
"""
import re
import sys
import unicodedata
from collections import Counter

# An unclosed `<!--` that starts a line (after list or quote marks) hides everything to the end on GitHub; mid-line it
# is shown as it is, so it stays.
LINE_START = re.compile(r"(?:^|\n)[ \t>*+\-0-9.)]*\Z")
# Every Unicode format character (category Cf): zero-width, bidi controls, soft hyphen, invisible math operators,
# tag characters U+E0000-E007F (used to smuggle hidden ASCII), BOM.

# Priority order: an earlier pattern claims its span first; later patterns skip overlapping matches.
# A pattern with groups redacts only the first group that matched (the secret part).
PATTERNS = [
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----.*?-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----", re.S)),
    # A pasted key with no END line: up to the first blank line or the end of the text.
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----(?:(?!-----END ).)*?(?=\n[ \t]*\n|\Z)", re.S)),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})")),
    ("anthropic-key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("openai-key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}")),
    ("stripe-key", re.compile(r"\b[sr]k_(?:live|test)_[A-Za-z0-9]{16,}")),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("slack-token", re.compile(r"\b(?:xox[abposr]|xapp)-[A-Za-z0-9-]{10,}")),
    ("slack-webhook", re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/_-]+")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("gitlab-token", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}")),
    ("npm-token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
    ("jwt", re.compile(r"\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,}")),
    ("url-password", re.compile(r"(?<=://)[^/\s:@]+:([^/\s@]+)(?=@)")),
    ("bearer-token", re.compile(r"(?i)\bbearer[ \t]+([A-Za-z0-9._~+/=-]{16,})")),
    ("bearer-token", re.compile(r"(?i)\bauthorization[\"']?[ \t]*[:=][ \t]*[\"']?(?:basic|token)[ \t]+([A-Za-z0-9._~+/=-]{8,})")),
    # A short password (4-7 characters) only when it holds a digit or a symbol: "password: none" stays.
    ("secret-assignment", re.compile(
        r"(?i)\b(?:password|passwd|pwd)[\"']?\s*[:=]\s*[\"']?((?=[^\s\"']*[0-9!@#$%^&*])[^\s\"']{4,7})(?=[\s\"']|\Z)")),
    ("secret-assignment", re.compile(
        r"(?i)\b[\w-]{0,40}?(?:password|passwd|pwd|secret|token|api[_ -]?key|access[_-]?key|private[_-]?key)[\w-]{0,40}"
        r"[\"']?\s*[:=]\s*(?:\"([^\"\n]{8,})\"|'([^'\n]{8,})'|(?!\[redacted)([^\s\"']{8,}))")),
]


def _strip_comments(text):
    """Remove HTML comments, linear in the text's length; return (text, count)."""
    out, pos, n = [], 0, 0
    while True:
        s = text.find("<!--", pos)
        if s < 0:
            break
        e = text.find("-->", s + 4)
        if e < 0:  # no close after this point: cut at the first `<!--` that starts a line
            while s >= 0:
                if LINE_START.search(text[text.rfind("\n", 0, s) + 1:s]):
                    out.append(text[pos:s])
                    return "".join(out), n + 1
                nl = text.find("\n", s)  # a later one on this line is mid-line too
                s = text.find("<!--", nl) if nl >= 0 else -1
            break
        out.append(text[pos:s])
        pos, n = e + 3, n + 1
    out.append(text[pos:])
    return "".join(out), n


def strip_hidden(text):
    """Remove HTML comments and format characters; return (text, count)."""
    text, n = _strip_comments(text)
    kept = [c for c in text if unicodedata.category(c) != "Cf"]
    return "".join(kept), n + len(text) - len(kept)


def redact(text):
    """Return (redacted text, kinds in order of appearance)."""
    text, hidden = strip_hidden(text)
    spans = []  # (start, end, kind)

    def free(s, e):
        return all(e <= a or s >= b for a, b, _ in spans)

    for kind, rx in PATTERNS:
        for m in rx.finditer(text):
            g = next((i for i in range(1, (rx.groups or 0) + 1) if m.group(i) is not None), 0)
            s, e = m.span(g)
            if free(s, e):
                spans.append((s, e, kind))

    spans.sort()
    out, pos = [], 0
    for s, e, kind in spans:
        out.append(text[pos:s])
        out.append(f"[redacted: {kind}]")
        pos = e
    out.append(text[pos:])
    return "".join(out), ["hidden-text"] * hidden + [k for _, _, k in spans]


def summary(kinds):
    """["<kind> x<count>", ...]: what plan.md lists."""
    return [f"{kind} x{n}" for kind, n in Counter(kinds).items()]


def main():
    text, kinds = redact(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
    sys.stdout.buffer.write(text.encode("utf-8"))
    for line in summary(kinds):
        print(f"redacted: {line}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
