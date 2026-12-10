#!/usr/bin/env python3
"""
Build the public blog site from posts/*.md.

The blog's source of truth is the Markdown in posts/. This script renders it
into a static site under _site/, which the Pages workflow then publishes.

Why a generator instead of Jekyll: the main site (rollroyces.github.io) is a
single-page Jekyll app. This blog is a separate repository with a separate
Pages deployment, and a small Python renderer keeps the two independent — the
blog can be rebuilt without touching the site repo, and the post Markdown
stays exactly where it is.

Design notes:
  * Posts are ordered by their numeric filename prefix (01-, 02-, ...), NOT by
    the front-matter date. Six of the seven posts share the date 2026-10-15,
    so a date sort would scramble the intended editorial sequence. The prefix
    is the sequence.
  * The rendering is deterministic: same inputs -> byte-identical output, so a
    rebuild that changes nothing produces no diff and no needless commit.
  * No third-party network calls. Every input is local to this repository.

Usage:
    python3 scripts/build_site.py [--out _site] [--check]

--check renders into a temporary directory and exits non-zero if the output
differs from what is already on disk. That is the CI gate: it fails the build
when posts/ and _site/ have drifted apart, so the published site can never
silently fall behind the source.
"""

import argparse
import datetime as dt
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown
import yaml

REPO = Path(__file__).resolve().parent.parent
POSTS_DIR = REPO / "posts"
ASSETS_DIR = REPO / "assets"
DEFAULT_OUT = REPO / "_site"

SITE_BASE = "https://rollroyces.github.io"
BLOG_BASE = f"{SITE_BASE}/blog"

# The published site is served at https://rollroyces.github.io/blog/ (this
# repository's own Pages project site). Every asset URL is absolute from that
# prefix so the same output works at the live path and under a local preview
# that mirrors it.
PREFIX = "/blog"

AUTHOR_NAME = "Royce Lam"
AUTHOR_EMAIL = "roycelam@umich.edu"
AUTHOR_URL = "https://github.com/rollroyces"
DESCRIPTION = (
    "Long-form writing on ML for biology, applied AI tooling, and formal "
    "methods — by Royce Lam."
)

