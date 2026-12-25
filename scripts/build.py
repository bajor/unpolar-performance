"""Build the site: wrap each page of src/ in the layout, draw charts from data/charts.json,
and inline conceptual diagrams from src/diagrams/*.svg + data/diagrams.json.

Usage:
  python3 scripts/build.py          write site/
  python3 scripts/build.py --check  fail when site/ differs from what src/ and data/ produce,
                                    or when src/plan-a4.pdf was made from another A4 page

The owner's plan (data/plan.json) is also written as plan-notatki.html, to paste
into Apple Notes, and plan-a4.html, to print; `make pdf` prints the latter to
src/plan-a4.pdf with headless Chromium and records the page's SHA-256 beside it.
"""

import filecmp
import hashlib
import html
import json
import re
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import plan as plan_pages
import progress

ROOT = Path(__file__).resolve().parent.parent
SRC, DATA, SITE = ROOT / "src", ROOT / "data", ROOT / "site"
DIAGRAMS_DIR = SRC / "diagrams"
CHART_MARKER = re.compile(r"<!-- chart:([a-z0-9-]+) -->")
DIAGRAM_MARKER = re.compile(r"<!-- diagram:([a-z0-9-]+) -->")
REPORTS_MARKER = "<!-- reports -->"
PLAN_MARKER = "<!-- plan -->"
PROGRESS_MARKER = "<!-- progress -->"
SYNC_MANIFEST_SKILLS = ("refresh-limits", "sync-engine-architecture")
HEX_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
SVG_ID_RE = re.compile(r'\bid="([^"]+)"')
REPORTS = ROOT / "reports"
# The R1 repositories whose perf-report skills write here (gate PERF-12 of the architecture).
# The training repository joins in R4 for open model tuning on public datasets (architecture ADR-0081).
REPORT_REPOS = ("unpolar", "unpolar-inference")
NOTES_PAGE, A4_PAGE, A4_PDF = "plan-notatki.html", "plan-a4.html", "plan-a4.pdf"
PDF_DIGEST = A4_PDF + ".sha256"  # in src/: the SHA-256 of the plan-a4.html the PDF was printed from
REPO_FILES = "https://github.com/bajor/unpolar-performance/blob/main/"
REPORT_CHART_LINK_RE = re.compile(r"!\[([^\]]*)\]\((charts/[^)\s]+\.svg)\)")
TITLE_MARKER = re.compile(r"\A<!-- title: (.+?) -->\n")
# SVG geometry: every chart is 700 units wide, as the ipad-review-export figures.
WIDTH, LEFT, RIGHT = 700, 20, 680
ROW_HEIGHT = 120
NBSP = " "  # narrow no-break space, the Polish thousands separator


def number(value: float) -> str:
    """Polish notation: 1 048,6 and 0,39."""
    text = f"{value:,.2f}".rstrip("0").rstrip(".") if value % 1 else f"{value:,.0f}"
    return text.replace(",", "_").replace(".", ",").replace("_", NBSP)


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def defs(prefix: str) -> str:
    return (f'<defs><pattern id="{prefix}-hatch" width="6" height="6" patternUnits="userSpaceOnUse" '
            f'patternTransform="rotate(45)"><line class="hatchline" x1="0" y1="0" x2="0" y2="6"/></pattern>'
            f'<pattern id="{prefix}-dots" width="5" height="5" patternUnits="userSpaceOnUse">'
            f'<circle class="dotfill" cx="2.5" cy="2.5" r="0.9"/></pattern></defs>')


def label(x: float, y: float, text: str, anchor: str = "middle", cls: str = "") -> str:
    attr = f' class="{cls}"' if cls else ""
    return f'<text{attr} x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}">{esc(text)}</text>'


def anchor_for(x: float) -> str:
    return "start" if x < LEFT + 60 else "end" if x > RIGHT - 60 else "middle"


