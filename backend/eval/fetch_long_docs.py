"""Download the long reference documents listed in eval/long_docs/manifest.json.

The files are public and large, so they are not committed (eval/long_docs/files/ is git-ignored). Each
file is checked against the sha256 in the manifest, so everyone evaluates against the same bytes. While a
sha256 is still null, the script prints the hash of what it downloaded so it can be pinned.

    python eval/fetch_long_docs.py
"""
from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "long_docs"
MAX_BYTES = 8_000_000  # a reference text, not an archive: refuse anything bigger


def fetch(url: str) -> bytes:
    if not url.startswith("https://"):
        raise ValueError(f"refusing non-https url: {url}")
    with urllib.request.urlopen(url, timeout=60) as resp:  # noqa: S310 - https only, checked above
        data = resp.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f"{url} is larger than {MAX_BYTES:,} bytes")
    return data


def main() -> int:
    files = ROOT / "files"
    files.mkdir(exist_ok=True)
    status = 0
    for entry in json.loads((ROOT / "manifest.json").read_text()):
        target = files / entry["file"]
        data = target.read_bytes() if target.exists() else fetch(entry["url"])
        digest = hashlib.sha256(data).hexdigest()
        if entry["sha256"] and digest != entry["sha256"]:
            print(f"MISMATCH {entry['file']}: expected {entry['sha256']}, got {digest}", file=sys.stderr)
            status = 1
            continue
        target.write_bytes(data)
        pinned = "pinned" if entry["sha256"] else f"not pinned yet, sha256 {digest}"
        print(f"ok {entry['file']}  {len(data):,} bytes  {pinned}")
    return status


if __name__ == "__main__":
    sys.exit(main())
