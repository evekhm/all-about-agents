#!/usr/bin/env python3
"""Build the Episode 03 takeaway cards (img/ep03_qN_cheatcard.webp).

Each card is rendered from an HTML template with headless Chrome at
1080x1350 CSS px and a 2x device scale (2160x2700 px), then converted to
WebP. The layout follows the original Question 06 card: eyebrow, title,
subtitle, a two-box diagram with a labelled connector, four numbered rules,
and a two-part footer.

Usage:
  python3 docs/build_takeaway_cards.py            # build all cards in CARDS
  python3 docs/build_takeaway_cards.py q1 q4      # build selected cards
  python3 docs/build_takeaway_cards.py --dark q1  # build the dark-theme variant
                                                  # (img/ep03_qN_cheatcard_dark.webp)

Requires google-chrome and Pillow with WebP support.
"""
import html
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Box palettes: (border, fill, title colour, mono colour, body colour)
ORANGE = ("#c2410c", "#fdf0e9", "#7c2d12", "#c2410c", "#7c2d12")
GREEN = ("#15803d", "#e6f5ee", "#14532d", "#15803d", "#14532d")
BLUE = ("#0369a1", "#e7f1f8", "#0c4a6e", "#0369a1", "#0c4a6e")
PURPLE = ("#6d28d9", "#f1ebfb", "#3b0764", "#6d28d9", "#3b0764")
BADGES = ["#15803d", "#c2410c", "#0369a1", "#6d28d9"]

# Dark-theme counterparts, matched to the pages' html[data-theme="dark"] palette.
DARK_PAL = {
    ORANGE: ("#ff9a52", "rgba(255,154,82,0.14)", "#ffd9bf", "#ff9a52", "#ffd9bf"),
    GREEN: ("#52e29a", "rgba(82,226,154,0.13)", "#c9f7e0", "#52e29a", "#c9f7e0"),
    BLUE: ("#5fd4ff", "rgba(95,212,255,0.13)", "#d3f1ff", "#5fd4ff", "#d3f1ff"),
    PURPLE: ("#b695ff", "rgba(182,149,255,0.14)", "#e6dcff", "#b695ff", "#e6dcff"),
}
DARK_BADGES = ["#16a34a", "#ea580c", "#0284c7", "#7c3aed"]