def budget_row(row: dict, top: float) -> str:
    """One bar on its own scale: hatched use, dashed extra, thick limit, dashed marks."""
    scale = (RIGHT - LEFT) / row["max"]
    at = lambda v: LEFT + v * scale  # noqa: E731
    bar_y = top + 42
    out = [label(LEFT, top + 12, row["title"], "start", "title"),
           f'<rect class="track" x="{LEFT}" y="{bar_y}" width="{RIGHT - LEFT}" height="22"/>']
    if "extra" in row:
        out.append(f'<rect class="extra" x="{at(row["used"]):.1f}" y="{bar_y}" '
                   f'width="{(row["extra"] - row["used"]) * scale:.1f}" height="22"/>')
    out.append(f'<rect class="used" x="{LEFT}" y="{bar_y}" width="{row["used"] * scale:.1f}" height="22"/>')
    for mark in row.get("marks", []):
        x = at(mark["value"])
        out.append(f'<line class="mark" x1="{x:.1f}" y1="{bar_y - 6}" x2="{x:.1f}" y2="{bar_y + 28}"/>')
    limit = at(row["limit"]["value"])
    out.append(f'<line class="limit" x1="{limit:.1f}" y1="{bar_y - 6}" x2="{limit:.1f}" y2="{bar_y + 28}"/>')
    for item in [row["limit"], *row.get("marks", [])]:
        x = at(item["value"])
        out.append(label(x, bar_y - 10, item["label"], item.get("anchor", anchor_for(x)), "muted"))
    for item in row.get("below", []):
        x = at(item["value"])
        out.append(label(x, bar_y + 44, item["label"], item.get("anchor", anchor_for(x)), "muted"))
    return "".join(out)


def budget(spec: dict) -> tuple[str, int]:
    rows = spec["rows"]
    body = "".join(budget_row(row, 8 + i * ROW_HEIGHT) for i, row in enumerate(rows))
    height = 8 + len(rows) * ROW_HEIGHT
    legend = "kreskowanie: zmierzone · gruba linia: limit lub budżet · przerywana: inne punkty odniesienia"
    return body + label(LEFT, height + 4, legend, "start", "muted"), height + 14


def lines(spec: dict) -> tuple[str, int]:
    """Series over a shared x axis, told apart by dash style and a label at the line's end."""
    top, bottom, plot_left, plot_right = 16, 236, 70, 600
    xs, y_max = spec["x"]["values"], spec["y"]["max"]
    px = lambda v: plot_left + (v - xs[0]) / (xs[-1] - xs[0]) * (plot_right - plot_left)  # noqa: E731
    py = lambda v: bottom - min(v, y_max) / y_max * (bottom - top)  # noqa: E731
    out = []
    for tick in spec["y"]["ticks"]:
        out.append(f'<line class="grid" x1="{plot_left}" y1="{py(tick):.1f}" x2="{plot_right}" y2="{py(tick):.1f}"/>')
        out.append(label(plot_left - 6, py(tick) + 4, number(tick), "end", "muted"))
    for value in xs:
        out.append(label(px(value), bottom + 18, number(value), "middle", "muted"))
    out.append(f'<line class="axis" x1="{plot_left}" y1="{bottom}" x2="{plot_right}" y2="{bottom}"/>')
    for hline in spec.get("hlines", []):
        y = py(hline["value"])
        out.append(f'<line class="limit" x1="{plot_left}" y1="{y:.1f}" x2="{plot_right}" y2="{y:.1f}"/>')
        out.append(label(plot_left + 6, y - 6, hline["label"], "start"))
    for series in spec["series"]:
        points = [(px(x), py(y)) for x, y in zip(xs, series["values"]) if y is not None]
        path = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
        out.append(f'<polyline class="line {series.get("style", "")}" points="{path}"/>')
        out.extend(f'<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="3"/>' for x, y in points)
        end_x, end_y = points[-1]
        out.append(label(min(end_x + 6, plot_right + 6), end_y + 4 + series.get("nudge", 0), series["name"], "start"))
    out.append(label((plot_left + plot_right) / 2, bottom + 38, spec["x"]["label"], "middle", "muted"))
    out.append(label(plot_left - 6, top - 4, spec["y"]["label"], "start", "muted"))
    return "".join(out), bottom + 46


