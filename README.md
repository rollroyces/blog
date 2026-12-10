# Writing

Technical writing on **ML for biology**, **applied AI tooling**, and **formal methods** — by [Royce Lam](https://github.com/rollroyces).

**Read it online: [rollroyces.github.io/blog](https://rollroyces.github.io/blog/)** · [RSS](https://rollroyces.github.io/blog/feed.xml)

The Markdown in `posts/` is the single source of truth. It is written and revised here, and the published site at `rollroyces.github.io/blog/` is generated from it — so a post can never be published in one place and edited in another.

## Posts

| # | Title | Lane | Words | Repo |
| --- | --- | --- | --- | --- |
| 01 | [Multi-modal cfDNA fragmentomics for ultra-early cancer detection](posts/01-deepcatch-multi-modal-cfdna-fragmentomics.md) | Bioinformatics | 1,305 | [deepcatch](https://github.com/rollroyces/deepcatch) |
| 02 | [9 SQL dialects from one grammar](posts/02-speaksql-9-sql-dialects-one-grammar.md) | Applied AI / NL→SQL | 1,371 | [speaksql](https://github.com/rollroyces/speaksql) |
| 03 | [100 theorems toward Navier–Stokes regularity in Lean 4](posts/03-ns-blowup-100-lemmas-navier-stokes-lean-4.md) | Formal methods | 1,300 | [ns-blowup](https://github.com/rollroyces/ns-blowup) |
| 04 | [Production document AI](posts/04-py-idp-production-document-ai.md) | Applied AI | 1,303 | [py-idp](https://github.com/rollroyces/py-idp) |
| 05 | [Agentic Power BI generation](posts/05-nl2pbip-agentic-power-bi-generation.md) | Applied AI / BI | 1,374 | [nl2pbip](https://github.com/rollroyces/nl2pbip) |
| 06 | [Eleven tools and twelve model adapters](posts/06-mrnavax-mrna-cancer-therapy-toolkit.md) | Bioinformatics / foundation models | 1,315 | [mrnavax](https://github.com/rollroyces/mrnavax) |
| 07 | [Turning exit interviews into attrition signals](posts/07-employee-voice-analytics-hr-nlp.md) | NLP / HR analytics | 1,328 | [employee-voice-analytics](https://github.com/rollroyces/employee-voice-analytics) |

**Total: 9,296 words across 7 posts.**

### Lane coverage

| Lane | Posts |
| --- | --- |
| Bioinformatics / ML-for-biology | 01, 06 |
| Applied AI & production systems | 02, 04, 05 |
| Formal methods | 03 |
| NLP & analytics | 07 |

## Structure

```
posts/          # post source (YAML front matter + markdown body)
assets/         # hero images, byte-identical to the live URLs in each post's front matter
scripts/        # build_site.py — renders posts/ into the published site
_site/          # generated output, committed so the deploy is a pure upload
```

Each post's front matter carries:

| Field | Purpose |
| --- | --- |
| `title` / `subtitle` | Post headline and deck |
| `date` | Publication date |
| `author` | Byline |
| `tags` | Topic tags — reused for the dev.to / Medium tag field |
| `target` | Where the post is intended to run |
| `hero_image` | Permanent hosted URL for the hero image |
| `hero_file` | Matching local copy in `assets/` |
| `hero_caption` | Caption text and alt text |
| `repo` | The GitHub repo the post is about |

## Building

```bash
python3 scripts/build_site.py            # regenerate _site/ from posts/
python3 scripts/build_site.py --check    # fail if _site/ is out of date
python3 scripts/check_render.py          # fail if a post would render unlike GitHub
python3 scripts/fix_list_breaks.py       # insert the blank lines GFM needs
```

Requires `markdown` and `PyYAML`.

Posts are ordered by the numeric filename prefix (`01-`, `02-`, …), **not** by the front-matter date — three posts share `2026-10-15` and four share `2026-11-01`, so a date sort would scramble the editorial sequence. The build is deterministic: the same sources produce byte-identical output.

The `deploy-blog.yml` workflow runs `--check` before deploying, so the published site can never drift from `posts/`.

### One Markdown rule to keep

**A list needs a blank line before it.** GFM (GitHub, dev.to, Medium) lets a list interrupt a paragraph; Python's markdown library does not. Without the blank line the published page quietly flattens the list into one run-on paragraph, while GitHub renders it correctly — so the bug is only visible on the blog.

`scripts/check_render.py` catches this two ways: a source scan for a list that directly follows a prose line, and (with `--render`) a comparison of each post's HTML against GitHub's own markdown API. The source scan runs in CI and needs no network access; `--render` is for local verification.

`scripts/fix_list_breaks.py` inserts the missing blank lines.

### One Markdown rule to avoid

Do not soft-wrap a paragraph across lines. GFM does not turn a single newline into a line break, so a wrapped paragraph renders as one long line — which is why the renderer deliberately does **not** enable `nl2br`.

## Cross-posting

The own site is canonical. To cross-post to dev.to or Medium once those accounts are live:

1. Copy the body of the post file (everything after the front matter).
2. Upload the hero from `assets/` — or use the `hero_image` URL, which is already permanently hosted.
3. Use `tags` for the platform's tag field.
4. Link back to `https://rollroyces.github.io/blog/<slug>/` as the canonical URL.

dev.to supports `dev.to` front matter natively. For Medium, paste the body — the structure is plain markdown with no platform-specific syntax.

### Pre-built packs

`scripts/make_crosspost_packs.py` writes a ready-to-paste file per post per platform:

```
cross_post/devto/<slug>.md     # dev.to front matter: title, published, description,
                                # tags, cover_image, canonical_url
cross_post/medium/<slug>.md    # title as H1, subtitle as dek, body verbatim
```

Regenerate them with:

```bash
python3 scripts/make_crosspost_packs.py
```

Each dev.to pack carries `canonical_url` pointing back at the own site, so a copy on another platform sends readers to the original instead of competing with it. The Medium pack strips the body's own H1 so the headline does not print twice.

## Hero images

Five heroes are real artifacts from the projects themselves. Two were generated for this series:

- `assets/ns-blowup-hero.jpg` — generated; flow streamlines and a proof dependency graph
- `assets/eva-hero.jpg` — generated; feedback streams resolving into a risk gauge and topic clusters

Both generated images are also committed to their source repos (`ns-blowup/docs/assets/hero.jpg`, `employee-voice-analytics/docs/assets/hero.jpg`) so the `hero_image` URLs stay stable.

---

[Royce Lam](https://github.com/rollroyces) · [orcid.org/0009-0008-9113-769X](https://orcid.org/0009-0008-9113-769X) · [roycelam@umich.edu](mailto:roycelam@umich.edu)