CARDS = {
    "q1": dict(
        eyebrow="ALL ABOUT AGENTS · EP 03 · Q1 · CHEAT CARD",
        title="Opaque model, checkable system",
        subtitle="Trust comes from the evidence around the model.",
        left=dict(title="The model", mono="reads · cites", lines=["opaque weights", "traces are hints"], pal=ORANGE),
        link=dict(label="The handoff", mono="sources + rules", sub="every claim is checked"),
        right=dict(title="The system", mono="code + people", lines=["rules decide", "every step recorded"], pal=GREEN),
        rules=[
            ("Ground every claim in a source", "Customer data stays inside a perimeter. Answers cite the customer's own documents, or return \"not found\" when evidence is absent.", "AB"),
            ("Put rules and decisions in code", "Code checks every quote and enforces schemas, rules, and thresholds. For high-stakes cases the model reads, code decides, and a human owns every denial.", "CH"),
            ("Route by risk, record every step", "Uncertain or high-impact cases go to a named reviewer on checkable evidence. Every decision can be replayed.", "DE"),
            ("Gate every change", "An expert-built golden set, pinned model versions, and shadow-mode rollout behind a kill switch.", "FG"),
        ],
        foot_left='<span style="font-size:17px"><b>A</b> perimeter · <b>B</b> ground · <b>C</b> check · <b>D</b> route · <b>E</b> log · <b>F</b> evaluate · <b>G</b> roll out · <b>H</b> decide</span>',
        foot_right="",
    ),
    "q1_s1": dict(
        eyebrow="ALL ABOUT AGENTS · EP 03 · Q1 · SECTION 1 CARD",
        title="Why the model stays opaque",
        subtitle="The numbers that choose each token vanish after every step.",
        left=dict(title="Activations", mono="computed · discarded", lines=["the real computation", "gone after each token"], pal=PURPLE),
        link=dict(label="One token", mono="sampled", sub="only the text carries on"),
        right=dict(title="The trace", mono="readable text", lines=["raw tokens · summary", "written by the model"], pal=BLUE),
        rules=[
            ("Weights are fixed numbers in layers", "Billions of numbers learned in training, shared by every request and combined across stacked layers in each forward pass."),
            ("Activations last one token", "Each forward pass computes them, samples one token, and discards them. Only the text carries forward."),
            ("A trace is the model's own account", "Summaries condense and raw tokens can omit the real cause: in hint tests, under 20% disclosed the hint."),
            ("Looking inside is research", "Hooks, sparse autoencoders, and attribution graphs explain only part of one prompt, at research cost."),
        ],
        foot_left="Views: <b>summary</b> · <b>raw tokens</b> · <b>activations</b>",
        foot_right="APIs and open weights alike",
    ),
    "q2": dict(
        eyebrow="ALL ABOUT AGENTS · EP 03 · Q2 · CHEAT CARD",
        title="Pick a model in three gates",
        subtitle="Constraints first, then serving physics, then task evaluations.",
        left=dict(title="Managed API", mono="pay per token", lines=["no GPUs to run", "prefix caching"], pal=BLUE),
        link=dict(label="Break-even", mono="50–65% utilization", sub="sustained, around the clock"),
        right=dict(title="Self-hosted", mono="open weights", lines=["GPUs bill 24 hours", "full control"], pal=GREEN),
        rules=[
            ("Hard constraints remove options", "Air-gapped networks, no local cloud region, or frozen-weight audits need self-hosted weights. No GPU SRE team points to managed APIs."),
            ("VRAM must hold weights plus KV cache", "Every concurrent user adds conversation state. Output tokens cost 4–8x more than input because writing is memory-bound."),
            ("Utilization decides build or buy", "Dedicated GPUs pay off above 50–65% sustained use. Business-hours traffic that idles overnight favors a managed API."),
            ("Test on the customer's golden set", "Deterministic assertions, a human-calibrated LLM judge, and task metrics pick the cheapest model that passes."),
        ],
        foot_left="Gate 1 <b>constraints</b> · Gate 2 <b>physics</b> · Gate 3 <b>evals</b>",
        foot_right="Five-tier model spectrum",
    ),
    "q3": dict(
        eyebrow="ALL ABOUT AGENTS · EP 03 · Q3 · CHEAT CARD",
        title="Let numbers forecast numbers",
        subtitle="Language models work beside the forecast, on text.",
        left=dict(title="Numerical core", mono="LightGBM · TimesFM", lines=["lead-time quantiles", "reconciled by hierarchy"], pal=GREEN),
        link=dict(label="The boundary", mono="features in", sub="explanations out"),
        right=dict(title="LLM sidecars", mono="text only", lines=["notes → features", "shock cards · copilot"], pal=PURPLE),
        rules=[
            ("Uncensor stockout zeros first", "A zero sale on an empty shelf hides lost demand. Fix the history before any model trains on it."),
            ("Match the model to the SKU", "LightGBM or XGBoost for dense promo SKUs, TimesFM via BigQuery AI.FORECAST for short history, count models for the tail."),
            ("Forecast quantiles over lead time", "Stock decisions need P50, P90, or P95 demand over the supplier lead time. Summing daily P90 values inflates safety stock."),
            ("Gate every sidecar with a backtest", "Feature extraction, human-approved shock cards, and a SHAP-grounded copilot ship only when they improve the backtest."),
        ],
        foot_left="Keep text LLMs off <b>raw time series</b>",
        foot_right="BigQuery AI.FORECAST",
    ),
    "q4": dict(
        eyebrow="ALL ABOUT AGENTS · EP 03 · Q4 · CHEAT CARD",
        title="Retrieval narrows, context reads",
        subtitle="Caching pays for the part of the prompt that stays the same.",
        left=dict(title="Retrieval", mono="hybrid + rerank", lines=["millions of documents", "filtered per user"], pal=BLUE),
        link=dict(label="The handoff", mono="top 5–10 passages", sub="complete sections"),
        right=dict(title="Long context", mono="Gemini", lines=["reads whole sections", "cites every claim"], pal=GREEN),
        rules=[
            ("Hybrid search, then rerank", "BM25 and dense vectors fused with RRF catch exact codes and paraphrases. A cross-encoder keeps the best 5–10."),
            ("Filter by access inside the index", "The user's identity travels with the query, so restricted documents drop out before ranking."),
            ("Less context, better answers", "Context rot: accuracy falls as input grows, worst on paraphrased questions and near-miss passages."),
            ("Measure retrieval and generation apart", "Golden sets, grounding checks, and traces show which half failed before anyone changes the model."),
        ],
        foot_left="Small static corpus? <b>Cache it whole</b>",
        foot_right="95% off cached input · Gemini 4",
    ),
    "q5": dict(
        eyebrow="ALL ABOUT AGENTS · EP 03 · Q5 · CHEAT CARD",
        title="One agent, rules in code",
        subtitle="Compile the documents offline. Let code settle conflicts.",
        left=dict(title="Compiled corpus", mono="built offline", lines=["whole sections", "cross-refs · glossary"], pal=ORANGE),
        link=dict(label="The spine", mono="deterministic workflow", sub="code owns every step"),
        right=dict(title="Policy agent", mono="one LLM", lines=["quotes before status", "escalates the rest"], pal=GREEN),
        rules=[
            ("Compile contracts before questions arrive", "Intact sections, 1-hop cross-reference links, and a Defined-Terms glossary per contract family."),
            ("Inject terms and facts at runtime", "Defined terms and tenant-scoped database facts load with each question, so the agent reads the right vocabulary."),
            ("Precedence lives in code", "Statute > SOW > MSA > Global resolves conflicting clauses the same way every time."),
            ("Quote first, then decide", "Verbatim quotes come before any status. Unverified quotes, denials, and missing schedules go to a person."),
        ],
        foot_left="Statute <b>&gt;</b> SOW <b>&gt;</b> MSA <b>&gt;</b> Global",
        foot_right="ADK 2.x workflow",
    ),
    "q6": dict(
        eyebrow="ALL ABOUT AGENTS · EP 03 · Q6 · CHEAT CARD",
        title="Why output tokens cost 4–8x more",
        title_size=52,
        subtitle="The math per token is the same. The cost is moving bytes.",
        left=dict(title="Warehouse", mono="HBM · 80 GB", lines=["weights + KV cache", "huge, does no math"], pal=ORANGE),
        link=dict(label="The straw", mono="3.35 TB/s bus", sub="the bottleneck"),
        right=dict(title="Workbench", mono="SRAM + Tensor Cores", lines=["tiny, all math here", "989 TFLOPS"], pal=GREEN),
        rules=[
            ("Reading the prompt = one trip, many tokens", "Prefill hauls the weights once and reuses them for every prompt token. The workbench stays busy: compute-bound."),
            ("Writing the answer = one trip per token", "Decode hauls all the weights through the straw for each new token. The workbench waits: memory-bound."),
            ("Batching shares the trip, except the KV cache", "Many users can share one weight trip, while each user's KV cache stays private. Those unshared bytes keep output pricier."),
            ("Smaller numbers = fewer bytes to haul", "BF16 to FP8 halves the weight bytes per token. The freed HBM holds more users' KV caches, so one GPU serves far more people."),
        ],
        foot_left="Ridge point <b>295 FLOPs/byte</b> · below it, you wait on HBM",
        foot_right="NVIDIA H100 SXM5",
    ),
}

