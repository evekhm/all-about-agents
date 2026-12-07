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
   - `<h1>` title + 1-sentence subtitle + reading-time byline
   - Lead paragraph + **The question** box (`.the-question`)
   - **The answer in brief** callout (`.closes.answer-brief`): a shaded rounded card with a green `<b>The answer in brief.</b>` lead sentence followed by a short numbered `<ol>` in sans-serif body font (see §3.0 below; spell out jargon on first use), plus an optional brief visual map SVG. Any optional framing block (such as `Why This Question Matters` or a governing equation) sits **after** **The question** and **The answer in brief**, never before **The question**.
   - Numbered **"What we will walk through step by step:"** anchor list (`<ol>`) placed immediately after **The answer in brief** (and any optional framing block) inside `#intro` (see §3.1)
3. **Quick Refresher Card (`<section class="sheet" id="content">`)** — sits in its own `.sheet` card right before Section 1, with the inner `.nine-q-wrap#refresher` border flattened (see §3.2)
4. **Main Numbered Sections — One Card per Section (`<section class="sheet" id="sheet-sec-1">` … `#sheet-sec-N`)** — each numbered `<h2>` sits in its own `.sheet` card and opens directly under the `<h2>` with a **Takeaway.** box (`#sec-N-takeaway`), followed by prose, custom inline SVGs (`.diagram-frame`), structured tables (`.tbl-wrap`), and syntax-highlighted code blocks (`<pre>`) (see §3.3 and §3.4). **Mandatory closing numbered section:** every Episode 03 question page ends its numbered sections with **`N. Summary: Putting It Together`** in its own `.sheet` card (lead paragraph, concise standalone synthesis bullets without unexplained letter/number codes, and a one-line closing thesis; omit the per-section **Takeaway.** box on Summary itself).
5. **Single Visual Takeaway Card (`<section class="sheet" id="sheet-takeaway">`)** — one light/dark WebP cheat card at the end, immediately after **`Summary: Putting It Together`** (see §3.5)
6. **Likely Follow-Up Questions (`<section class="sheet" id="sheet-followups">`)** — sits in its own `.sheet` card after `#sheet-takeaway` (omit cross-episode Series Bridge tables so each question stays self-contained)
7. **Sources / References (`<section class="sheet" id="references">`)** — unified `.sheet` card at the bottom of `<main class="app">`, closing with `.back-home` navigation links (see §3.6)
8. **Theme Persistence & Takeaway-Card Sync Scripts** — head script restores `aaa-theme` from `localStorage` / `prefers-color-scheme`; bottom script toggles `data-theme="light|dark"` on `document.documentElement` and swaps `data-light-src` / `data-dark-src` on takeaway card images via `MutationObserver`

---

## 3. Canonical Component Patterns

### 3.0 The Answer in Brief Callout (`.closes.answer-brief`)

Every Episode 03 question page (and any future Q&A article) presents **The answer in brief** inside a shaded `.closes.answer-brief` visual card immediately after the `.the-question` box. Never render it as a bare `<p>` or a cramped monospace `<span>`.

**CSS (alongside `.closes`):**

```css
.closes { display: flex; gap: 14px; flex-wrap: wrap; margin: 14px 0 6px; padding: 12px 16px; border-radius: 10px; background: var(--panel-2); border: 1px solid var(--line-2); font-family: var(--mono); font-size: 12.5px; }
.closes b { color: var(--good); }
.closes i { color: var(--stop); font-style: normal; }
.closes.answer-brief { display: block; margin: 14px 0 16px; padding: 14px 18px; font-family: var(--sans); font-size: 15px; line-height: 1.65; }
.closes.answer-brief p { margin: 0 0 8px; }
.closes.answer-brief p:last-child { margin-bottom: 0; }
.closes.answer-brief ol, .closes.answer-brief ul { margin: 0 0 8px; padding-left: 22px; }
.closes.answer-brief ol:last-child, .closes.answer-brief ul:last-child { margin-bottom: 0; }
.closes.answer-brief li { margin: 4px 0; }
```

**HTML:**

```html
<div class="closes answer-brief">
  <p><b>The answer in brief.</b> One-to-two sentence thesis statement framing the answer:</p>
  <ol>
    <li><strong>First pillar or gate.</strong> Concise explanation with inline <code>metrics</code> or section links.</li>
    <li><strong>Second pillar or gate.</strong> Concise explanation.</li>
    <li><strong>Third pillar or gate.</strong> Concise explanation.</li>
  </ol>
  <!-- Optional single-sentence closing <p> connecting to the rest of the guide -->
</div>
```

