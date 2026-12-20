#!/usr/bin/env python3
"""Deterministic secret and hidden-text redaction for intake text and replies (design 5.2). Stdlib only.

Usage: python3 -I redact.py < in > out
Writes the redacted text to stdout and one line per kind to stderr: `redacted: <kind> x<count>`. Exit 0.
Secrets become `[redacted: <kind>]`; hidden text (HTML comments, zero-width and bidi characters) is removed
and counted as `hidden-text`.
"""
import re
import sys
from collections import Counter

HIDDEN = re.compile(r"<!--.*?-->|[\u200b-\u200d\u2060\ufeff\u202a-\u202e\u2066-\u2069]", re.S)

# Priority order: an earlier pattern claims its span first; later patterns skip overlapping matches.
PATTERNS = [
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S)),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})")),
    ("anthropic-key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("openai-key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}")),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("slack-token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("gitlab-token", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}")),
]
ASSIGN = re.compile(
    r"(?i)\b(?:password|passwd|secret|token|api[_-]?key|access[_-]?key)\b\s*[:=]\s*[\"']?([^\s\"']{8,})")


def redact(text):
    """Return (redacted text, kinds in order of appearance)."""
    hidden = HIDDEN.findall(text)
    text = HIDDEN.sub("", text)
    spans = []  # (start, end, kind)

    def free(s, e):
        return all(e <= a or s >= b for a, b, _ in spans)

    for kind, rx in PATTERNS:
        for m in rx.finditer(text):
            if free(m.start(), m.end()):
                spans.append((m.start(), m.end(), kind))
    for m in ASSIGN.finditer(text):
        s, e = m.span(1)
        if free(s, e):
            spans.append((s, e, "secret-assignment"))

    spans.sort()
    out, pos = [], 0
    for s, e, kind in spans:
        out.append(text[pos:s])
        out.append(f"[redacted: {kind}]")
        pos = e
    out.append(text[pos:])
    return "".join(out), ["hidden-text"] * len(hidden) + [k for _, _, k in spans]


def main():
    text, kinds = redact(sys.stdin.read())
    sys.stdout.write(text)
    for kind, n in Counter(kinds).items():
        print(f"redacted: {kind} x{n}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