TEMPLATE = """<!doctype html><html><head><meta charset="utf-8">
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body { width: 1080px; height: 1350px; }
  body {
    font-family: "Helvetica Neue", Arial, "Liberation Sans", sans-serif;
    color: #1e293b;
    background-color: #f6f8fb;
    background-image:
      linear-gradient(rgba(15,23,42,0.035) 1px, transparent 1px),
      linear-gradient(90deg, rgba(15,23,42,0.035) 1px, transparent 1px);
    background-size: 36px 36px;
    padding: 56px 72px 0;
    position: relative;
  }
  .mono { font-family: "DejaVu Sans Mono", "Liberation Mono", Menlo, monospace; }
  .eyebrow { color: #0369a1; font-weight: 700; font-size: 21px; letter-spacing: 0.16em; }
  h1 { font-size: {title_size}px; line-height: 1.08; font-weight: 800; color: #0f172a; margin-top: 18px; letter-spacing: -0.01em; }
  .sub { font-size: 25px; color: #475569; margin-top: 14px; }
  .diagram { display: flex; align-items: center; margin-top: 52px; height: 222px; }
  .box { width: 300px; height: 222px; border: 3px solid; border-radius: 16px; text-align: center; padding-top: 28px; }
  .box .t { font-size: 34px; font-weight: 700; }
  .box .m { font-size: 21px; font-weight: 700; margin-top: 12px; }
  .box .l { font-size: 19.5px; margin-top: 8px; line-height: 1.5; }
  .box .m + .l { margin-top: 22px; }
  .link { flex: 1; text-align: center; padding: 0 4px; }
  .link .lt { font-size: 29px; font-weight: 700; color: #0f172a; }
  .pipe { position: relative; height: 38px; border: 3px solid var(--acc); background: #fff; border-radius: 19px; margin: 14px -3px 0; }
  .pipe::before { content: ""; position: absolute; left: 26px; right: 40px; top: 15px; border-top: 4px dashed var(--acc); }
  .pipe::after { content: ""; position: absolute; right: 18px; top: 7px; border-left: 22px solid var(--acc); border-top: 10px solid transparent; border-bottom: 10px solid transparent; }
  .link .lm { font-size: 21px; font-weight: 700; color: var(--acc); margin-top: 18px; }
  .link .ls { font-size: 18px; color: #64748b; margin-top: 8px; }
  .rules { margin-top: 64px; }
  .rule { display: flex; background: #ffffff; border: 2px solid #e2e8f0; border-radius: 16px; padding: 24px 26px; margin-bottom: 18px; min-height: 140px; }
  .badge { flex: 0 0 52px; height: 52px; border-radius: 10px; color: #fff; font-size: 27px; font-weight: 700; display: flex; align-items: center; justify-content: center; margin-right: 26px; margin-top: 2px; }
  .rule h2 { font-size: 27px; font-weight: 700; color: #0f172a; line-height: 1.25; }
  .rule p { font-size: 20px; color: #475569; line-height: 1.5; margin-top: 6px; }
  .foot { position: absolute; left: 72px; right: 72px; bottom: 56px; display: flex; justify-content: space-between; font-size: 19px; color: #475569; }
  .foot b { color: #0369a1; }
  .rule .hrow { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; }
  .chips { display: flex; gap: 8px; flex: 0 0 auto; }
  .chip { width: 38px; height: 38px; border-radius: 8px; border: 2px solid #0369a1; color: #0369a1; background: #e7f1f8; font-size: 21px; font-weight: 700; display: flex; align-items: center; justify-content: center; }
</style></head><body>
  <div class="eyebrow mono">{eyebrow}</div>
  <h1>{title}</h1>
  <div class="sub">{subtitle}</div>
  <div class="diagram">
    {left}
    <div class="link" style="--acc:{acc}">
      <div class="lt">{link_label}</div>
      <div class="pipe"></div>
      <div class="lm mono">{link_mono}</div>
      <div class="ls">{link_sub}</div>
    </div>
    {right}
  </div>
  <div class="rules">{rules}</div>
  <div class="foot mono"><span>{foot_left}</span><span>{foot_right}</span></div>
</body></html>"""