def stack(spec: dict) -> tuple[str, int]:
    """Horizontal stacked bars on one scale, segments told apart by fill pattern."""
    scale = (RIGHT - LEFT) / spec["max"]
    out, y = [], 8
    for row in spec["rows"]:
        out.append(label(LEFT, y + 12, row["label"], "start", "title"))
        x = LEFT
        for part in row["parts"]:
            width = part["value"] * scale
            out.append(f'<rect class="seg{part["fill"]}" x="{x:.1f}" y="{y + 20}" width="{width:.1f}" height="22"/>')
            if part.get("text"):
                out.append(label(x + width / 2, y + 58, part["text"], "middle", "muted"))
            x += width
        if row.get("total"):
            out.append(label(min(x + 6, RIGHT), y + 36, row["total"], "start" if x + 60 < RIGHT else "end"))
        y += 76
    for mark in spec.get("marks", []):
        mx = LEFT + mark["value"] * scale
        cls = "limit" if mark.get("limit") else "mark"
        out.append(f'<line class="{cls}" x1="{mx:.1f}" y1="14" x2="{mx:.1f}" y2="{y - 8}"/>')
        out.append(label(mx, y + 6, mark["label"], mark.get("anchor", anchor_for(mx)), "muted"))
    key = " · ".join(f'{k["fill_name"]}: {k["text"]}' for k in spec["key"])
    out.append(label(LEFT, y + 26, key, "start", "muted"))
    return "".join(out), y + 34


def bars(spec: dict) -> tuple[str, int]:
    """One labelled bar per row on one scale; a value past the axis is cut at its end and says so."""
    start, end = LEFT + spec.get("label_width", 250), RIGHT - spec.get("value_width", 80)
    scale = (end - start) / spec["max"]
    out, y = [], 6
    for row in spec["rows"]:
        width = min(row["value"], spec["max"]) * scale
        out.append(label(LEFT, y + 16, row["label"], "start"))
        out.append(f'<rect class="seg{row.get("fill", 0)}" x="{start}" y="{y + 4}" width="{width:.1f}" height="16"/>')
        if "value_width" in spec:
            out.append(label(end + 10, y + 16, row["text"], "start", "muted"))
        elif row["value"] > spec["max"]:
            out.append(label(end - 6, y + 16, row["text"], "end"))
        else:
            out.append(label(start + width + 6, y + 16, row["text"], "start", "muted"))
        y += 28
    for mark in spec.get("marks", []):
        mx = start + mark["value"] * scale
        out.append(f'<line class="{"limit" if mark.get("limit") else "mark"}" x1="{mx:.1f}" y1="2" '
                   f'x2="{mx:.1f}" y2="{y + 2}"/>')
        out.append(label(mx, y + 18, mark["label"], mark.get("anchor", "middle"), "muted"))
    if spec.get("key"):
        out.append(label(LEFT, y + 40, spec["key"], "start", "muted"))
    return "".join(out), y + (48 if spec.get("key") else 26)


def trend(spec: dict) -> tuple[str, int]:
    """Unified R1 -> R2 timeline trend chart with repeat noise band and ENG-05 switch marker."""
    top, bottom, plot_left, plot_right = 24, 224, 66, 672
    labels = spec["labels"]
    n = len(labels)
    y_max = spec["y_max"]
    if y_max <= 0:
        raise ValueError(f"trend chart y_max must be positive, got {y_max}")
    px = lambda i: plot_left + (i / max(n - 1, 1)) * (plot_right - plot_left)  # noqa: E731
    py = lambda v: bottom - min(max(v, 0), y_max) / y_max * (bottom - top)  # noqa: E731
    out = []
    for tick in spec["y_ticks"]:
        out.append(f'<line class="grid" x1="{plot_left}" y1="{py(tick):.1f}" x2="{plot_right}" y2="{py(tick):.1f}"/>')
        out.append(label(plot_left - 6, py(tick) + 4, number(tick), "end", "muted"))
    out.append(f'<line class="axis" x1="{plot_left}" y1="{bottom}" x2="{plot_right}" y2="{bottom}"/>')
    for i, lbl in enumerate(labels):
        out.append(label(px(i), bottom + 18, lbl, "middle", "muted"))
    if "noise_band" in spec:
        nb = spec["noise_band"]
        y_hi, y_lo = py(nb["high"]), py(nb["low"])
        out.append(f'<rect class="band" x="{plot_left}" y="{y_hi:.1f}" width="{plot_right - plot_left:.1f}" height="{max(y_lo - y_hi, 2):.1f}"/>')
        out.append(label(plot_right - 4, y_hi - 5, nb["label"], "end", "muted"))
    switch_idx = spec.get("switch_index")
    if switch_idx is not None and n >= 2 and 0 <= switch_idx <= n - 1:
        sx = px(switch_idx)
        out.append(f'<line class="limit" x1="{sx:.1f}" y1="{top - 4}" x2="{sx:.1f}" y2="{bottom}"/>')
        lx = min(max(sx, plot_left + 165), plot_right - 125)
        out.append(label(lx, top - 10, spec.get("switch_label", "przełączenie ENG-05 (R1 → R2)"), "middle", "title"))
    for series in spec["series"]:
        pts = [(px(i), py(v)) for i, v in zip(range(n), series["values"]) if v is not None]
        if len(pts) >= 2:
            path = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
            out.append(f'<polyline class="line {series.get("style", "")}" points="{path}"/>')
        out.extend(f'<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="3.5"/>' for x, y in pts)
    out.append(label(plot_left, top - 10, spec["y_label"], "start", "muted"))
    out.append(label(LEFT, bottom + 40, spec["key"], "start", "muted"))
    return "".join(out), bottom + 50