**Rules:**
- Use `<b>The answer in brief.</b>` exclusively for the lead label so it renders in green (`var(--good)`).
- Use `<strong>` for numbered list-item lead-ins so they render in bold primary ink (`var(--ink)`).
- Keep the card in sans-serif body font (`15px`, `line-height: 1.65`) for readability in both web and PDF exports.

### 3.1 "What We Will Walk Through Step by Step" Anchor List

Every Episode 03 question page (and future Q&A article) includes a numbered **What we will walk through step by step:** list inside `<section class="hero" id="intro">`, immediately after **The answer in brief** (and any accompanying brief visual map), right before the Quick Refresher card (`<section class="sheet" id="content">`):

```html
<p><strong>What we will walk through step by step:</strong></p>
<ol>
  <li><a href="#sec-1"><strong>Exact Section 1 Title.</strong></a> One-line preview of what the section covers.</li>
  <li><a href="#sec-2"><strong>Exact Section 2 Title.</strong></a> One-line preview of what the section covers.</li>
  <li><a href="#sec-N"><strong>Summary: Putting It Together.</strong></a> Concise wrap-up, takeaway card, and likely interview follow-ups.</li>
</ol>
```

**Rules:**
- Use the exact lead-in wording `<p><strong>What we will walk through step by step:</strong></p>`.
- Every numbered section gets its own item linking directly to its `#sec-N` anchor using the exact `<h2>` title (without the leading section number) and a period inside `<strong>`.
- Keep each item to one scannable line so readers can orient themselves or jump straight to a section.

### 3.2 Quick Refresher Card (`#content` > `#refresher`)

Place the Quick Refresher in its own `<section class="sheet" id="content">` right after `#intro` and flatten the inner `.nine-q-wrap` border, margin, and background so it never draws a double box inside the card:

```html
<section class="sheet" id="content">
  <div class="sheet-b">
    <div class="post-prose">
      <div class="nine-q-wrap" id="refresher" style="margin:0;padding:0;border:0;background:none;">
        <div class="nine-q-head">Quick Refresher · Core &lt;Domain&gt; Concepts</div>
        <div style="padding:12px 16px;font-size:14px;line-height:1.55;">
          <p style="margin:0 0 8px;">Prerequisite terms used throughout this guide:</p>
          <ul style="margin:0;padding-left:20px;">
            <li><strong>Term:</strong> Crisp 1-line explanation with inline <code>metrics</code> where helpful.</li>
          </ul>
        </div>
      </div>
    </div>
  </div>
</section>
```

**Rules:**
- Include only prerequisite background terms the reader needs before Section 1 starts; keep the article's own conclusions and mechanisms inside the numbered sections.

### 3.3 Separate Section Cards (`<section class="sheet">`)

Each major section lives in its own `<section class="sheet" id="sheet-...">` card rather than sharing one long `#content` container:

- `#content`: Quick Refresher only
- `#sheet-sec-1` … `#sheet-sec-N`: one card per numbered `<h2>` section (including Summary)
- `#sheet-takeaway`: the single visual Takeaway Card
- `#sheet-followups`: Likely Follow-Up Questions (without a Series Bridge table)
- `#references`: Sources / References

Include these two rules immediately after `.sheet-b` so card headings and trailing elements align cleanly with card padding:

```css
.sheet .post-prose > h2:first-child { margin-top: 0; }
.sheet .post-prose > :last-child { margin-bottom: 0; }
```

### 3.4 Per-Section Takeaway Callout (`#sec-N-takeaway`)

Every numbered content section opens directly under its `<h2>` with a shaded **Takeaway.** box using `.closes.answer-brief`. Omit this box on the Summary section itself (which is already the page-level summary).

```html
<section class="sheet" id="sheet-sec-1">
  <div class="sheet-b">
    <div class="post-prose">
      <h2 id="sec-1">1. Section Title</h2>
      <div class="closes answer-brief" id="sec-1-takeaway">
        <p><b>Takeaway.</b> Two to three sentences stating why this section matters and the main conclusion it adds.</p>
      </div>
      ...
    </div>
  </div>
</section>
```

