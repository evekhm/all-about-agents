"""Generate the home-page topic map (wide and tall SVG layouts) into index.html.

Run: python docs/build_topic_map.py
The map sits between <!-- topic-map:start --> and <!-- topic-map:end -->.
"""
from dataclasses import dataclass
from html import escape
from pathlib import Path

INDEX: Path = Path(__file__).resolve().parent.parent / "index.html"


@dataclass(frozen=True)
class Node:
    key: str
    title: str
    sub: str
    href: str
    accent: bool = False


NODES: dict[str, Node] = {n.key: n for n in [
    Node("ep02", "Episode 02 · Design", "Workflow and Dual-LLM", "ep02_designing_agentic_systems.html"),
    Node("ep01", "Episode 01 · Secure", "The agent-to-database path", "ep01_securing_agent_to_database.html", True),
    Node("lab", "Hands-on lab", "Build Episode 01 step by step", "ep01_securing_agent_to_database-lab/guide/site/", True),
    Node("arch", "Full architecture view", "Episode 02 in one diagram", "ref/ep02-full-architecture.html"),
    Node("refs", "Reference deep dives", "One page per security stage", "ref/agnostic-architecture.html#other-deep-dives"),
    Node("cheat", "Master cheat sheet", "All questions on one page", "ref/ai-interview-cheat-sheet.html"),
    Node("q1", "Q01 · Trust", "Seven trust layers", "ep03_q1_enterprise_llm_trust.html", True),
    Node("q2", "Q02 · Models", "Choosing a model tier", "ep03_q2_model_spectrum_economics.html"),
    Node("q3", "Q03 · Forecasting", "ML owns the numbers", "ep03_q3_retail_demand_forecasting.html"),
    Node("q4", "Q04 · RAG", "Retrieval and access", "ep03_q4_modern_rag_pairings.html", True),
    Node("q5", "Q05 · Domain agent", "One lean agent", "ep03_q5_domain_specific_agent.html", True),
    Node("q6", "Q06 · GPUs", "How serving works", "ep03_q6_llm_gpu_serving_mechanics.html"),
]}

Box = tuple[float, float, float, float]  # x, y, w, h
Edge = tuple[str, str, str]  # from, to, label


def node_svg(n: Node, box: Box, small: bool) -> str:
    x, y, w, h = box
    cls: str = "tm-node tm-accent" if n.accent else "tm-node"
    compact: bool = small or n.key.startswith("q")
    ts: int = 13 if compact else 15
    ss: int = 11 if compact else 12
    return (
        f'<a href="{escape(n.href)}" class="{cls}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10"/>'
        f'<text class="tm-t" x="{x + w / 2}" y="{y + h / 2 - 3}" font-size="{ts}">{escape(n.title)}</text>'
        f'<text class="tm-s" x="{x + w / 2}" y="{y + h / 2 + ss + 2}" font-size="{ss}">{escape(n.sub)}</text></a>'
    )


def edge_svg(a: Box, b: Box, label: str) -> str:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    if abs((ay + ah / 2) - (by + bh / 2)) < 1:  # same row: left to right
        x1, y1, x2, y2 = ax + aw, ay + ah / 2, bx - 4, by + bh / 2
        lx, ly = (x1 + x2) / 2, y1 - 7
    else:  # vertical
        x1, y1, x2, y2 = ax + aw / 2, ay + ah, bx + bw / 2, by - 4
        lx, ly = x1 + 8, (y1 + y2) / 2 + 4
    anchor: str = "middle" if y1 == y2 + 0 or abs(y1 - y2) < 1 else "start"
    lab: str = f'<text class="tm-l" x="{lx}" y="{ly}" text-anchor="{anchor}">{escape(label)}</text>' if label else ""
    return f'<line class="tm-e" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" marker-end="url(#tm-arrow-{{id}})"/>{lab}'


def svg(layout_id: str, width: int, height: int, boxes: dict[str, Box], edges: list[Edge],
        heading: tuple[float, float], legend: tuple[float, float], small: bool) -> str:
    parts: list[str] = [
        f'<svg class="tm tm-{layout_id}" viewBox="0 0 {width} {height}" role="img" '
        f'aria-labelledby="tm-title-{layout_id}">',
        f'<title id="tm-title-{layout_id}">How the series fits together: Episode 02 designs the workflow, '
        'Episode 01 secures its data path, the lab builds Episode 01, and the Episode 03 questions build on both.</title>',
        f'<defs><marker id="tm-arrow-{layout_id}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        'markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" class="tm-head"/></marker></defs>',
    ]
    for a, b, label in edges:
        parts.append(edge_svg(boxes[a], boxes[b], label).replace("{id}", layout_id))
    hx, hy = heading
    parts.append(f'<text class="tm-h" x="{hx}" y="{hy}">EPISODE 03 · INTERVIEW QUESTIONS</text>')
    for key, box in boxes.items():
        parts.append(node_svg(NODES[key], box, small))
    lx, ly = legend
    parts.append(f'<rect class="tm-key" x="{lx}" y="{ly - 9}" width="18" height="11" rx="3"/>'
                 f'<text class="tm-l" x="{lx + 24}" y="{ly}">outlined = security path, or builds on it</text>')
    parts.append("</svg>")
    return "".join(parts)


def wide() -> str:
    w, gap = 226.0, 81.0
    xs: list[float] = [20, 20 + w + gap, 20 + 2 * (w + gap)]
    boxes: dict[str, Box] = {
        "ep02": (xs[0], 20, w, 66), "ep01": (xs[1], 20, w, 66), "lab": (xs[2], 20, w, 66),
        "arch": (xs[0], 130, w, 56), "refs": (xs[1], 130, w, 56), "cheat": (xs[2], 130, w, 56),
    }
    qw, qg = 132.0, 11.0
    for i, k in enumerate(["q1", "q2", "q3", "q4", "q5", "q6"]):
        boxes[k] = (20 + i * (qw + qg), 250, qw, 58)
    edges: list[Edge] = [("ep02", "ep01", "data seam"), ("ep01", "lab", "build it"),
                         ("ep02", "arch", ""), ("ep01", "refs", "")]
    return svg("wide", 880, 350, boxes, edges, heading=(20, 236), legend=(20, 336), small=False)


def tall() -> str:
    w: float = 320
    boxes: dict[str, Box] = {
        "ep02": (20, 12, w, 58), "ep01": (20, 104, w, 58), "lab": (20, 196, w, 58),
        "arch": (20, 274, 154, 54), "refs": (186, 274, 154, 54), "cheat": (20, 340, w, 46),
    }
    for i, k in enumerate(["q1", "q2", "q3", "q4", "q5", "q6"]):
        boxes[k] = (20 + (i % 2) * 166, 428 + (i // 2) * 64, 154, 54)
    edges: list[Edge] = [("ep02", "ep01", "data seam"), ("ep01", "lab", "build it")]
    return svg("tall", 360, 640, boxes, edges, heading=(20, 416), legend=(20, 628), small=True)


def main() -> None:
    html: str = INDEX.read_text()
    start, end = "<!-- topic-map:start -->", "<!-- topic-map:end -->"
    a: int = html.index(start) + len(start)
    b: int = html.index(end)
    block: str = "\n" + wide() + "\n" + tall() + "\n"
    INDEX.write_text(html[:a] + block + html[b:])
    print("topic map written")


if __name__ == "__main__":
    main()