RENDERERS = {"budget": budget, "lines": lines, "stack": stack, "bars": bars, "trend": trend}


def figure(chart_id: str, spec: dict) -> str:
    prefix = f"c-{chart_id}"
    body, height = RENDERERS[spec["type"]](spec)
    svg = (f'<svg viewBox="0 0 {WIDTH} {height}" role="img" aria-label="{esc(spec["alt"])}">'
           f'{defs(prefix)}{body}</svg>')
    svg = re.sub(r'class="(used|seg0)"', lambda m: f'class="{m.group(1)}" fill="url(#{prefix}-hatch)"', svg)
    svg = svg.replace('class="seg3"', f'class="seg3" fill="url(#{prefix}-dots)"')
    return f'<figure class="chart" id="{chart_id}">{svg}<figcaption>{spec["caption"]}</figcaption></figure>'


def _report_charts(lines: list[str]) -> list[tuple[str, str]]:
    """Extract deduplicated (label, relative_path) chart links outside fenced code blocks."""
    charts: list[tuple[str, str]] = []
    seen: set[str] = set()
    in_fence = False
    fence_char = "`"
    fence_len = 3
    fence_open_re = re.compile(r"^\s{0,3}(`{3,}|~{3,})(.*)$")
    for line in lines:
        if in_fence:
            stripped = line.lstrip(" ")
            tail = stripped.rstrip()
            if len(line) - len(stripped) <= 3 and len(tail) >= fence_len and set(tail) == {fence_char}:
                in_fence = False
            continue
        open_match = fence_open_re.match(line)
        if open_match and not (open_match.group(1)[0] == "`" and "`" in open_match.group(2)):
            in_fence = True
            fence_char, fence_len = open_match.group(1)[0], len(open_match.group(1))
            continue
        for match in REPORT_CHART_LINK_RE.finditer(line):
            alt, rel = match.group(1).strip(), match.group(2).strip()
            if rel in seen:
                continue
            seen.add(rel)
            charts.append((alt or Path(rel).stem, rel))
    return charts


def reports_list(reports: Path) -> str:
    """One list per repository, newest report first, linking each report and its charts on GitHub."""
    out = []
    for repo in REPORT_REPOS:
        files = sorted((reports / repo).glob("*.md"), reverse=True)
        out.append(f'<h3 id="r-{repo}"><code>{repo}</code></h3>')
        if not files:
            out.append("<p>Jeszcze brak raportów.</p>")
            continue
        items = []
        for report in files:
            lines = report.read_text(encoding="utf-8").splitlines()
            title = lines[0].lstrip("#").strip() if lines and lines[0].startswith("# ") else report.stem
            link = f'<a href="{REPO_FILES}reports/{repo}/{report.name}">{esc(title)}</a>'
            charts = _report_charts(lines)
            if charts:
                chart_links = ", ".join(
                    f'<a href="{REPO_FILES}reports/{repo}/{rel}">{esc(chart_label)}</a>'
                    for chart_label, rel in charts
                )
                items.append(f"<li>{link} — wykresy: {chart_links}</li>")
            else:
                items.append(f"<li>{link}</li>")
        out.append("<ul>" + "".join(items) + "</ul>")
    return "\n".join(out)


def progress_html(data: dict, cards: dict[str, str]) -> str:
    """The trajectory table, then a chart per metric of the measured steps."""
    figures = "".join(figure(chart_id, spec) for chart_id, spec in progress.charts(data).items())
    return progress.table(data=data, cards=cards) + figures