# The design system copied from the main site so both surfaces look like one
# person. Kept as a separate stylesheet in this repository (rather than linked
# from the site repo) because the blog is deployed from its own Pages project
# site: it must build and render correctly without the other repository.
CSS = """
:root {
  --bg: #0a0e1a;
  --bg-2: #0f1424;
  --surface: #131a2c;
  --surface-2: #1a2238;
  --border: #232b40;
  --border-strong: #2c3654;
  --text: #e6edf3;
  --text-2: #b4bfd1;
  --text-muted: #8392ad;
  --accent: #22d3ee;
  --accent-2: #34d399;
  --accent-3: #a78bfa;
  --link: #22d3ee;
  --link-hover: #67e8f9;
  --radius: 12px;
  --radius-sm: 8px;
  --radius-lg: 20px;
  --gutter: clamp(1.25rem, 4vw, 2rem);
  --content: 760px;
  --container: 1040px;
}

*, *::before, *::after { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; scroll-behavior: smooth; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font: 16px/1.7 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
}
a { color: var(--link); text-decoration: none; }
a:hover { color: var(--link-hover); text-decoration: underline; }
code, pre { font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace; }
img { max-width: 100%; height: auto; }

.wrap { max-width: var(--container); margin: 0 auto; padding: 0 var(--gutter); }
.content-wrap { max-width: var(--content); margin: 0 auto; padding: 0 var(--gutter); }

/* ---- header ---- */
.site-header {
  border-bottom: 1px solid var(--border);
  background: rgba(10, 14, 26, .85);
  backdrop-filter: blur(10px);
  position: sticky; top: 0; z-index: 10;
}
.header-inner { display: flex; align-items: center; justify-content: space-between; gap: 1rem; min-height: 64px; }
.brand { display: flex; align-items: center; gap: .65rem; color: var(--text); }
.brand:hover { color: var(--text); text-decoration: none; }
.brand-name { font-weight: 700; letter-spacing: -.01em; }
.brand-sub { display: block; font-size: .72rem; color: var(--text-muted); }
.site-nav { display: flex; align-items: center; gap: 1.1rem; font-size: .9rem; }
.site-nav a { color: var(--text-2); }
.site-nav a:hover { color: var(--accent); text-decoration: none; }

/* ---- post index ---- */
.page-head { padding: 3.5rem 0 1.5rem; }
.eyebrow {
  display: inline-block; font-size: .72rem; letter-spacing: .12em;
  text-transform: uppercase; color: var(--accent); margin-bottom: .6rem;
}
.page-head h1 { font-size: clamp(1.9rem, 4.5vw, 2.9rem); line-height: 1.15; margin: 0 0 .6rem; letter-spacing: -.02em; }
.page-head .lead { color: var(--text-2); font-size: 1.05rem; margin: 0; max-width: 62ch; }

.post-list { list-style: none; padding: 0; margin: 2rem 0 4rem; display: grid; gap: 1rem; }
.post-card {
  display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 1.1rem;
  padding: 1.15rem 1.25rem; border: 1px solid var(--border);
  border-radius: var(--radius); background: var(--surface);
  transition: border-color .18s ease, transform .18s ease;
}
.post-card:hover { border-color: var(--border-strong); transform: translateY(-2px); text-decoration: none; }
.post-index { font-variant-numeric: tabular-nums; color: var(--accent); font-weight: 700; font-size: .95rem; }
.post-body { display: block; min-width: 0; }
.post-title { display: block; font-size: 1.1rem; font-weight: 650; margin: 0 0 .3rem; color: var(--text); line-height: 1.35; }
.post-card:hover .post-title { color: var(--accent); }
.post-desc { display: block; color: var(--text-muted); font-size: .93rem; margin: 0 0 .5rem; }
.post-meta { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem .9rem; font-size: .78rem; color: var(--text-muted); }
.post-meta time { font-variant-numeric: tabular-nums; }
.tag {
  display: inline-block; padding: .12rem .5rem; border-radius: 999px;
  border: 1px solid var(--border-strong); color: var(--text-2); font-size: .72rem;
}

/* ---- article ---- */
.article { padding: 2.5rem 0 4rem; }
.article h1 { font-size: clamp(1.7rem, 4vw, 2.4rem); line-height: 1.2; margin: 0 0 .5rem; letter-spacing: -.02em; }
.article .subtitle { color: var(--text-2); font-size: 1.05rem; margin: 0 0 1.2rem; }
.article .byline { font-size: .82rem; color: var(--text-muted); margin-bottom: 1.6rem; }
.article img { border-radius: var(--radius-sm); border: 1px solid var(--border); }
.article h2 { font-size: 1.32rem; margin: 2.2rem 0 .7rem; letter-spacing: -.01em; }
.article h3 { font-size: 1.08rem; margin: 1.6rem 0 .5rem; }
.article p, .article li { color: var(--text-2); }
.article ul, .article ol { padding-left: 1.3rem; }
.article li { margin: .3rem 0; }
.article strong { color: var(--text); }
.article hr { border: 0; border-top: 1px solid var(--border); margin: 2.5rem 0; }
.article code {
  background: var(--surface-2); border: 1px solid var(--border);
  border-radius: 5px; padding: .12em .38em; font-size: .88em; color: var(--accent);
}
.article pre {
  background: var(--surface-2); border: 1px solid var(--border);
  border-radius: var(--radius-sm); padding: 1rem 1.15rem; overflow-x: auto; margin: 1.2rem 0;
}
.article pre code { background: none; border: 0; padding: 0; color: var(--text); font-size: .86rem; }
.article blockquote {
  margin: 1.4rem 0; padding: .3rem 0 .3rem 1.1rem;
  border-left: 3px solid var(--accent); color: var(--text-2);
}
.article table { width: 100%; border-collapse: collapse; margin: 1.4rem 0; font-size: .92rem; }
.article th, .article td { padding: .55rem .7rem; border: 1px solid var(--border); text-align: left; }
.article th { background: var(--surface-2); color: var(--text); }
.toc { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 1rem 1.2rem; margin: 1.8rem 0; }
.toc summary { cursor: pointer; color: var(--accent); font-weight: 600; font-size: .9rem; }
.toc ol { margin: .7rem 0 0; padding-left: 1.2rem; font-size: .92rem; }
.toc li { margin: .18rem 0; }
.toc a { color: var(--text-2); }
.toc a:hover { color: var(--accent); }

.back { display: inline-block; margin: 1.5rem 0 0; font-size: .88rem; color: var(--text-muted); }
.back:hover { color: var(--accent); }
.hero-img { width: 100%; border-radius: var(--radius); border: 1px solid var(--border); margin: 0 0 .6rem; }
.hero-cap { font-size: .82rem; color: var(--text-muted); margin: 0 0 1.6rem; }

/* ---- footer ---- */
.site-footer { border-top: 1px solid var(--border); margin-top: 3rem; padding: 2rem 0 3rem; }
.footer-inner { display: flex; flex-wrap: wrap; gap: 1rem; justify-content: space-between; align-items: center; }
.footer-links { list-style: none; display: flex; flex-wrap: wrap; gap: 1rem; padding: 0; margin: 0; font-size: .88rem; }
.footer-meta { width: 100%; font-size: .78rem; color: var(--text-muted); display: flex; gap: 1rem; flex-wrap: wrap; }
@media (max-width: 640px) {
  .post-card { grid-template-columns: 1fr; gap: .5rem; }
  .brand-sub { display: none; }
  .site-nav { gap: .8rem; font-size: .85rem; }
}
"""

