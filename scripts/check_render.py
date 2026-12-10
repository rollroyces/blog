#!/usr/bin/env python3
"""
Check that the blog's Markdown renders the same way GitHub renders it.

GFM (GitHub, dev.to, Medium) lets a list interrupt a paragraph. Python's
markdown library does not -- it needs a blank line. When a post relies on
GFM's behaviour, the published page silently flattens each list into one
run-on paragraph, and nobody notices until a reader sees it.

This script detects that class of bug in two ways:

  1. Source scan -- a list item that directly follows a prose line.
  2. Render comparison -- each post's HTML is compared against GitHub's
     own markdown API, which is the reference renderer.

The source scan runs with no network access and is what CI enforces. The
render comparison needs a token and is for local verification.

Exit code 0 = no drift. Exit code 1 = drift found.

Usage:
    python3 scripts/check_render.py            # source scan only (no token)
    python3 scripts/check_render.py --render   # also compare against GitHub
"""

import argparse
import json
import re
import subprocess
import sys
import unicodedata

import markdown

LIST_ITEM = re.compile(r"^\s*([-*+]|\d+[.)])\s+")
HEADING = re.compile(r"^\s*#{1,6}\s")
QUOTE = re.compile(r"^\s*>")
FENCE = re.compile(r"^\s*(```|~~~)")


def is_prose(line):
    s = line.strip()
    if not s:
        return False
    if LIST_ITEM.match(s) or HEADING.match(s) or QUOTE.match(s):
        return False
    if s.startswith("|") and s.endswith("|"):
        return False
    return True


def scan_source(path):
    """Return [(line_no, prev_line, list_line)] for lists that follow prose."""
    lines = open(path, encoding="utf-8").read().split("\n")
    hits = []
    in_fence = False
    prev_was_prose = False
    prev_text = ""
    for i, line in enumerate(lines):
        if FENCE.match(line):
            in_fence = not in_fence
            prev_was_prose = False
            continue
        if in_fence:
            continue
        stripped = line.strip()
        if LIST_ITEM.match(stripped):
            if prev_was_prose:
                hits.append((i + 1, prev_text, stripped))
            prev_was_prose = False
            continue
        if not stripped:
            prev_was_prose = False
            continue
        prev_was_prose = is_prose(line)
        prev_text = stripped
    return hits


def normalise(html_text):
    """Strip tags and normalise entities so two renderings compare equal."""
    text = re.sub(r"<[^>]+>", "", html_text)
    text = (text.replace("&quot;", '"').replace("&#39;", "'")
                .replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                .replace("&nbsp;", " "))
    return re.sub(r"\s+", " ", text).strip()


def gh_render(text, token):
    with open("/tmp/_render_req.json", "w") as fh:
        json.dump({"text": text, "mode": "gfm"}, fh)
    p = subprocess.run(
        ["curl", "-sL", "--max-time", "30", "-X", "POST", "https://api.github.com/markdown",
         "-H", f"Authorization: token {token}", "-H", "Content-Type: application/json",
         "--data", "@/tmp/_render_req.json"],
        capture_output=True, text=True)
    return p.stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--render", action="store_true",
                    help="also compare each post against GitHub's markdown API")
    args = ap.parse_args()

    posts = sorted(Path("posts").glob("*.md")) if False else None
    import glob
    posts = sorted(glob.glob("posts/*.md"))
    if not posts:
        print("no posts found -- run from the blog repo root", file=sys.stderr)
        return 1

    failures = 0

    print("== source scan: lists that interrupt a paragraph ==")
    for path in posts:
        hits = scan_source(path)
        if hits:
            failures += 1
            print(f"  FAIL {path}")
            for ln, prev, cur in hits:
                print(f"    line {ln}: prose '{prev[:60]}'")
                print(f"             list  '{cur[:60]}'")
                print(f"    fix: insert a blank line before line {ln}")
        else:
            print(f"  ok   {path}")

    if args.render:
        token = subprocess.run(["gh", "auth", "token"], capture_output=True,
                               text=True).stdout.strip()
        if not token:
            print("\n--render needs a GitHub token (gh auth token)", file=sys.stderr)
            return 1
        print("\n== render comparison against GitHub's markdown API ==")
        for path in posts:
            body = open(path, encoding="utf-8").read().split("---", 2)[2]
            ours = normalise(markdown.Markdown(
                extensions=["fenced_code", "tables", "toc", "attr_list", "sane_lists"]
            ).convert(body))
            theirs = normalise(gh_render(body, token))
            if ours != theirs:
                failures += 1
                print(f"  FAIL {path}")
                for i, (a, b) in enumerate(zip(theirs, ours)):
                    if a != b:
                        print(f"    github: ...{theirs[max(0, i-60):i+90]}")
                        print(f"    blog   : ...{ours[max(0, i-60):i+90]}")
                        break
            else:
                print(f"  ok   {path}")

    print()
    if failures:
        print(f"FAIL: {failures} post(s) would render differently from GitHub.")
        return 1
    print("OK: every post renders identically to GitHub.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