def prefix_svg_ids(svg_text: str, prefix: str) -> str:
    """Scope every id inside an inline conceptual SVG so multiple diagrams on one page never collide."""
    ids = set(SVG_ID_RE.findall(svg_text))
    if not ids:
        return svg_text
    mapping = {elem_id: (elem_id if elem_id.startswith(prefix) else f"{prefix}{elem_id}") for elem_id in ids}

    def repl_id(match: re.Match[str]) -> str:
        return f'id="{mapping[match.group(1)]}"'

    def repl_url(match: re.Match[str]) -> str:
        target = match.group(1)
        return f"url(#{mapping.get(target, target)})"

    def repl_href(match: re.Match[str]) -> str:
        attr, target = match.group(1), match.group(2)
        return f'{attr}="#{mapping.get(target, target)}"'

    def repl_labelledby(match: re.Match[str]) -> str:
        tokens = [mapping.get(tok, tok) for tok in match.group(1).split()]
        return f'aria-labelledby="{" ".join(tokens)}"'

    out = SVG_ID_RE.sub(repl_id, svg_text)
    out = re.sub(r"url\(#([^)]+)\)", repl_url, out)
    out = re.sub(r'\b(href|xlink:href)="#([^"]+)"', repl_href, out)
    out = re.sub(r'\baria-labelledby="([^"]+)"', repl_labelledby, out)
    return out


def diagram_figure(diagram_id: str, spec: dict, svg_text: str) -> str:
    """Validate and wrap one conceptual SVG from src/diagrams/<id>.svg inside a <figure class="diagram">."""
    cleaned = svg_text.strip()
    try:
        root = ET.fromstring(cleaned)
    except ET.ParseError as exc:
        raise SystemExit(f"diagram {diagram_id}: invalid SVG XML: {exc}") from exc
    if not root.tag.endswith("svg"):
        raise SystemExit(f"diagram {diagram_id}: root element must be <svg>, got {root.tag}")
    scoped = prefix_svg_ids(cleaned, f"d-{diagram_id}-")
    caption = spec.get("caption", "").strip()
    if not caption:
        raise SystemExit(f"diagram {diagram_id}: missing caption in data/diagrams.json")
    return f'<figure class="diagram" id="diag-{diagram_id}">{scoped}<figcaption>{caption}</figcaption></figure>'


def render_nav(pages: list[dict], current_file: str) -> str:
    """Render flat or grouped zero-JS navigation from data/pages.json."""
    here = ' class="here"'
    if not any("group" in p for p in pages):
        return "\n".join(
            f'<a href="{p["file"]}"{here if p["file"] == current_file else ""}>{esc(p["nav"])}</a>'
            for p in pages
        )
    groups: list[tuple[str, list[dict]]] = []
    index: dict[str, list[dict]] = {}
    for entry in pages:
        group_name = entry.get("group", "Inne")
        if group_name not in index:
            bucket: list[dict] = []
            index[group_name] = bucket
            groups.append((group_name, bucket))
        index[group_name].append(entry)
    rows = []
    for group_name, entries in groups:
        links = "".join(
            f'<a href="{p["file"]}"{here if p["file"] == current_file else ""}>{esc(p["nav"])}</a>'
            for p in entries
        )
        rows.append(
            f'<div class="nav-group"><span class="nav-label">{esc(group_name)}</span>'
            f'<span class="nav-links">{links}</span></div>'
        )
    return "\n".join(rows)