DARK_CSS = """<style>
  body {
    color: #ecf3fb;
    background-color: #09131c;
    background-image:
      linear-gradient(rgba(148,198,235,0.055) 1px, transparent 1px),
      linear-gradient(90deg, rgba(148,198,235,0.055) 1px, transparent 1px);
  }
  .eyebrow { color: #5fd4ff; }
  h1 { color: #ecf3fb; }
  .sub { color: #b5c9de; }
  .link .lt { color: #ecf3fb; }
  .pipe { background: #0e1c2a; }
  .link .ls { color: #b5c9de; }
  .rule { background: #132536; border-color: #21405c; }
  .rule h2 { color: #ecf3fb; }
  .rule p { color: #b5c9de; }
  .foot { color: #b5c9de; }
  .foot b { color: #5fd4ff; }
  .chip { border-color: #5fd4ff; color: #5fd4ff; background: rgba(95,212,255,0.13); }
</style>"""


def box(b, dark=False):
    border, fill, tcol, mcol, bcol = DARK_PAL[b["pal"]] if dark else b["pal"]
    lines = "".join(f'<div class="l" style="color:{bcol}">{html.escape(x)}</div>' for x in b["lines"])
    return (f'<div class="box" style="border-color:{border};background:{fill}">'
            f'<div class="t" style="color:{tcol}">{html.escape(b["title"])}</div>'
            f'<div class="m mono" style="color:{mcol}">{html.escape(b["mono"])}</div>{lines}</div>')


