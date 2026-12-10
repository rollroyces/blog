#!/usr/bin/env python3
"""
Prepare cross-post packages for dev.to (and, by hand, Medium).

The own site is canonical. These packages exist so publishing elsewhere is a
copy-paste rather than a project: each one carries the platform's front
matter, the post body, and the cover image URL, with the canonical URL set so
the platform points readers back at the original rather than at a copy.

Output goes to cross_post/<platform>/<slug>.md — one file per post, each
ready to paste into the platform's editor.

Usage:
    python3 scripts/make_crosspost_packs.py
    python3 scripts/make_crosspost_packs.py --platform devto
"""

import argparse
import glob
import os
import re
import sys

import yaml

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOG_BASE = "https://rollroyces.github.io/blog"

# dev.to accepts these keys as front matter natively.
DEVTO_KEYS = [
    ("title", "title"),
    ("published", "date"),
    ("description", "subtitle"),
    ("tags", "tags"),
    ("cover_image", "hero_image"),
    ("canonical_url", None),
    ("series", None),
]


def load_posts():
    posts = []
    for path in sorted(glob.glob(os.path.join(REPO, "posts", "*.md"))):
        raw = open(path, encoding="utf-8").read()
        meta = yaml.safe_load(raw.split("---", 2)[1]) or {}
        body = raw.split("---", 2)[2].lstrip("\n")
        slug = re.sub(r"^\d+-", "", os.path.basename(path)).replace(".md", "")
        posts.append({"slug": slug, "meta": meta, "body": body, "file": os.path.basename(path)})
    posts.sort(key=lambda p: p["slug"])
    return posts


def yaml_quote(value):
    """Quote a value for YAML front matter, escaping any double quotes."""
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{text}"'


def devto_pack(post):
    meta = post["meta"]
    slug = post["slug"]
    tags = meta.get("tags", "")
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",") if t.strip()]
    # dev.to allows up to 4 tags; it rejects longer strings.
    tags = [t.replace(" ", "-") for t in tags][:4]

    front = [
        f"title: {yaml_quote(meta.get('title', ''))}",
        f"published: {yaml_quote(meta.get('date', ''))}",
        f"description: {yaml_quote(meta.get('subtitle', ''))}",
        f"tags: {', '.join(tags)}",
        f"cover_image: {yaml_quote(meta.get('hero_image', ''))}",
        f"canonical_url: {yaml_quote(f'{BLOG_BASE}/{slug}/')}",
    ]
    return "---\n" + "\n".join(front) + "\n---\n\n" + post["body"]


def medium_pack(post):
    """Medium has no front matter; the title becomes the H1 and the subtitle
    a dek. Everything else is the body verbatim.

    The body already opens with an H1 that repeats the title, so it is
    stripped here rather than printing the headline twice."""
    meta = post["meta"]
    body = re.sub(r"\A\s*#\s+[^\n]*\n+", "", post["body"])
    lines = [f"# {meta.get('title', '')}", "", f"*{meta.get('subtitle', '')}*", ""]
    lines.append(body)
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--platform", choices=["devto", "medium", "both"], default="both")
    args = ap.parse_args()

    posts = load_posts()
    if not posts:
        print("no posts found", file=sys.stderr)
        return 1

    platforms = ["devto", "medium"] if args.platform == "both" else [args.platform]
    for platform in platforms:
        out_dir = os.path.join(REPO, "cross_post", platform)
        os.makedirs(out_dir, exist_ok=True)
        for post in posts:
            content = devto_pack(post) if platform == "devto" else medium_pack(post)
            path = os.path.join(out_dir, post["slug"] + ".md")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(content)
            print(f"  {platform:6} -> cross_post/{platform}/{post['slug']}.md")

    print(f"\n  {len(posts)} post(s) packaged for {', '.join(platforms)}")
    print("  The own site stays canonical: canonical_url points back to it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