NAV = [
    ("Writing", "/blog/"),
    ("Site", "/"),
    ("GitHub", "https://github.com/rollroyces"),
    ("ORCID", "https://orcid.org/0009-0008-9113-769X"),
]


def parse_front_matter(text):
    """Split a post into (front_matter_dict, body)."""
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    meta = yaml.safe_load(parts[1]) or {}
    return meta, parts[2]


def slugify(name):
    """`01-deepcatch-multi-modal-cfdna-fragmentomics` -> `deepcatch-multi-modal-cfdna-fragmentomics`."""
    return re.sub(r"^\d+-", "", name).replace(".md", "")


def order_of(name):
    """`01-...` -> 1. The numeric prefix is the editorial sequence."""
    m = re.match(r"^(\d+)-", name)
    return int(m.group(1)) if m else 999


def load_posts():
    posts = []
    for path in sorted(POSTS_DIR.glob("*.md")):
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        posts.append(
            {
                "file": path.name,
                "order": order_of(path.name),
                "slug": slugify(path.name),
                "meta": meta,
                "body": body,
            }
        )
    posts.sort(key=lambda p: p["order"])
    return posts


def render_body(body):
    """Render the post body to HTML.

    The post's Markdown opens with an H1 that repeats the title the layout
    already renders. Left in, it would print the headline twice and put a
    duplicate entry at the top of the table of contents, so it is stripped.

    The extension list deliberately excludes nl2br. GFM does not turn a
    single newline inside a paragraph into a line break, so enabling it
    would make the published post differ from how GitHub, dev.to and
    Medium render the same Markdown. It was a no-op for the current
    posts, but only because the source happens to avoid soft-wrapped
    paragraphs -- a future edit could break that silently.
    """
    body = re.sub(r"\A\s*#\s+[^\n]*\n+", "", body)
    md = markdown.Markdown(
        extensions=["fenced_code", "tables", "toc", "attr_list", "sane_lists"]
    )
    html_out = md.convert(body)
    toc = md.toc
    return html_out, toc


def fmt_date(value):
    if isinstance(value, dt.datetime):
        value = value.date()
    if isinstance(value, dt.date):
        return value.strftime("%Y-%m-%d")
    return str(value)


def human_date(value):
    if isinstance(value, dt.datetime):
        value = value.date()
    if isinstance(value, dt.date):
        return value.strftime("%d %B %Y")
    return str(value)


def head(title, description, canonical, extra=""):
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<meta name="author" content="{html.escape(AUTHOR_NAME)}">
<link rel="canonical" href="{html.escape(canonical)}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Royce Lam">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(description)}">
<meta property="og:url" content="{html.escape(canonical)}">
<meta name="twitter:card" content="summary_large_image">
<link rel="alternate" type="application/atom+xml" title="Royce Lam — Writing" href="{BLOG_BASE}/feed.xml">
<link rel="stylesheet" href="{PREFIX}/assets/css/blog.css">
{extra}
</head>
<body>
"""


def header():
    links = "".join(
        f'<a href="{href}">{html.escape(label)}</a>' for label, href in NAV
    )
    return f"""<header class="site-header" role="banner">
<div class="wrap header-inner">
  <a class="brand" href="/">
    <span class="brand-name">Royce</span>
    <span class="brand-sub">ML &times; Bioinformatics Engineer</span>
  </a>
  <nav class="site-nav" aria-label="Primary">{links}</nav>
</div>
</header>
"""


def footer():
    return f"""<footer class="site-footer" role="contentinfo">
