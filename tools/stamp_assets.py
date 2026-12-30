"""Stamp every CSS/JS link in frontend/*.html with a hash of the file's content.

``<link href="css/style.css">`` becomes ``<link href="css/style.css?v=3f9a1c2b">``.
When a file changes, its URL changes, so phones and browsers fetch the new
copy on the next page load instead of reusing a cached old one (which once
left the mobile schedule page wider than the screen after a fix was live).

Usage::

    python tools/stamp_assets.py          # rewrite the HTML files
    python tools/stamp_assets.py --check  # exit 1 if a stamp is out of date

The test suite runs the check, so a deploy cannot go out with stale stamps.
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
ASSET_RE = re.compile(r'(?P<attr>href|src)="(?P<path>(?:css|js)/[^"?#]+\.(?:css|js))(?:\?v=[0-9a-f]*)?"')


def version(path: str) -> str:
    return hashlib.sha256((FRONTEND / path).read_bytes()).hexdigest()[:8]


def stamped(html: str) -> str:
    return ASSET_RE.sub(lambda m: f'{m["attr"]}="{m["path"]}?v={version(m["path"])}"', html)


def stale_pages() -> list[str]:
    """HTML files whose stamps do not match the current assets."""
    pages = {page.name: page.read_text(encoding="utf-8") for page in sorted(FRONTEND.glob("*.html"))}
    return [name for name, html in pages.items() if stamped(html) != html]


def main(argv: list[str]) -> int:
    if "--check" in argv:
        stale = stale_pages()
        if stale:
            print("Out-of-date asset stamps in: " + ", ".join(stale) + ". Run: python tools/stamp_assets.py")
            return 1
        print("Asset stamps are up to date.")
        return 0
    for page in sorted(FRONTEND.glob("*.html")):
        text = page.read_text(encoding="utf-8")
        new = stamped(text)
        if new != text:
            page.write_text(new, encoding="utf-8")
            print(f"stamped {page.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
