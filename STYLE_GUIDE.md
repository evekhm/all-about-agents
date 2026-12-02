# All About Agents — Design, Component & Editorial Style Guide

This guide defines the canonical HTML structure, visual components, editorial tone, and PDF build workflow for every episode, question page, and reference document in `all-about-agents`. Follow these patterns when creating or updating any page so the entire series reads and renders as one cohesive publication.

---

## 1. Required Head & Analytics Tag

Every tracked HTML page (`index.html`, episode pages, question pages, and `ref/*.html`) includes the Google Tag snippet immediately after the opening `<head>` element (only once per page):

```html
<head>
<script async src="https://www.googletagmanager.com/gtm.js?id=GTM-PJLS85V2"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){dataLayer.push(arguments);}
  gtag('js', new Date());
</script>
```

---

## 2. Page Anatomy (Top to Bottom)

Every episode or question page follows this vertical sequence:

1. **Sticky Topbar (`.topbar`)**
   - Breadcrumb in `.brand` with clickable links:
     - `All About Agents` links to `index.html`
     - Episode label (e.g., `Episode 03`) links to its hub page (`ep03_foundational_questions.html`)
     - Current page title / question number stays plain text
   - Section jump links + `<button class="theme-btn" id="theme-toggle" type="button">◑ Switch to Dark Mode</button>`
2. **Hero & Executive Summary (`<section class="hero" id="intro">` or opening `.sheet`)**
   - `.eyebrow` repeating the clickable breadcrumb (`All About Agents · Episode 03 · Question XX`)
   - `<h1>` title + 1-sentence subtitle
   - Lead paragraph + **The answer in brief** callout (formerly "The short answer") (`.closes`): a bold lead sentence followed by a short numbered `<ol>` in sans-serif body font (no condensed/cryptic walls of text; spell out jargon on first use)
   - Numbered **"What we will walk through"** anchor list (`<ol>`)
   - Companion/next-page link
3. **Quick Refresher Card (`#refresher`)** — placed right before Section 1 (`#sec-1` or `.scenario-callout`)
4. **Main Numbered Sections (`#sec-1` … `#sec-N`)** — prose, custom inline SVGs (`.diagram-frame`), structured tables (`.tbl-wrap`), and syntax-highlighted code blocks (`<pre>`)
5. **Sources / References (`#references`)** — unified `.sheet` card at the bottom of `<main class="app">`, closing with `.back-home` navigation links
6. **Theme Toggle Script** — switches `data-theme="light|dark"` on `document.documentElement`

---

## 3. Canonical Component Patterns

### 3.1 Quick Refresher Card (`#refresher`)

Use `.nine-q-wrap` and `.nine-q-head` with 5–7 crisp, one-line definitions of the core terms/acronyms used in the episode:

```html
<div class="nine-q-wrap" id="refresher" style="margin:18px 0 22px;">
  <div class="nine-q-head">Quick Refresher · Core &lt;Domain&gt; Concepts</div>
  <div style="padding:12px 16px;font-size:14px;line-height:1.55;">
    <p style="margin:0 0 8px;">One-line orientation introducing the concepts below:</p>
    <ul style="margin:0;padding-left:20px;">
      <li><strong>Term:</strong> Crisp 1-line explanation with inline <code>metrics</code> where helpful.</li>
    </ul>
  </div>
</div>
```

### 3.2 Sources / References Section (`#references`)

Every episode and question page closes with a `<section class="sheet" id="references">` using the `Sources` badge, `References` heading, a 1-sentence scope subtitle, an ordered `<ol class="ref-list">`, and `.back-home` navigation links:

```html
<section class="sheet" id="references">
  <div class="sheet-h">
    <div>
      <span class="sec-badge">Sources</span>
      <h2>References</h2>
      <p>Primary research papers, engineering benchmarks, and platform documentation cited in this episode.</p>
    </div>
  </div>
  <div class="sheet-b">
    <div class="post-prose">
      <ol class="ref-list">
        <li>Author / Org, <a href="https://..." target="_blank" rel="noopener">Title (Year)</a> — one-line context.</li>
      </ol>
      <div class="back-home">
        <a href="ep03_foundational_questions.html">← Episode 03 · Foundational Questions</a>
        &nbsp;·&nbsp;
        <a href="index.html">All About Agents Home</a>
        &nbsp;·&nbsp;
        <a href="ref/ai-interview-cheat-sheet.html">Master Cheat Sheet</a>
      </div>
    </div>
  </div>
</section>
```

**Reference rules:**
- Every external link uses `target="_blank" rel="noopener"` and is verified to return HTTP 200 before publishing.
- Every cited paper, benchmark, or platform doc has a clickable URL (zero bare text-only references).
- Long multi-category bibliographies (such as Episode 01) may group items in `.duo-grid > .info-card` or `<h3>` sub-blocks inside `.sheet-b`, while keeping the exact same `.sheet-h` (`Sources` / `References`) header.