<div class="wrap footer-inner">
  <ul class="footer-links">
    <li><a href="mailto:{AUTHOR_EMAIL}">{AUTHOR_EMAIL}</a></li>
    <li><a href="{AUTHOR_URL}" rel="me noopener">GitHub</a></li>
    <li><a href="{BLOG_BASE}/feed.xml">RSS</a></li>
    <li><a href="https://orcid.org/0009-0008-9113-769X" rel="me noopener">ORCID</a></li>
  </ul>
  <p class="footer-meta">
    <span>&copy; {dt.date.today().year} {html.escape(AUTHOR_NAME)}</span>
    <span>Source: <a href="https://github.com/rollroyces/blog">rollroyces/blog</a></span>
  </p>
</div>
</footer>
</body>
</html>
"""


def build_index(posts, out):
    items = []
    for p in posts:
        meta = p["meta"]
        title = meta.get("title", p["slug"])
        subtitle = meta.get("subtitle", "")
        date = fmt_date(meta.get("date", ""))
        tags = meta.get("tags", [])
        tags = [t.strip() for t in tags.split(",")] if isinstance(tags, str) else list(tags)
        tag_html = "".join(f'<span class="tag">{html.escape(t)}</span>' for t in tags[:4])
        items.append(
            f"""<li>
<a class="post-card" href="{PREFIX}/{p['slug']}/">
  <span class="post-index">{p['order']:02d}</span>
  <span class="post-body">
    <span class="post-title">{html.escape(title)}</span>
    <span class="post-desc">{html.escape(subtitle)}</span>
    <span class="post-meta"><time datetime="{date}">{date}</time>{tag_html}</span>
  </span>
</a>
</li>"""
        )
    doc = (
        head(
            "Writing — Royce Lam",
            DESCRIPTION,
            f"{BLOG_BASE}/",
        )
        + header()
        + f"""<main id="main">
<div class="wrap page-head">
  <span class="eyebrow">Long-form</span>
  <h1>Writing</h1>
  <p class="lead">{html.escape(DESCRIPTION)}</p>
</div>
<div class="content-wrap">
<ul class="post-list">
{''.join(items)}
</ul>
</div>
</main>
"""
        + footer()
    )
    (out / "index.html").write_text(doc, encoding="utf-8")


def build_post(p, out):
    meta = p["meta"]
    title = meta.get("title", p["slug"])
    subtitle = meta.get("subtitle", "")
    date = fmt_date(meta.get("date", ""))
    human = human_date(meta.get("date", ""))
    repo = meta.get("repo", "")
    hero_file = meta.get("hero_file", "")
    hero_caption = meta.get("hero_caption", "")
    tags = meta.get("tags", [])
    tags = [t.strip() for t in tags.split(",")] if isinstance(tags, str) else list(tags)
    tag_html = "".join(f'<span class="tag">{html.escape(t)}</span>' for t in tags)

    body_html, toc = render_body(p["body"])

    hero_html = ""
    if hero_file and (REPO / hero_file).exists():
        hero_html = (
            f'<img class="hero-img" src="{PREFIX}/{html.escape(hero_file)}" '
            f'alt="{html.escape(hero_caption or title)}">'
            + (f'<p class="hero-cap">{html.escape(hero_caption)}</p>' if hero_caption else "")
        )

    repo_html = (
        f' &middot; <a href="{html.escape(repo)}">source repo</a>' if repo else ""
    )
    toc_html = f'<details class="toc" open><summary>Contents</summary>{toc}</details>' if toc else ""

    doc = (
        head(
            f"{title} — Royce Lam",
            subtitle or DESCRIPTION,
            f"{BLOG_BASE}/{p['slug']}/",
        )
        + header()
        + f"""<main id="main">
<article class="article">
<div class="content-wrap">
  <h1>{html.escape(title)}</h1>
  <p class="subtitle">{html.escape(subtitle)}</p>
  <p class="byline"><time datetime="{date}">{human}</time> &middot; {html.escape(AUTHOR_NAME)}{repo_html}</p>
  {hero_html}
  {toc_html}
  {body_html}
  <p class="back"><a href="{PREFIX}/">&larr; All writing</a></p>