def chips(rule):
    """Optional third rule element: layer letters shown as chips beside the title."""
    if len(rule) < 3:
        return ""
    return '<div class="chips mono">' + "".join(f'<div class="chip">{html.escape(c)}</div>' for c in rule[2]) + "</div>"


def render(key, card, dark=False):
    badges = DARK_BADGES if dark else BADGES
    rules = "".join(
        f'<div class="rule"><div class="badge mono" style="background:{badges[i]}">{i + 1}</div>'
        f'<div style="flex:1"><div class="hrow"><h2>{html.escape(r[0])}</h2>{chips(r)}</div><p>{html.escape(r[1])}</p></div></div>'
        for i, r in enumerate(card["rules"]))
    fields = dict(
        eyebrow=html.escape(card["eyebrow"]), title=html.escape(card["title"]),
        title_size=str(card.get("title_size", 58)),
        subtitle=html.escape(card["subtitle"]), left=box(card["left"], dark), right=box(card["right"], dark),
        link_label=html.escape(card["link"]["label"]), link_mono=html.escape(card["link"]["mono"]),
        link_sub=html.escape(card["link"]["sub"]), rules=rules, acc=(DARK_PAL[card["left"]["pal"]] if dark else card["left"]["pal"])[0],
        foot_left=card["foot_left"], foot_right=html.escape(card["foot_right"]))
    page = TEMPLATE
    for name, value in fields.items():
        page = page.replace("{" + name + "}", value)
    if dark:
        page = page.replace("</head>", DARK_CSS + "</head>")
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "card.html")
        png = os.path.join(tmp, "card.png")
        with open(src, "w") as fh:
            fh.write(page)
        subprocess.run(
            ["google-chrome", "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
             "--force-device-scale-factor=2", "--window-size=1080,1350", f"--screenshot={png}",
             "file://" + src], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
        from PIL import Image  # imported late so --help works without Pillow
        out = os.path.join(ROOT, "img", f"ep03_{key}_cheatcard{'_dark' if dark else ''}.webp")
        Image.open(png).convert("RGB").save(out, "WEBP", quality=88, method=6)
        print("wrote", os.path.relpath(out, ROOT))


if __name__ == "__main__":
    args = sys.argv[1:]
    dark = "--dark" in args
    keys = [a for a in args if a != "--dark"] or list(CARDS)
    for k in keys:
        render(k, CARDS[k], dark=dark)