**Rules:**
- Label the lead strictly `<b>Takeaway.</b>` (never `"Section takeaway."` or `"Takeaway:"`).
- State why the section matters and only what the section adds; avoid repeating **The answer in brief** or mechanically listing subsections.
- Keep per-section takeaways as text cards (place visual cheat-card images only in `#sheet-takeaway` at the end so section flow stays unbroken).

### 3.5 Single Visual Takeaway Card at the End (`#sheet-takeaway`)

Every Episode 03 question (and future Q&A article) has **one** visual Takeaway Card at the end in its own `<section class="sheet" id="sheet-takeaway">`, immediately after the Summary card (and before `#sheet-followups`, or before `#references` when there is no follow-up section).

**Generation (`docs/build_takeaway_cards.py`):**
- Add the card entry to `CARDS` in `docs/build_takeaway_cards.py` (keep the title on one line, roughly 32 characters or fewer, adjusting `title_size` if needed) and render both light and dark `1080×1350` (`2x`) WebP variants:

```bash
python3 docs/build_takeaway_cards.py <key>
python3 docs/build_takeaway_cards.py --dark <key>
```

**HTML:**

```html
<section class="sheet" id="sheet-takeaway">
  <div class="sheet-b">
    <div class="post-prose">
      <h2 id="takeaway">Takeaway Card</h2>
      <figure class="takeaway-card">
        <img src="img/ep03_<key>_cheatcard.webp" data-light-src="img/ep03_<key>_cheatcard.webp" data-dark-src="img/ep03_<key>_cheatcard_dark.webp" alt="Full plain-text summary of the card..." width="1080" height="1350">
        <p>Save or share it: <a href="img/ep03_<key>_cheatcard.webp" download>download the card</a></p>
      </figure>
    </div>
  </div>
</section>
```

**Theme Sync & Print Rules:**
- **Never** add `loading="lazy"` to a takeaway card `<img>`; headless Chrome PDF export can skip lazy-loaded images.
- Add `#sheet-takeaway { break-inside: avoid; break-after: page; }`, `.takeaway-card { break-inside: avoid; }`, and `.post-prose h2 { break-inside: avoid; break-after: avoid; }` in `@media print` so the card stays intact on its own page and headings never sit orphaned at page bottoms.
- Include the theme-sync script immediately after `syncThemeButton(...)` so dark mode swaps to `_dark.webp` automatically (while print/PDF stays on the light image):

```js
(function() {
  function syncCardImages() {
    var dark = document.documentElement.getAttribute("data-theme") === "dark";
    document.querySelectorAll("img[data-dark-src]").forEach(function(img) {
      var want = img.getAttribute(dark ? "data-dark-src" : "data-light-src");
      if (img.getAttribute("src") !== want) img.setAttribute("src", want);
    });
  }
  new MutationObserver(syncCardImages).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  syncCardImages();
})();
```

### 3.6 Sources / References Section (`#references`)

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
        <a href="ep03_foundational_questions.html">← Episode 03 · AI System Design Interview Questions</a>
        &nbsp;·&nbsp;
        <a href="index.html">All About Agents Home</a>
      </div>
    </div>
  </div>
</section>
```

**Reference rules:**
- Every external link uses `target="_blank" rel="noopener"` and is verified to return HTTP 200 before publishing.
- Every cited paper, benchmark, or platform doc has a clickable URL (zero bare text-only references).
- Long multi-category bibliographies (such as Episode 01) may group items in `.duo-grid > .info-card` or `<h3>` sub-blocks inside `.sheet-b`, while keeping the exact same `.sheet-h` (`Sources` / `References`) header.

### 3.7 Inline SVG Architecture Diagrams

- Wrap every SVG in `<div class="diagram-frame" id="fig-..."><svg viewBox="..." role="img" aria-label="...">...</svg><div class="fig-caption">...</div></div>`.
- **Palette & Dark Mode (mandatory):** Never hardcode light-mode hex colors (`#ffffff`, `#f8fafc`, `#0f172a`, etc.) in SVG `fill`, `stroke`, or inline `style` attributes. Style every SVG surface, border, marker, and text node with theme CSS variables (`--panel`, `--panel-2`, `--panel-3`, `--ink`, `--muted`, `--dim`, `--line`, `--line-2`, `--cyan`, `--cyan-soft`, `--violet`, `--violet-soft`, `--good`, `--good-soft`, `--warn`, `--warn-soft`, `--bad`, `--bad-soft`, or `color-mix(in srgb, ...)`) so Light Mode and Dark Mode (`data-theme="dark"`) both render with high contrast. For labels inside solid accent circles or pills (`var(--good)`, `var(--cyan)`, `var(--teal)`), use `fill: var(--panel)` instead of `#fff` so text stays high-contrast on bright dark-mode fills. Keep diagrams to a restrained palette (3 component colors + slate arrows + 1 red for threats/bottlenecks + 1 green for defenses/fixes), and visually verify every new or edited SVG in **both** Light Mode and Dark Mode.
- **Typography:** Keep SVG labels large and readable (`12.5px`–`15.5px` body, `10.5px`–`12px` mono captions), stack inner pills vertically when space is tight, and visually verify zero text overlap or border overflow before finalizing.
- **Static Syntax Highlighting:** Apply static `<span class="hl-...">` classes inside `<pre>` code/payload blocks so they remain readable offline and in exported PDFs.