def page(
    name: str,
    text: str,
    pages: list[dict],
    charts: dict,
    meta: dict,
    extra: dict[str, str],
    reports: Path = REPORTS,
    diagrams: dict | None = None,
    diagrams_dir: Path = DIAGRAMS_DIR,
) -> str:
    match = TITLE_MARKER.match(text)
    if not match:
        raise SystemExit(f"{name}: first line must be <!-- title: ... -->")
    title, body = match.group(1), text[match.end():]
    missing = set(CHART_MARKER.findall(body)) - charts.keys()
    if missing:
        raise SystemExit(f"{name}: unknown chart {sorted(missing)}")
    body = CHART_MARKER.sub(lambda m: figure(m.group(1), charts[m.group(1)]), body)
    diagram_specs = diagrams or {}
    missing_diagrams = set(DIAGRAM_MARKER.findall(body)) - diagram_specs.keys()
    if missing_diagrams:
        raise SystemExit(f"{name}: unknown diagram {sorted(missing_diagrams)}")

    def render_diagram(match_obj: re.Match[str]) -> str:
        diag_id = match_obj.group(1)
        svg_path = diagrams_dir / f"{diag_id}.svg"
        if not svg_path.exists():
            raise SystemExit(f"{name}: missing diagram file {svg_path}")
        return diagram_figure(diag_id, diagram_specs[diag_id], svg_path.read_text(encoding="utf-8"))

    body = DIAGRAM_MARKER.sub(render_diagram, body)
    body = body.replace(REPORTS_MARKER, reports_list(reports))
    for marker, content in extra.items():
        body = body.replace(marker, content)
    nav = render_nav(pages, name)
    inf_sha = (meta.get("source_commits") or {}).get("unpolar-inference") or ""
    inf_short = inf_sha[:7] if inf_sha else "—"
    layout = (SRC / "_layout.html").read_text(encoding="utf-8")
    return (
        layout.replace("{{title}}", esc(title))
        .replace("{{nav}}", nav)
        .replace("{{body}}", body)
        .replace("{{as_of}}", esc(meta["as_of"]))
        .replace("{{source_commit}}", esc(meta["source_commit"]))
        .replace("{{inference_commit}}", esc(inf_short))
    )


def validate_meta(meta: dict) -> None:
    """Validate optional per-repository source_commits map in data/meta.json."""
    if "source_commits" not in meta:
        return
    sc = meta["source_commits"]
    if not isinstance(sc, dict):
        raise SystemExit("data/meta.json: source_commits must be a JSON object")
    for repo_name, sha in sc.items():
        if not isinstance(repo_name, str) or not repo_name.strip():
            raise SystemExit("data/meta.json: source_commits keys must be non-empty strings")
        if sha is not None and (not isinstance(sha, str) or not sha.strip()):
            raise SystemExit(f"data/meta.json: source_commits[{repo_name!r}] must be a non-empty SHA string or null")
    arch_full = sc.get("unpolar-architecture")
    arch_short = meta.get("source_commit", "")
    if isinstance(arch_full, str) and arch_short and not arch_full.startswith(arch_short):
        raise SystemExit(
            f"data/meta.json: source_commits['unpolar-architecture'] ({arch_full}) "
            f"does not start with source_commit ({arch_short})"
        )


def validate_sync_manifest(manifest: dict, pages: list[dict], diagrams: dict) -> None:
    """Validate data/sync-manifest.json page, diagram, skill, source, and commit integrity."""
    if manifest.get("version") != 1:
        raise SystemExit("data/sync-manifest.json: version must be 1")
    entries = manifest.get("entries")
    if not isinstance(entries, list):
        raise SystemExit("data/sync-manifest.json: entries must be a list")
    valid_pages = {f'src/{p["file"]}' for p in pages}
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise SystemExit(f"data/sync-manifest.json: entries[{idx}] must be an object")
        page_path = entry.get("page")
        if page_path not in valid_pages:
            raise SystemExit(f"data/sync-manifest.json: unknown page {page_path!r}")
        for diag_id in entry.get("diagrams", []):
            if diag_id not in diagrams:
                raise SystemExit(f"data/sync-manifest.json: unknown diagram {diag_id!r} in {page_path}")
        skill = entry.get("skill")
        if skill not in SYNC_MANIFEST_SKILLS:
            raise SystemExit(f"data/sync-manifest.json: invalid skill {skill!r} in {page_path}")
        sources = entry.get("sources")
        if not isinstance(sources, dict) or not sources:
            raise SystemExit(f"data/sync-manifest.json: non-empty sources map required in {page_path}")
        for repo, rel_paths in sources.items():
            if not isinstance(repo, str) or not isinstance(rel_paths, list) or not rel_paths:
                raise SystemExit(f"data/sync-manifest.json: invalid sources[{repo!r}] in {page_path}")
        commits = entry.get("verified_commits", {})
        if not isinstance(commits, dict):
            raise SystemExit(f"data/sync-manifest.json: verified_commits must be an object in {page_path}")
        for repo, sha in commits.items():
            if sha is not None and (not isinstance(sha, str) or not HEX_SHA_RE.match(sha)):
                raise SystemExit(
                    f"data/sync-manifest.json: verified_commits[{repo!r}] must be a 40-char lowercase hex SHA or null"
                )


