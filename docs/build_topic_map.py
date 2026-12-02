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
    href: str = ""
    accent: bool = False
    wip: bool = False


NODES: dict[str, Node] = {n.key: n for n in [
    Node("ep02", "Design the workflow", "Episode 02", "ep02_designing_agentic_systems.html", True),
    Node("ep02_lab", "Chaos lab", "Runs Episode 02 locally", "ep02_designing_agentic_systems-lab/guide/site/", True),
    Node("ep01", "Secure the data path", "Episode 01", "ep01_securing_agent_to_database.html", True),
    Node("lab", "Hands-on lab", "Builds Episode 01 on GCP", "ep01_securing_agent_to_database-lab/guide/site/", True),
    Node("arch", "Full architecture", "Episode 02 in one view", "ref/ep02-full-architecture.html"),
    Node("refs", "Reference deep dives", "One page per stage", "ref/agnostic-architecture.html#other-deep-dives"),
    Node("cheat", "Master cheat sheet", "All questions on one page", "ref/ai-interview-cheat-sheet.html"),
    Node("q1", "LLM trust", "Question 01", "ep03_q1_enterprise_llm_trust.html"),
    Node("q2", "Model choice", "Question 02", "ep03_q2_model_spectrum_economics.html"),
    Node("q3", "Forecasting", "Question 03", "ep03_q3_retail_demand_forecasting.html"),
    Node("q3_lab", "Forecasting lab", "Q3 Colab notebook",
         "https://colab.research.google.com/github/evekhm/all-about-agents/blob/main/ep03_q3_retail_demand_forecasting-lab/retail_demand_forecasting_lab.ipynb",
         True),
    Node("q4", "Context & RAG", "Question 04", "ep03_q4_modern_rag_pairings.html"),
    Node("q5", "Domain agent", "Question 05", "ep03_q5_domain_specific_agent.html"),
    Node("capstone_lab", "Capstone lab", "Work in progress", "ep03_domain_agent_capstone-lab/guide/site/", False, True),
    Node("q6", "GPU serving", "Question 06", "ep03_q6_llm_gpu_serving_mechanics.html"),
]}

Box = tuple[float, float, float, float]  # x, y, w, h
Edge = tuple[str, str, str]  # from, to, label


def node_svg(n: Node, box: Box, small: bool) -> str:
    x, y, w, h = box
    if n.wip:
        cls = "tm-node tm-wip"
    elif n.accent:
        cls = "tm-node tm-accent"
    else:
        cls = "tm-node"
    compact: bool = small or w < 200
    ts: int = 13 if compact else 15
    ss: int = 11 if compact else 12
    inner = (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10"/>'
        f'<text class="tm-t" x="{x + w / 2}" y="{y + h / 2 - 3}" font-size="{ts}">{escape(n.title)}</text>'
        f'<text class="tm-s" x="{x + w / 2}" y="{y + h / 2 + ss + 2}" font-size="{ss}">{escape(n.sub)}</text>'
    )
    if not n.href:
        return f'<g class="{cls}">{inner}</g>'
    ext: str = ' target="_blank" rel="noopener"' if n.href.startswith("https://") else ""
    return f'<a href="{escape(n.href)}" class="{cls}"{ext}>{inner}</a>'


def edge_svg(a: Box, b: Box, label: str, wip: bool = False) -> str:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    if abs((ay + ah / 2) - (by + bh / 2)) < 1:  # same row: left to right
        x1, y1, x2, y2 = ax + aw, ay + ah / 2, bx - 4, by + bh / 2
        lx, ly = (x1 + x2) / 2, y1 - 7
    elif bx >= ax - 1 and bx + bw <= ax + aw + 1:  # child directly under wider parent
        cx = bx + bw / 2
        x1, y1, x2, y2 = cx, ay + ah, cx, by - 4
        lx, ly = x1 + 8, (y1 + y2) / 2 + 4
    else:  # vertical center-to-center
        x1, y1, x2, y2 = ax + aw / 2, ay + ah, bx + bw / 2, by - 4
        lx, ly = x1 + 8, (y1 + y2) / 2 + 4
    anchor: str = "middle" if abs(y1 - y2) < 1 else "start"
    ecls: str = "tm-e tm-e-wip" if wip else "tm-e"
    lab: str = f'<text class="tm-l" x="{lx}" y="{ly}" text-anchor="{anchor}">{escape(label)}</text>' if label else ""
    return f'<line class="{ecls}" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" marker-end="url(#tm-arrow-{{id}})"/>{lab}'


