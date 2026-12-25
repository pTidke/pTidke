"""One function per kind of pane on the page. Each returns (svg, alt text).

Rows arrive as plain string dicts, exactly as the gold CSVs hold them. Every
pane takes the height its content needs unless a `height` is given; `uniform`
and `paired` render a group of panes at the height of the tallest. Text that
is too long for its place is cut with an ellipsis, never drawn outside it.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from datetime import date
from typing import Callable

from ..transform import Lineage, RunInfo
from . import text as T
from .canvas import Canvas, n
from .chrome import DOCK_H, PAD, TAB_H, dock_baseline, pane

W = 408
INNER = W - 2 * PAD
SANS, MONO = T.SANS, T.MONO
SCHEDULE = "daily · 04:30 UTC"

Result = tuple[str, str]
Maker = Callable[[int | None], Result]

# Records travel along the drawn edges. Where a browser cannot place them on a
# path they stay hidden, and reduced-motion turns all movement off.
FLOW = (
    ".rec{opacity:0}"
    "@supports (offset-path:path('M0 0H1')){.rec{offset-rotate:0deg;animation:flow 3.6s linear infinite}}"
    "@keyframes flow{0%{offset-distance:0%;opacity:0}12%{opacity:1}88%{opacity:1}"
    "100%{offset-distance:100%;opacity:0}}"
)
PULSE = (
    ".pulse{transform-box:fill-box;transform-origin:center;animation:pulse 2.2s ease-out infinite}"
    "@keyframes pulse{0%{transform:scale(1);opacity:.6}70%{transform:scale(2.9);opacity:0}"
    "100%{transform:scale(2.9);opacity:0}}"
)
REDUCED = "@media (prefers-reduced-motion:reduce){.rec,.pulse{animation:none;opacity:0}}"

_NUMBER_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
                 "twelve")
_BAR_COLOURS = ("d-blue", "d-teal", "d-amber", "d-violet")
_ACCENTS = {"blue": "d-blue", "teal": "d-teal", "amber": "d-amber", "green": "d-green", "violet": "d-violet"}


# ── shared helpers ─────────────────────────────────────────────────────────

_HEIGHT = re.compile(r'<svg[^>]*? height="(\d+)"')


def height_of(svg: str) -> int:
    return int(_HEIGHT.search(svg).group(1))


def uniform(makers: list[Maker]) -> list[Result]:
    """Render every pane, then again at the height of the tallest where it differs."""
    drafts = [make(None) for make in makers]
    tallest = max((height_of(svg) for svg, _ in drafts), default=0)
    return [draft if height_of(draft[0]) == tallest else make(tallest) for draft, make in zip(drafts, makers)]


def paired(a: Maker, b: Maker) -> tuple[Result, Result]:
    first, second = uniform([a, b])
    return first, second


def _flag(value: object) -> bool:
    return str(value).strip().lower() in ("true", "1", "yes")


def _clean(value: object) -> str:
    return str(value or "").strip()


def _day(value: object) -> date | None:
    return date.fromisoformat(_clean(value)) if _clean(value) else None


def _short(day: date) -> str:
    return f"{day:%b} {day.day}"


def _long(day: date) -> str:
    return f"{day:%B} {day.day}"


def _count_word(count: int) -> str:
    return _NUMBER_WORDS[count] if 0 <= count < len(_NUMBER_WORDS) else str(count)


def _upper_first(text: str) -> str:
    """Capital first letter, the rest as written (str.capitalize would turn PyPI into Pypi)."""
    return text[:1].upper() + text[1:]


def _sentence(text: str) -> str:
    text = _clean(text)
    return text if not text or text[-1] in ".!?" else text + "."


def _text(c: Canvas, x: float, y: float, s: str, *, max_width: float, font: str = SANS, size: float = 13.0,
          weight: int = 400, **style) -> float:
    """Draw one line cut to max_width. Draws nothing when not even an ellipsis fits. Returns the width used."""
    if not s or max_width < T.measure(T.ELLIPSIS, font, size, weight) + 1:
        return 0.0
    return c.text(x, y, s, font=font, size=size, weight=weight, max_width=max_width, ellipsis=True, **style)


def _dock(c: Canvas, height: int, left: list[dict], right: tuple[str, str] | None = None) -> None:
    """Status line at the foot of a pane. Segments with a `drop` rank are left out, highest first, when short of room."""
    size, y, mid = 10.5, dock_baseline(height), height - DOCK_H / 2
    limit = W - 12.0
    if right:
        limit -= c.text(W - 12, y, right[0], font=MONO, size=size, fill=right[1], anchor="end",
                        max_width=W * 0.5, ellipsis=True) + 12

    def width(segment: dict) -> float:
        return (14 if segment.get("dot") else 0) + T.measure(segment["text"], MONO, size)

    segments = list(left)
    while any(s.get("drop") for s in segments) and 12 + sum(map(width, segments)) + 9 * (len(segments) - 1) > limit:
        segments.remove(max(segments, key=lambda s: s.get("drop", 0)))

    x = 12.0
    for segment in segments:
        if segment.get("dot"):
            if segment.get("pulse"):
                c.circle(x + 3.5, mid, 3.5, segment["dot"], cls="pulse")
            c.circle(x + 3.5, mid, 3.5, segment["dot"])
            x += 14
        x += _text(c, x, y, segment["text"], max_width=limit - x, font=MONO, size=size, fill=segment["fill"]) + 9


def _value_and_label(c: Canvas, x: float, y: float, value: str, label: str, *, max_width: float,
                     value_size: float, label_font: str = MONO, label_size: float = 10.5, gap: float = 10,
                     tracking: float = 0.4) -> None:
    """A bold value followed by its label on one baseline, both cut to share max_width."""
    used = _text(c, x, y, value, max_width=max_width, size=value_size, weight=600, fill="ink-bright",
                 tracking=-0.3 if value_size >= 18 else 0)
    _text(c, x + used + gap, y, label, max_width=max_width - used - gap, font=label_font, size=label_size,
          fill="ink-faint", tracking=tracking)


def _chips(c: Canvas, y: float, labels: list[str], limit: float) -> None:
    """Small outlined tags from the left pad; a tag that would cross `limit` is cut or left out."""
    x = float(PAD)
    for label in labels:
        room = limit - x - 14
        if T.measure(label, MONO, 10) > room:
            if x > PAD or room < 30:
                break
            label = T.fit(label, MONO, 10, 400, room)
        chip = T.measure(label, MONO, 10) + 14
        c.rect(x + 0.5, y + 0.5, chip - 1, 19, fill="chrome", stroke="line")
        c.text(x + 7, y + 13.5, label, font=MONO, size=10, fill="ink-muted")
        x += chip + 5


# ── about ──────────────────────────────────────────────────────────────────

def about(about: dict, rows: list[dict], run: RunInfo, height: int | None = None) -> Result:
    open_to_work = _flag(about["open_to_work"])
    tagline = T.wrap(about["tagline"], SANS, 15, 400, INNER, max_lines=3)
    when = f"{_short(run.run_at)} · {run.run_at:%H:%M} UTC"

    y_name = TAB_H + 48
    y_title = y_name + 28
    y_tag = y_title + 29
    bottom = y_tag + (len(tagline) - 1) * 23
    y_rule = bottom + 18
    if rows:
        bottom = y_rule + 23 + (len(rows) - 1) * 25
    natural = bottom + 17 + DOCK_H
    total = max(natural, height or 0)
    slack = total - natural  # goes between the tagline and the rows

    alt = " ".join(filter(None, [
        f"{about['name']} — {_sentence(about['title'])}",
        _sentence(about["tagline"]),
        "Open to work." if open_to_work else "",
        " ".join(f"{row['key']}: {_sentence(row['value'])}" for row in rows),
        f"Last pipeline run {when}: {run.passed} passed, {run.warned} warnings, {run.errored} errors.",
    ]))

    c = pane(W, total, file="about.md", dot="d-blue", note="COMPILED · 1 row", lights=True, dock=True, title=alt)
    _text(c, PAD, y_name, about["name"], max_width=INNER, size=36, weight=600, fill="ink-bright", tracking=-0.5)
    _text(c, PAD, y_title, about["title"], max_width=INNER, size=16, weight=500, fill="ink")
    for i, line in enumerate(tagline):
        c.text(PAD, y_tag + i * 23, line, size=15, fill="ink-muted")
    if rows:
        c.line(PAD, y_rule + slack + 0.5, W - PAD, y_rule + slack + 0.5, "line-soft")
        for i, row in enumerate(rows):
            y = y_rule + slack + 23 + i * 25
            _text(c, PAD, y, row["key"], max_width=54, font=MONO, size=11, fill="ink-low")
            _text(c, PAD + 62, y, row["value"], max_width=INNER - 62, size=12.5, fill="ink-dim")

    status = []
    if open_to_work:
        status += [{"text": "open to work", "fill": "green", "dot": "d-green", "pulse": True},
                   {"text": "|", "fill": "ink-low", "drop": 3}]
        c.css(PULSE + REDUCED)
    status += [{"text": f"PASS={run.passed}", "fill": "green" if run.errored == 0 else "ink-faint"},
               {"text": f"WARN={run.warned} ERROR={run.errored}", "fill": "ink-faint", "drop": 2}]
    _dock(c, total, status, (when, "ink-faint"))
    return c.render(), alt


# ── the page's own lineage ─────────────────────────────────────────────────

_HOME_NODES = {"experience": ("stg.experience", "d-teal"), "projects": ("mart.projects", "d-amber"),
               "about": ("stg.about", "d-blue")}


def home_lineage(facts: list[dict], source: str = "src.profile", height: int | None = None) -> Result:
    groups: dict[str, list[dict]] = {}
    for fact in sorted(facts, key=lambda f: (int(f["node_position"]), int(f["position"]))):
        groups.setdefault(fact["node"], []).append(fact)
    labels = {node: _HOME_NODES.get(node, (f"stg.{node}", "d-teal")) for node in groups}

    heights = [47 + 16 * (len(items) - 1) for items in groups.values()]
    gap, margin = 10, 12
    natural = TAB_H + max(sum(heights) + gap * (len(heights) - 1), 36) + 2 * margin + DOCK_H
    total = max(natural, height or 0)
    extra = (total - natural) / (len(heights) + 1)  # spread over the margins and the gaps
    mid = TAB_H + (total - TAB_H - DOCK_H) / 2

    alt = f"Lineage of this page: {source} feeds " + "; ".join(
        f"{labels[node][0]} ({', '.join(f'{f['value']} {f['label']}' for f in items)})"
        for node, items in groups.items()
    ) + "."

    c = pane(W, total, file="lineage", dot="d-blue", note="src → stg → mart", dock=True, title=alt)
    src_x, src_w, src_h, node_x, node_w = 14, 104, 36, 162, 232
    elbow = (src_x + src_w + node_x) / 2

    boxes = []
    y = TAB_H + margin + extra
    for node_height in heights:
        boxes.append((y, node_height))
        y += node_height + gap + extra

    rules = []
    record = c.use_token("f", "blue")
    for i, (top, node_height) in enumerate(boxes):
        centre = top + node_height / 2
        if abs(centre - mid) < 0.5:
            d = f"M{n(src_x + src_w)} {n(mid)}H{n(node_x)}"
        else:
            d = f"M{n(src_x + src_w)} {n(mid)}H{n(elbow)}V{n(centre)}H{n(node_x)}"
        c.path(d, stroke="line-mid", sw=1.5, cls="edge")
        rules.append(f".r{i}{{offset-path:path('{d}')}}")
        c.raw(f'<circle class="rec r{i} {record}" r="3"/><circle class="rec r{i} late {record}" r="3"/>')
    c.css(FLOW + "".join(rules) + ".late{animation-delay:-1.8s}" + REDUCED)

    c.rect(src_x + 0.5, mid - src_h / 2 + 0.5, src_w - 1, src_h - 1, fill="window", stroke="blue", cls="node")
    c.circle(src_x + 13, mid, 3.5, "d-blue")
    _text(c, src_x + 22, mid + 4, source, max_width=src_w - 26, font=MONO, size=11.5, fill="ink-muted")

    for (top, node_height), (node, items) in zip(boxes, groups.items()):
        label, dot = labels[node]
        c.rect(node_x + 0.5, top + 0.5, node_w - 1, node_height - 1, fill="window", stroke="line-mid", cls="node")
        c.circle(node_x + 15, top + 14, 3.5, dot)
        _text(c, node_x + 25, top + 18, label, max_width=node_w - 37, font=MONO, size=11.5, fill="ink-muted")
        for j, fact in enumerate(items):
            _value_and_label(c, node_x + 15, top + 37 + j * 16, fact["value"], fact["label"],
                             max_width=node_w - 27, value_size=12.5, label_font=SANS, label_size=12.5, gap=5,
                             tracking=0)

    _dock(c, total, [{"text": name, "fill": "ink-faint", "dot": dot} for name, dot in (
        ("source", "d-blue"), ("staging", "d-teal"), ("mart", "d-amber"), ("exposure", "d-green"))])
    return c.render(), alt


# ── experience ─────────────────────────────────────────────────────────────

def experience(role: dict, height: int | None = None) -> Result:
    total = max(150, height or 0)
    alt = (f"{role['role']} at {role['employer']}, {role['span']} ({role['tenure']}). "
           f"{role['highlight_value']} {_sentence(role['highlight_label'])}")
    c = pane(W, total, file=f"experience/{role['file']}", dot="d-teal", note=role["tenure"], title=alt)
    span = _text(c, W - PAD, 61, role["span"], max_width=170, font=MONO, size=10.5, fill="ink-low", anchor="end")
    _text(c, PAD, 61, role["role"], max_width=INNER - span - 12, size=15.5, weight=600, fill="ink-bright")
    _text(c, PAD, 81, role["employer"], max_width=INNER, size=13, fill="ink-muted")
    c.line(PAD, 93.5, W - PAD, 93.5, "line-soft")
    _value_and_label(c, PAD, 124, role["highlight_value"], role["highlight_label"], max_width=INNER, value_size=22)
    return c.render(), alt


# ── projects ───────────────────────────────────────────────────────────────

def project(p: dict, today: date | None = None, height: int | None = None) -> Result:
    total = max(234, height or 0)
    summary = T.wrap(p["summary"], SANS, 13, 400, INNER, max_lines=3)
    tools = [tool for tool in (_clean(p.get(f"stack_{i}")) for i in (1, 2, 3)) if tool]
    metric_value, metric_label = _clean(p.get("metric_value")), _clean(p.get("metric_label"))
    commit = _day(p.get("last_commit_date"))
    other_year = bool(commit and today and commit.year != today.year)
    stat = f"last commit {f'{commit:%b %Y}' if other_year else _short(commit)}" if commit else ""

    alt = " ".join(filter(None, [
        f"{p['name']}: {_sentence(p['summary'])}",
        _sentence(f"{metric_value} {metric_label}") if metric_value else "",
        f"Built with {', '.join(tools)}." if tools else "",
        _sentence(_upper_first(_clean(p["note"]).replace("↗", "").strip())),
        f"Last commit {f'{commit:%B %Y}' if other_year else _long(commit)}." if commit else "",
    ]))

    c = pane(W, total, file=f"projects/{p['file']}", dot="d-amber", note=_clean(p["note"]), title=alt)
    _text(c, PAD, 63, p["name"], max_width=INNER, size=18, weight=600, fill="ink-bright", tracking=-0.2)
    for i, line in enumerate(summary):
        c.text(PAD, 84 + i * 19.5, line, size=13, fill="ink-muted")
    c.line(PAD, 136.5, W - PAD, 136.5, "line-soft")
    if metric_value:
        _value_and_label(c, PAD, 166, metric_value, metric_label, max_width=INNER, value_size=22)

    foot = total - 33
    limit = float(W - PAD)
    if stat:
        limit -= c.text(W - PAD, foot + 13.5, stat, font=MONO, size=10, fill="ink-low", anchor="end") + 10
    _chips(c, foot, tools, limit)
    return c.render(), alt


def more_projects(count: int, live: int, site_url: str, height: int | None = None) -> Result:
    total = max(234, height or 0)
    site = re.sub(r"^https?://(www\.)?", "", site_url).rstrip("/")
    heading = f"All {_count_word(count)}, with the full write-ups"
    body = "Each case study has the problem, the approach and the numbers."
    if live:
        body += f" {_count_word(live).capitalize()} of them {'is' if live == 1 else 'are'} live to try."
    alt = f"{heading} on {site}. {body}"

    c = pane(W, total, file="→ portfolio", dot="d-green", note="exposure", title=alt)
    _text(c, PAD, 63, heading, max_width=INNER, size=18, weight=600, fill="ink-bright", tracking=-0.2)
    for i, line in enumerate(T.wrap(body, SANS, 13, 400, INNER, max_lines=3)):
        c.text(PAD, 84 + i * 19.5, line, size=13, fill="ink-muted")
    c.line(PAD, 136.5, W - PAD, 136.5, "line-soft")
    _text(c, PAD, 165, f"{site} →", max_width=INNER, size=19, weight=600, fill="blue", tracking=-0.2)
    _chips(c, total - 33, [f"{count} case studies"] + ([f"{live} live"] if live else []), W - PAD)
    return c.render(), alt


# ── skills ─────────────────────────────────────────────────────────────────

def _tool_lines(tools: list[str], width: float) -> list[str]:
    """Wrap between tools, never inside one."""
    lines, current = [], ""
    for tool in tools:
        candidate = f"{current} · {tool}" if current else tool
        if current and T.measure(candidate, SANS, 13) > width:
            lines.append(current)
            current = tool
        else:
            current = candidate
    if current:
        lines.append(current)
    return [T.fit(line, SANS, 13, 400, width) for line in lines]


def skills(domains: list[dict], label: str, height: int | None = None) -> Result:
    blocks = [(domain, _tool_lines([t for t in domain["tools"].split(" · ") if t], INNER)) for domain in domains]
    natural = TAB_H + 16 + sum(28 + max(len(lines) - 1, 0) * 19.5 + 19 for _, lines in blocks) - 13 + 14
    total = max(math.ceil(natural), height or 0)
    count = sum(int(domain["tool_count"]) for domain in domains)
    alt = "Skills. " + " ".join(
        f"{domain['domain'].upper()}: {domain['tools'].replace(' · ', ', ')}." for domain in domains
    )

    c = pane(W, total, file=f"skills/ {label}", dot="d-teal", note=f"{count} tools", title=alt)
    y = TAB_H + 16.0
    for domain, lines in blocks:
        c.circle(PAD + 3.5, y + 5.5, 3.5, _ACCENTS.get(domain["accent"], "d-blue"))
        _text(c, PAD + 15, y + 9, domain["domain"].upper(), max_width=INNER - 15, font=MONO, size=10.5, weight=500,
              fill="ink-faint", tracking=1.4)
        for j, line in enumerate(lines):
            c.text(PAD, y + 28 + j * 19.5, line, size=13, fill="ink-dim")
        y += 28 + max(len(lines) - 1, 0) * 19.5 + 19
    return c.render(), alt


# ── how the page is built ──────────────────────────────────────────────────

_COLUMNS = {"source": (14, 88), "staging": (124, 44), "mart": (208, 108), "exposure": (340, 54)}
_LAYER_DOT = {"source": "d-blue", "staging": "d-teal", "mart": "d-amber", "exposure": "d-green"}


def _group_of(layer: str, label: str) -> str:
    if layer == "source":
        return label.split(".")[0]
    match = re.match(r"stg_([^_]+)__", label)
    return match.group(1) if match else ""


def _short_label(layer: str, label: str) -> str:
    if layer == "source":
        return label.split(".")[-1]
    if layer == "exposure":
        return "README" if label.lower().endswith("readme") else label
    return re.sub(r"^(mart|stg)_", "", label)


def pipeline_lineage(lineage: Lineage, run: RunInfo, height: int | None = None) -> Result:
    layers: dict[str, list] = defaultdict(list)
    for node in lineage.nodes:
        layers[node.layer].append(node)
    parents, children = defaultdict(list), defaultdict(list)
    for src, dst in lineage.edges:
        parents[dst].append(src)
        children[src].append(dst)

    # Stack each column from 0; `captions` are the group names above source groups.
    box_h = {"source": 16, "staging": 7, "mart": 15, "exposure": 22}
    pitch = {"source": 20, "staging": 11, "mart": 19, "exposure": 28}

    def stack(layer: str, nodes: list) -> tuple[dict[str, float], list[tuple[str, float]], float]:
        offsets, captions, y, previous = {}, [], 0.0, None
        for node in nodes:
            group = _group_of(layer, node.label)
            if layer in ("source", "staging") and group != previous:
                y += 8 if previous is not None else 0
                if layer == "source":
                    captions.append((group, y))
                    y += 13
                previous = group
            offsets[node.id] = y
            y += pitch[layer]
        return offsets, captions, max(y - (pitch[layer] - box_h[layer]), 0.0)

    stacks = {layer: stack(layer, layers[layer]) for layer in ("source", "staging", "exposure")}
    # marts sit near the staging models they read from, so fewer edges cross
    staging_at = stacks["staging"][0]

    def reads_from(node) -> tuple[float, str]:
        seen = [staging_at[parent] for parent in parents[node.id] if parent in staging_at]
        return (sum(seen) / len(seen) if seen else math.inf, node.label)

    stacks["mart"] = stack("mart", sorted(layers["mart"], key=reads_from))

    top = TAB_H + 30
    natural = top + max(max(col[2] for col in stacks.values()), 60) + 14 + DOCK_H
    total = max(math.ceil(natural), height or 0)
    area = total - DOCK_H - 14 - top

    counts = {layer: len(layers[layer]) for layer in _COLUMNS}
    alt = (f"How this page is built: {counts['source']} sources, {counts['staging']} staging models, "
           f"{counts['mart']} marts and the README, joined by {len(lineage.edges)} dependencies. "
           f"Last dbt build: {run.tests_passed} tests passed in {run.elapsed_s:.1f}s. Runs {SCHEDULE.replace(' ·', ' at')}.")
    note = f"run #{run.run_number} ✓" if run.run_number.isdigit() else "local run ✓"
    c = pane(W, total, file="profile_pipeline", dot="d-green", note=note, dock=True, title=alt)

    place: dict[str, tuple[float, float, float, float]] = {}
    shift = {layer: top + (area - stacks[layer][2]) / 2 for layer in stacks}
    for layer, (offsets, _, _) in stacks.items():
        x, width = _COLUMNS[layer]
        for node_id, offset in offsets.items():
            place[node_id] = (x, shift[layer] + offset, width, box_h[layer])

    def curve(a: str, b: str) -> str:
        ax, ay, aw, ah = place[a]
        bx, by, _, bh = place[b]
        x1, y1, y2 = ax + aw, ay + ah / 2, by + bh / 2
        middle = (x1 + bx) / 2
        return f"C{n(middle)} {n(y1)} {n(middle)} {n(y2)} {n(bx)} {n(y2)}"

    def start(a: str) -> str:
        ax, ay, aw, ah = place[a]
        return f"M{n(ax + aw)} {n(ay + ah / 2)}"

    for src, dst in lineage.edges:
        if src in place and dst in place:
            c.path(start(src) + curve(src, dst), stroke="line-mid", cls="edge")

    # a few records walk the graph from a source to the README
    starts = []
    for node in layers["source"]:
        group = _group_of("source", node.label)
        if group not in {g for g, _ in starts}:
            starts.append((group, node.id))
    if layers["source"] and layers["source"][-1].id not in {node_id for _, node_id in starts}:
        starts.append(("", layers["source"][-1].id))
    rules, record = [], c.use_token("f", "blue")
    for i, (_, node_id) in enumerate(starts[:3]):
        d, here = start(node_id), node_id
        while True:
            onward = [child for child in children[here] if child in place and place[child][0] > place[here][0]]
            if not onward:
                break
            d += curve(here, onward[0])
            here = onward[0]
            if any(child in place for child in children[here]):
                d += f"H{n(place[here][0] + place[here][2])}"
        rules.append(f".p{i}{{offset-path:path('{d}');animation-duration:5s;animation-delay:-{n(i * 1.7)}s}}")
        c.raw(f'<circle class="rec p{i} {record}" r="2.5"/>')
    c.css(FLOW + "".join(rules) + REDUCED)

    for layer, (x, width) in _COLUMNS.items():
        if not layers[layer]:
            continue
        used = c.text(x, TAB_H + 19, layer.upper(), font=MONO, size=9, fill="ink-low", tracking=1.4)
        if counts[layer] > 1:
            c.text(x + used + 6, TAB_H + 19, str(counts[layer]), font=MONO, size=9, fill="ink-faint")
    for group, offset in stacks["source"][1]:
        _text(c, _COLUMNS["source"][0], shift["source"] + offset + 8, group, max_width=_COLUMNS["source"][1],
              font=MONO, size=8, fill="ink-low")

    for node in lineage.nodes:
        if node.id not in place:
            continue
        x, y, width, box = place[node.id]
        stroke = "green" if node.layer == "exposure" else "line-mid"
        c.rect(x + 0.5, y + 0.5, width - 1, box - 1, fill="window", stroke=stroke, cls="node")
        if node.layer == "staging":
            c.circle(x + 6, y + box / 2, 1.8, _LAYER_DOT[node.layer])
            continue
        c.circle(x + 8, y + box / 2, 2.5, _LAYER_DOT[node.layer])
        size, weight, fill = (9.5, 500, "ink") if node.layer == "exposure" else (8.8, 400, "ink-muted")
        _text(c, x + 15, y + box / 2 + size * 0.36, _short_label(node.layer, node.label), max_width=width - 18,
              font=MONO, size=size, weight=weight, fill=fill)

    _dock(c, total, [{"text": "dbt build", "fill": "green"},
                     {"text": f"{run.tests_passed} tests passed · {run.elapsed_s:.1f}s", "fill": "ink-faint",
                      "drop": 1}], (SCHEDULE, "ink-faint"))
    return c.render(), alt


# ── activity ───────────────────────────────────────────────────────────────

def activity(grid: list[dict], summary: dict, languages: list[dict], height: int | None = None) -> Result:
    by_row: dict[int, list[dict]] = defaultdict(list)
    for cell in grid:
        by_row[int(cell["row_position"])].append(cell)
    ordered = [sorted(cells, key=lambda cell: cell["day"]) for _, cells in sorted(by_row.items())]
    repos = [cells for cells in ordered if not _flag(cells[0]["is_total"])]
    totals = [cells for cells in ordered if _flag(cells[0]["is_total"])]

    # the language legend flows onto as many lines as it needs
    legend: list[list[tuple[str, str, float]]] = [[]]
    x = 0.0
    for i, language in enumerate(languages):
        label = f"{language['language']} {language['pct']}%"
        item = 11 + T.measure(label, MONO, 10)
        if legend[-1] and x + item > INNER:
            legend.append([])
            x = 0.0
        legend[-1].append((label, _BAR_COLOURS[i % len(_BAR_COLOURS)], x))
        x += item + 14

    head = TAB_H + 24
    rows_top = head + 9
    y = rows_top + len(repos) * 15
    divider = y + 3 if repos and totals else None
    total_top = y + 10 if divider else y
    y = total_top + len(totals) * 15
    numbers = y + 30
    y = numbers + 15
    bar = y + 16
    if languages:
        y = bar + 6 + 16 + (len(legend) - 1) * 15
    natural = y + 14 + DOCK_H
    total = max(natural, height or 0)
    slack = total - natural  # shared between the gap above the numbers and the gap above the languages

    start_day, end_day = _day(summary["window_start"]), _day(summary["window_end"])
    contributions = f"{int(summary['contributions_12mo']):,}"
    commits = [(cells[0]["label"], sum(int(cell["commits"]) for cell in cells)) for cells in repos]
    everything = sum(int(cell["commits"]) for cells in totals for cell in cells)
    alt = " ".join(filter(None, [
        f"My commits per day in public repos over the last 28 days, {_long(start_day)} to {_long(end_day)}:",
        (", ".join(f"{label} {count}" for label, count in commits) + ".") if commits else "none.",
        f"All activity in that time: {everything:,} contribution{'' if everything == 1 else 's'}." if totals else "",
        f"{contributions} contributions in the last 12 months, a {summary['current_streak_days']}-day streak, "
        f"{summary['repos_active_28d']} repos active.",
        ("Languages: " + ", ".join(f"{l['language']} {l['pct']}%" for l in languages) + ".") if languages else "",
    ]))

    c = pane(W, total, file="mart_activity", dot="d-amber", note=f"COMPILED · {len(grid)} rows", dock=True, title=alt)
    cells_x = PAD + 106
    c.text(PAD, head, "REPO", font=MONO, size=9.5, fill="ink-low", tracking=1.2)
    c.text(cells_x + 27 * 9.5 + 8, head, "LAST 28 DAYS →", font=MONO, size=9.5, fill="ink-low", tracking=1.2,
           anchor="end")

    def draw_row(cells: list[dict], top: float, fill: str) -> None:
        _text(c, PAD, top + 10.5, cells[0]["label"], max_width=100, font=MONO, size=10.5, fill=fill)
        for i, cell in enumerate(cells):
            level = min(max(int(cell["level"]), 0), 4)
            c.rect(cells_x + i * 9.5, top + 3, 8, 8, fill=f"act{level}", cls="cell")

    for i, cells in enumerate(repos):
        draw_row(cells, rows_top + i * 15, "ink-muted")
    if divider:
        c.line(PAD, divider + 0.5, W - PAD, divider + 0.5, "line-soft")
    for i, cells in enumerate(totals):
        draw_row(cells, total_top + i * 15, "ink-faint")

    x = float(PAD)
    for value, label in ((contributions, "contributions · 12 mo"), (_clean(summary["current_streak_days"]), "day streak"),
                         (_clean(summary["repos_active_28d"]), "repos active · 28 d")):
        used = c.text(x, numbers + slack / 2, value, size=20, weight=600, fill="ink-bright", tracking=-0.3)
        used = max(used, c.text(x, numbers + slack / 2 + 15, label, font=MONO, size=10, fill="ink-faint"))
        x += used + 22

    if languages:
        x = float(PAD)
        for i, language in enumerate(languages):
            width = INNER * int(language["pct"]) / 100
            c.rect(x, bar + slack, max(width - 1, 0.5), 6, fill=_BAR_COLOURS[i % len(_BAR_COLOURS)])
            x += width
        for j, line in enumerate(legend):
            for label, colour, offset in line:
                baseline = bar + slack + 6 + 16 + j * 15
                c.circle(PAD + offset + 3, baseline - 3.5, 3, colour)
                _text(c, PAD + offset + 11, baseline, label, max_width=INNER - offset - 11, font=MONO, size=10,
                      fill="ink-faint")

    _dock(c, total, [{"text": f"{_short(start_day)} → {_short(end_day)}", "fill": "ink-faint"}],
          ("my commits · all: contributions", "ink-faint"))
    return c.render(), alt


# ── buttons ────────────────────────────────────────────────────────────────

def button(label: str, primary: bool = False) -> Result:
    width = math.ceil(T.measure(label, MONO, 11, 500, tracking=1.2)) + 34
    c = Canvas(width, 34, label)
    if primary:
        c.rect(0, 0, width, 34, fill="d-blue")
    else:
        c.rect(0, 0, width, 34, fill="window")
        c.rect(0.5, 0.5, width - 1, 33, stroke="line-mid")
    c.text(width / 2, 21, label, font=MONO, size=11, weight=500, fill="on-accent" if primary else "ink-muted",
           anchor="middle", tracking=1.2)
    return c.render(), label
