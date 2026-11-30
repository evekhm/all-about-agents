# Lab guide sources

`docs/` holds the lab guide, one Markdown page per step. The nav in `zensical.toml` sets the order. The same pages build two outputs:

- **Docs site** (`site/`): built by [Zensical](https://zensical.org/) from `zensical.toml`.
- **Single page** (`../index.html`): built by `../docs/build_lab_page.py`, which adds the clickable diagram, copy buttons and checkboxes.

Rebuild both, and the step images, from the lab root:

```bash
make guide          # images, docs site, single page
make guide-serve    # docs site with live reload at http://localhost:8000
```

Page format:

- front matter: `time`, and where it applies `diagram` (the step to highlight), `lab_status` (`ready`, `partly ready`, `to build`), `flips` (the attacks the step blocks). Don't use `status`: Zensical shows it as a page badge.
- one `# Title`, then `##` sections
- warnings and tips as admonitions: `!!! warning "If something goes wrong"`, `!!! tip "…"`, `!!! note "…"`
- images from `docs/img/` (rendered by `../docs/render_step_images.py`)

`../tests/test_guide.py` checks the format and fails if either output is stale.