def svg(layout_id: str, width: int, height: int, boxes: dict[str, Box], edges: list[Edge],
        heading: tuple[float, float], legend: tuple[float, float], small: bool) -> str:
    parts: list[str] = [
        f'<svg class="tm tm-{layout_id}" viewBox="0 0 {width} {height}" role="img" '
        f'aria-labelledby="tm-title-{layout_id}">',
        f'<title id="tm-title-{layout_id}">How the series fits together: Episode 02 designs the workflow and '
        'pairs with its local chaos lab, Episode 01 secures the data path and pairs with its GCP lab, and the '
        'Episode 03 questions, Q3 forecasting notebook, and work-in-progress Q5 capstone lab build on both.</title>',
        f'<defs><marker id="tm-arrow-{layout_id}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        'markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" class="tm-head"/></marker></defs>',
    ]
    for a, b, label in edges:
        parts.append(edge_svg(boxes[a], boxes[b], label, wip=NODES[b].wip).replace("{id}", layout_id))
    hx, hy = heading
    parts.append(f'<text class="tm-h" x="{hx}" y="{hy}">INTERVIEW QUESTIONS · EPISODE 03</text>')
    for key, box in boxes.items():
        parts.append(node_svg(NODES[key], box, small))
    parts.append("</svg>")
    return "".join(parts)


def wide() -> str:
    boxes: dict[str, Box] = {
        "ep02": (20, 20, 375, 64), "ep01": (485, 20, 375, 64),
        "ep02_lab": (20, 120, 182, 56), "arch": (213, 120, 182, 56),
        "lab": (485, 120, 182, 56), "refs": (678, 120, 182, 56),
    }
    qw, qg = 132.0, 11.0
    for i, k in enumerate(["q1", "q2", "q3", "q4", "q5", "q6"]):
        boxes[k] = (20 + i * (qw + qg), 232, qw, 58)
    boxes["cheat"] = (20, 320, 2 * qw + qg, 52)
    boxes["q3_lab"] = (20 + 2 * (qw + qg), 320, qw, 52)
    boxes["capstone_lab"] = (20 + 4 * (qw + qg), 320, qw, 52)
    edges: list[Edge] = [
        ("ep02", "ep01", "data seam"),
        ("ep02", "ep02_lab", "run it"),
        ("ep02", "arch", ""),
        ("ep01", "lab", "build it"),
        ("ep01", "refs", ""),
        ("q3", "q3_lab", "run it"),
        ("q5", "capstone_lab", "WIP"),
    ]
    return svg("wide", 880, 386, boxes, edges, heading=(20, 218), legend=(0, 0), small=False)


def tall() -> str:
    w: float = 320
    boxes: dict[str, Box] = {
        "ep02": (20, 12, w, 54),
        "ep02_lab": (20, 92, 154, 52), "arch": (186, 92, 154, 52),
        "ep01": (20, 172, w, 54),
        "lab": (20, 252, 154, 52), "refs": (186, 252, 154, 52),
    }
    for i, k in enumerate(["q1", "q2", "q3", "q4", "q5", "q6"]):
        boxes[k] = (20 + (i % 2) * 166, 348 + (i // 2) * 64, 154, 52)
    boxes["q3_lab"] = (20, 540, 154, 52)
    boxes["capstone_lab"] = (186, 540, 154, 52)
    boxes["cheat"] = (20, 604, w, 52)
    edges: list[Edge] = [
        ("ep02", "ep02_lab", "run it"),
        ("ep02", "arch", ""),
        ("ep01", "lab", "build it"),
        ("ep01", "refs", ""),
    ]
    return svg("tall", 360, 670, boxes, edges, heading=(20, 336), legend=(0, 0), small=True)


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