### 3.8 Site-Wide Dark Mode & Theme Persistence (Mandatory)

Every public HTML page in the repository (`index.html`, episode hub pages such as `ep03_foundational_questions.html`, every episode and question page, and every `ref/*.html` page) must honor the shared `localStorage["aaa-theme"]` preference without exception:

1. **Pre-paint theme restore:** Place the synchronous `<script>` that reads `localStorage.getItem("aaa-theme")` (falling back to `prefers-color-scheme: dark`) and sets `document.documentElement.setAttribute("data-theme", t)` at the top of `<head>`.
2. **Explicit `data-theme` CSS tokens:** Define `:root, html[data-theme="light"]` and `html[data-theme="dark"]` blocks. Relying solely on `@media (prefers-color-scheme: dark)` breaks manual theme switching from episode pages.
3. **Interactive toggle & navigation sync:** Include a `#theme-toggle` button that saves `localStorage.setItem("aaa-theme", next)` and sync on `pageshow` (for browser Back/Forward cache) and `storage` (for cross-tab sync).
4. **No static light-only diagram images:** Never embed a light-background PNG/JPG/WebP diagram (`<img>`) inside a page as-is. Either render the diagram as a theme-aware inline `<svg>` using CSS variables (keeping any static `.png` on disk only for `og:image` / `twitter:image` social cards), or provide both light and dark image variants wired with `data-light-src`, `data-dark-src`, and a `MutationObserver` (Section 3.5).
5. **Dark-mode verification gate:** Before committing any page or diagram edit, verify the rendered page in headless Chrome with `localStorage["aaa-theme"] = "dark"` to confirm dark page surfaces, zero bright-white diagram boxes or images, zero undefined SVG classes or invisible black `rgb(0,0,0)` text, and clean contrast on both desktop (`1280px`) and mobile (`393px`).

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

Every article page states its reading time in the byline under the title (`By Eva Khmelinskaya · <Month Year> · about N minutes to read`), and the same number appears on its card on `index.html` and, for Episode 03 questions, on `ep03_foundational_questions.html`. The Episode 03 card on `index.html` shows the range across all questions (`six questions, 15–50 minutes each`).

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
1. Verify all new/modified `.html` pages have `GTM-PJLS85V2`, `aaa-theme` persistence, **The question** followed by **The answer in brief** inside `#intro`, flattened `#refresher` inside `#content`, separate `.sheet` cards per section, a **Takeaway.** box under each numbered content `<h2>`, a mandatory closing **`N. Summary: Putting It Together`** card, **What we will walk through step by step:** inside `#intro`, a single `#sheet-takeaway` visual card (light + dark WebPs, no `loading="lazy"`), `#references`, and working breadcrumb/navigation links.
2. Regenerate the companion `.pdf` for every modified `.html` page and check page counts with `pdfinfo`.
3. Run `python3 docs/reading_time.py` on every page whose text changed and update its byline and cards when the rounded time differs (Section 4.1).
4. Visually inspect any new or edited page, SVG diagram, banner, and Takeaway Card in **both** Light Mode and Dark Mode (`localStorage["aaa-theme"] = "dark"`, Section 3.8) plus PDF export to confirm zero white-background diagrams, zero invisible dark text, and zero text overlap, clipping, or missing images.