### 3.3 Inline SVG Architecture Diagrams

- Wrap every SVG in `<div class="diagram-frame" id="fig-..."><svg viewBox="..." role="img" aria-label="...">...</svg><div class="fig-caption">...</div></div>`.
- **Palette:** Use CSS variables (`--ink`, `--muted`, `--panel`, `--panel-2`, `--line`, `--cyan`, `--violet`, `--good`, `--warn`, `--bad`) so both Light Mode and Dark Mode render cleanly. Keep diagrams to a restrained palette (3 component colors + slate arrows + 1 red for threats/bottlenecks + 1 green for defenses/fixes).
- **Typography:** Keep SVG labels large and readable (`12.5px`–`15.5px` body, `10.5px`–`12px` mono captions), stack inner pills vertically when space is tight, and visually verify zero text overlap or border overflow before finalizing.
- **Static Syntax Highlighting:** Apply static `<span class="hl-...">` classes inside `<pre>` code/payload blocks so they remain readable offline and in exported PDFs.

---

## 4. Editorial & Prose Rules

1. **Direct First-Person Voice:** Frame introductions and walkthrough transitions from an `"I"` / `"we"` perspective (`"In this episode, we walk through..."`, `"Let's trace..."`). Use collaborative `"let's..."` / `"we..."` or direct declarative prose.
2. **Problem First, Then Mechanism:** Before explaining any mechanism or component, state the exact problem it solves in smooth prose (no robotic `Problem solved:` / `Mechanism:` labels).
3. **Positive Statements:** State the positive rule directly; avoid phrasing by negation (`"X, not Y"`, `"never by..."`).
4. **Short Opening Sentences:** Use two or three short sentences for introductions; avoid long comma-chained roadmap sentences listing every section.
5. **Explicit Sequences:** Write sequences explicitly (`"A first, then B, then C"`), avoiding trailing `"in order"`.
6. **Avoid Filler & Ambiguous Pronouns:**
   - Avoid filler phrases: `"concretely"`, `"first principles"`, `"in plain English"`, `"to be clear"`, `"simply put"`.
   - Avoid `"their"` — name the specific noun (`"customer"`, `"user"`, `"model"`, `"domain"`).
   - Avoid `$ ... $` LaTeX math; use plain inline `<code>` tags (`O(N²)`, `pass^k`, `P90`).
7. **Public-Only Content:** Never include internal-only codenames, unlinked internal guidance, or `go/` links in public pages.
8. **Content Preservation:** When revising an existing episode, refine prose around code and reference lists without deleting existing code blocks or references.

### 4.1 Reading Time

Every article page states its reading time in the byline under the title (`By Eva Khmelinskaya · <Month Year> · about N minutes to read`), and the same number appears on its card on `index.html` and, for Episode 03 questions, on `ep03_foundational_questions.html`. The Episode 03 card on `index.html` shows the range across all questions (`six questions, 15–40 minutes each`).

Whenever you add, remove, or rewrite text, figures, or tables on a page, recompute its reading time in the same change and update all three places:

```bash
python3 docs/reading_time.py ep03_q6_llm_gpu_serving_mechanics.html   # one page
python3 docs/reading_time.py                                          # every page
```

The script uses Medium's formula (265 words per minute, plus 12 seconds for the first figure or table, 11 for the second, down to 3 seconds from the tenth onward) and skips navigation, styles, scripts, SVG text, print-only blocks, the footer, and the References section. Round **up** to a friendly number: the next multiple of 5 minutes up to 60 (for example 26.8 becomes 30), and the next multiple of 10 above 60 (87 becomes 90). Never show odd values such as 27 or 103 minutes. Rebuild the PDF for every page whose byline changed.

---

## 5. PDF Export & Verification Checklist

Every episode `.html` page has a companion `.pdf` generated immediately after any HTML edit:

```bash
google-chrome --headless=new --disable-gpu --no-sandbox --no-pdf-header-footer \
  --print-to-pdf="<page>.pdf" "file://${PWD}/<page>.html"
pdfinfo "<page>.pdf" | grep Pages
```

Before committing changes:
1. Verify all new/modified `.html` pages have `GTM-PJLS85V2`, `#refresher`, `#references`, and working breadcrumb/navigation links.
2. Regenerate the companion `.pdf` for every modified `.html` page and check page counts with `pdfinfo`.
3. Run `python3 docs/reading_time.py` on every page whose text changed and update its byline and cards when the rounded time differs (Section 4.1).
4. Visually inspect any new or edited SVG diagrams (rendered via headless Chrome PNG or `pdftoppm`) to confirm zero text overlap or clipping.