</div>
</article>
</main>
"""
        + footer()
    )
    d = out / p["slug"]
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(doc, encoding="utf-8")


def build_feed(posts, out):
    """Atom feed of the posts, newest first by editorial order.

    The feed's <updated> is the newest post's date rather than the build
    time. A wall-clock timestamp would change the file on every run, which
    would make the --check drift gate report a difference on every build and
    would produce an empty commit on every rebuild.
    """
    entries = []
    newest = ""
    for p in reversed(posts):
        meta = p["meta"]
        title = meta.get("title", p["slug"])
        subtitle = meta.get("subtitle", "")
        date = fmt_date(meta.get("date", ""))
        updated = f"{date}T00:00:00Z"
        if date > newest:
            newest = date
        url = f"{BLOG_BASE}/{p['slug']}/"
        entries.append(
            f"""<entry>
  <title>{html.escape(title)}</title>
  <link href="{html.escape(url)}"/>
  <id>{html.escape(url)}</id>
  <published>{updated}</published>
  <updated>{updated}</updated>
  <author><name>{html.escape(AUTHOR_NAME)}</name><uri>{AUTHOR_URL}</uri></author>
  <summary type="text">{html.escape(subtitle)}</summary>
</entry>"""
        )
    feed = f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Royce Lam — Writing</title>
  <subtitle>{html.escape(DESCRIPTION)}</subtitle>
  <id>{BLOG_BASE}/</id>
  <link href="{BLOG_BASE}/feed.xml" rel="self"/>
  <link href="{BLOG_BASE}/"/>
  <updated>{newest}T00:00:00Z</updated>
  <author><name>{html.escape(AUTHOR_NAME)}</name><uri>{AUTHOR_URL}</uri></author>
  <rights>AGPL-3.0-or-later for code; text by the author.</rights>
{''.join(entries)}
</feed>
"""
    (out / "feed.xml").write_text(feed, encoding="utf-8")


def build_sitemap(posts, out):
    urls = [f"<url><loc>{BLOG_BASE}/</loc><changefreq>weekly</changefreq><priority>1.0</priority></url>"]
    for p in posts:
        urls.append(
            f"<url><loc>{BLOG_BASE}/{p['slug']}/</loc>"
            f"<lastmod>{fmt_date(p['meta'].get('date',''))}</lastmod>"
            f"<changefreq>monthly</changefreq><priority>0.7</priority></url>"
        )
    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )
    (out / "sitemap.xml").write_text(sitemap, encoding="utf-8")


def build_robots(out):
    (out / "robots.txt").write_text(
        "User-agent: *\nAllow: /\n\nSitemap: " + f"{BLOG_BASE}/sitemap.xml\n",
        encoding="utf-8",
    )


def copy_assets(out):
    """Copy the post images and write the stylesheet into the site output."""
    if ASSETS_DIR.exists():
        dst = out / "assets"
        dst.mkdir(parents=True, exist_ok=True)
        for src in ASSETS_DIR.iterdir():
            if src.is_file():
                shutil.copy2(src, dst / src.name)
    css_dir = out / "assets" / "css"
    css_dir.mkdir(parents=True, exist_ok=True)
    (css_dir / "blog.css").write_text(CSS, encoding="utf-8")


def build(out_dir):
    out = Path(out_dir)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    posts = load_posts()
    for p in posts:
        build_post(p, out)
    build_index(posts, out)
    build_feed(posts, out)
    build_sitemap(posts, out)
    build_robots(out)
    copy_assets(out)
    return posts


def diff_dirs(a, b):
    """Return a list of paths that differ between two trees."""
    a, b = Path(a), Path(b)
    diffs = []
    for path in sorted(set(p.relative_to(a) for p in a.rglob("*") if p.is_file()) |
                       set(p.relative_to(b) for p in b.rglob("*") if p.is_file())):
        pa, pb = a / path, b / path
        if not pa.exists() or not pb.exists():
            diffs.append(str(path))
        elif pa.read_bytes() != pb.read_bytes():
            diffs.append(str(path))
    return diffs


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--check", action="store_true",
                    help="verify the committed output matches the source; exit 1 on drift")
    args = ap.parse_args()

    if args.check:
        with tempfile.TemporaryDirectory() as tmp:
            build(tmp)
            out = Path(args.out)
            if not out.exists():
                print(f"FAIL: {out} does not exist", file=sys.stderr)
                return 1
            diffs = diff_dirs(out, tmp)
            if diffs:
                print("FAIL: committed site is out of date. Run scripts/build_site.py and commit.",
                      file=sys.stderr)
                for d in diffs:
                    print(f"  {d}", file=sys.stderr)
                return 1
            print("OK: committed site matches posts/")
        return 0

    posts = build(args.out)
    print(f"Built {len(posts)} posts into {args.out}")
    for p in posts:
        print(f"  {p['order']:02d} /blog/{p['slug']}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