def build(out: Path, reports: Path = REPORTS) -> None:
    pages = json.loads((DATA / "pages.json").read_text(encoding="utf-8"))
    charts = json.loads((DATA / "charts.json").read_text(encoding="utf-8"))
    diagrams_path = DATA / "diagrams.json"
    diagrams = json.loads(diagrams_path.read_text(encoding="utf-8")) if diagrams_path.exists() else {}
    meta = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
    validate_meta(meta)
    manifest_path = DATA / "sync-manifest.json"
    if manifest_path.exists():
        validate_sync_manifest(json.loads(manifest_path.read_text(encoding="utf-8")), pages, diagrams)
    owner_plan = json.loads((DATA / "plan.json").read_text(encoding="utf-8"))
    extra = {PLAN_MARKER: plan_pages.page_body(owner_plan),
             PROGRESS_MARKER: progress_html(json.loads((DATA / "progress.json").read_text(encoding="utf-8")), owner_plan["cards"])}
    used_charts: set[str] = set()
    used_diagrams: set[str] = set()
    out.mkdir(parents=True, exist_ok=True)
    for entry in pages:
        text = (SRC / entry["file"]).read_text(encoding="utf-8")
        used_charts |= set(CHART_MARKER.findall(text))
        used_diagrams |= set(DIAGRAM_MARKER.findall(text))
        (out / entry["file"]).write_text(
            page(entry["file"], text, pages, charts, meta, extra, reports=reports, diagrams=diagrams),
            encoding="utf-8",
        )
    unused_charts = charts.keys() - used_charts
    if unused_charts:
        raise SystemExit(f"charts defined but used on no page: {sorted(unused_charts)}")
    unused_diagrams = diagrams.keys() - used_diagrams
    if unused_diagrams:
        raise SystemExit(f"diagrams defined but used on no page: {sorted(unused_diagrams)}")
    if DIAGRAMS_DIR.exists():
        orphan_svgs = sorted(p.stem for p in DIAGRAMS_DIR.glob("*.svg") if p.stem not in diagrams)
        if orphan_svgs:
            raise SystemExit(f"diagram SVG files missing from data/diagrams.json: {orphan_svgs}")
    (out / NOTES_PAGE).write_text(plan_pages.notes_page(owner_plan), encoding="utf-8")
    (out / A4_PAGE).write_text(plan_pages.a4_page(owner_plan), encoding="utf-8")
    if (SRC / A4_PDF).exists():
        shutil.copyfile(SRC / A4_PDF, out / A4_PDF)
    shutil.copyfile(SRC / "style.css", out / "style.css")
    (out / ".nojekyll").write_text("", encoding="utf-8")


def stale_pdf(built: Path, src: Path = SRC) -> str | None:
    """Why src/plan-a4.pdf does not match the A4 page built now, or None when it does."""
    if not (src / A4_PDF).exists() or not (src / PDF_DIGEST).exists():
        return f"src/{A4_PDF} or its digest is missing: run make pdf"
    digest = hashlib.sha256((built / A4_PAGE).read_bytes()).hexdigest()
    if (src / PDF_DIGEST).read_text().strip() != digest:
        return f"src/{A4_PDF} was printed from another {A4_PAGE}: run make pdf"
    return None


def main(argv: list[str]) -> int:
    if argv == ["--check"]:
        with tempfile.TemporaryDirectory() as tmp:
            build(Path(tmp))
            names = sorted(p.name for p in Path(tmp).iterdir())
            stale = [n for n in names if not (SITE / n).exists() or not filecmp.cmp(Path(tmp) / n, SITE / n, shallow=False)]
            extra = sorted(p.name for p in SITE.iterdir() if p.name not in names)
            pdf_problem = stale_pdf(Path(tmp))
        if stale or extra:
            print(f"site/ is stale: rebuild with python3 scripts/build.py ({stale + extra})")
            return 1
        if pdf_problem:
            print(pdf_problem)
            return 1
        print(f"ok: site/ matches src/ and data/ ({len(names)} files)")
        return 0
    if argv:
        print(__doc__)
        return 2
    if SITE.exists():
        shutil.rmtree(SITE)
    build(SITE)
    print(f"built {SITE}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
