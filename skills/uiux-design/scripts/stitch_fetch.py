#!/usr/bin/env python3
"""Save a Stitch screen's screenshot as a PNG (design 5.2 UI/UX visual pass, SP-32).

The Stitch MCP tool `download_file` returns the image as ~100 KB of base64 text, which would land in the model's
context (and past the MCP output cap). This script fetches the file's `downloadUrl` itself, with the key from
STITCH_API_KEY, and writes only the PNG. It never prints the key.

  stitch_fetch.py --file projects/<p>/files/<f> --out <dir>design/<screen-id>.png
Prints: saved <path> <bytes> | Exit 0 saved · 3 over 1 MB (link only, nothing written) · 1 any other failure.
"""
import argparse
import base64
import json
import os
import re
import sys
import urllib.request

MAX_BYTES = 1024 * 1024
PNG = b"\x89PNG\r\n\x1a\n"
URL = "https://stitch.googleapis.com/v1/{name}:download"


def _real_fetch(url, key):
    req = urllib.request.Request(url, headers={"X-Goog-Api-Key": key, "User-Agent": "dante-stitch-fetch"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def fetch_png(name, key, fetch=None):
    """Returns the PNG bytes of Stitch file `name`."""
    if not re.fullmatch(r"projects/\d+/files/[A-Za-z0-9_-]+", name):
        raise ValueError("--file must be projects/<number>/files/<id>")
    body = json.loads((fetch or _real_fetch)(URL.format(name=name), key))
    data = base64.b64decode(body.get("dataString") or "", validate=True)
    if not data.startswith(PNG):
        raise ValueError("the file is not a PNG")
    return data


def check_out(out):
    parts = out.replace("\\", "/").split("/")
    if ".." in parts or len(parts) < 2 or parts[-2] != "design" or not re.fullmatch(r"S-[A-Za-z0-9_-]+\.png", parts[-1]):
        raise ValueError("--out must be <dir>design/S-<name>.png")


def main(argv=None, fetch=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--file", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    key = os.environ.get("STITCH_API_KEY", "")
    try:
        check_out(a.out)
        if not key:
            raise ValueError("STITCH_API_KEY is not set")
        data = fetch_png(a.file, key, fetch)
    except Exception as e:  # noqa: BLE001 - one line, never the key or the response body
        msg = str(e) if isinstance(e, ValueError) else type(e).__name__
        print(f"stitch_fetch: {msg.replace(key, '[key]') if key else msg}", file=sys.stderr)
        return 1
    if len(data) > MAX_BYTES:
        print(f"stitch_fetch: {len(data)} bytes, over 1 MB: link only", file=sys.stderr)
        return 3
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "wb") as f:
        f.write(data)
    print("saved", a.out, len(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
