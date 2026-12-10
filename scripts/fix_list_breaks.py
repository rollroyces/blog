#!/usr/bin/env python3
"""
Insert a blank line between a prose paragraph and a list that follows it.

GitHub's GFM renderer lets a list interrupt a paragraph; python-markdown
requires a blank line. Without it the blog flattens each list into one
run-on paragraph, so the published post does not match what GitHub, dev.to
and Medium render from the same Markdown.

Adding the blank line is the fix that satisfies every renderer at once:
the source stays valid GFM, and python-markdown now produces output
identical to GitHub's.

Only paragraph-to-list boundaries are touched. Lists that already follow a
blank line, lists inside code fences, and list items that continue a list
are left alone.
"""

import glob
import re
import sys

LIST_ITEM = re.compile(r"^\s*([-*+]|\d+[.)])\s+")
HEADING = re.compile(r"^\s*#{1,6}\s")
QUOTE = re.compile(r"^\s*>")
FENCE = re.compile(r"^\s*(```|~~~)")


def is_prose(line):
    """True if the line looks like a paragraph line rather than structure."""
    s = line.strip()
    if not s:
        return False
    if LIST_ITEM.match(s) or HEADING.match(s) or QUOTE.match(s):
        return False
    # A table row is structure, not prose.
    if s.startswith("|") and s.endswith("|"):
        return False
    return True


def fix(path):
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().split("\n")

    out = []
    in_fence = False
    changed = 0
    prev_was_prose = False

    for line in lines:
        if FENCE.match(line):
            in_fence = not in_fence
            out.append(line)
            prev_was_prose = False
            continue

        if in_fence:
            out.append(line)
            continue

        stripped = line.strip()

        if LIST_ITEM.match(stripped):
            # A list starting right after prose needs a blank line before it.
            if prev_was_prose:
                out.append("")
                changed += 1
            out.append(line)
            prev_was_prose = False
            continue

        if not stripped:
            prev_was_prose = False
            out.append(line)
            continue

        out.append(line)
        prev_was_prose = is_prose(line)

    if changed:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(out))
    return changed


def main():
    paths = sorted(glob.glob("posts/*.md"))
    if not paths:
        print("no posts found — run from the blog repo root", file=sys.stderr)
        return 1
    total = 0
    for path in paths:
        n = fix(path)
        total += n
        if n:
            print(f"  {path}: {n} blank line(s) inserted")
    print(f"\n  {total} paragraph-to-list boundaries fixed across {len(paths)} posts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
