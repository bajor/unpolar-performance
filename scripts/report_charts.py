"""Render black-and-white SVG charts from reports/metrics/<repo>.csv.

Usage:
  python3 scripts/report_charts.py --repo <repo> [--reports-dir <path>]
"""

from __future__ import annotations

import argparse
import hashlib
import html
import re
import sys
from pathlib import Path

from report_schema import (
    DEFAULT_REPORTS_DIR,
    SUPPORTED_REPOS,
    parse_finite_float,
    parse_special_record_path,
    read_csv_rows,
)

GENERATOR_ID = "unpolar-performance/report_charts.py"
SVG_WIDTH = 700
SVG_HEIGHT = 280
PLOT_LEFT = 74
PLOT_RIGHT = 668
PLOT_TOP = 44
PLOT_BOTTOM = 216

SVG_STYLE = (
    "<style>"
    "svg{background:#ffffff;font-family:-apple-system,'Helvetica Neue',Helvetica,sans-serif;}"
    ".title{font-size:13px;font-weight:600;fill:#1c1b19;}"
    ".muted{font-size:11px;fill:#6f6b64;}"
    ".grid{stroke:#e4e1da;stroke-width:1;}"
    ".axis{stroke:#a9a49b;stroke-width:1;}"
    ".series{fill:none;stroke:#1c1b19;stroke-width:2;}"
    ".pt-normal{fill:#ffffff;stroke:#1c1b19;stroke-width:1.6;}"
    ".pt-regression{fill:#1c1b19;stroke:#1c1b19;stroke-width:1.2;}"
    ".pt-improvement{fill:#ffffff;stroke:#1c1b19;stroke-width:2.2;}"
    ".tag{font-size:10px;font-weight:600;fill:#1c1b19;}"
    "</style>"
)


def _slug(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return cleaned or "series"


def chart_filename(
    *, device_or_host: str, workload_or_command: str, metric: str, statistic: str
) -> str:
    """Return a deterministic, collision-free SVG filename for one metric series."""
    parts = [
        _slug(device_or_host)[:24],
        _slug(workload_or_command)[:28],
        _slug(metric)[:32],
        _slug(statistic)[:16],
    ]
    base = "--".join(p for p in parts if p)
    digest = hashlib.sha256(
        f"{device_or_host}\0{workload_or_command}\0{metric}\0{statistic}".encode()
    ).hexdigest()[:8]
    return f"{base}-{digest}.svg"


def _fmt_num(val: float) -> str:
    if abs(val) >= 100:
        return f"{val:.0f}"
    if abs(val) >= 10:
        return f"{val:.1f}"
    return f"{val:.2f}".rstrip("0").rstrip(".")


def _y_bounds(values: list[float]) -> tuple[float, float]:
    lo, hi = min(values), max(values)
    if lo == hi:
        pad = abs(lo) * 0.15 if lo != 0 else 1.0
        return max(0.0, lo - pad), hi + pad
    span = hi - lo
    return max(0.0, lo - span * 0.15), hi + span * 0.15


def _marker_svg(x: float, y: float, verdict: str, delta_pct: str) -> str:
    if verdict == "regression":
        pts = f"{x:.1f},{y - 6:.1f} {x - 5.5:.1f},{y + 4.5:.1f} {x + 5.5:.1f},{y + 4.5:.1f}"
        label = f"R {delta_pct}%" if delta_pct else "R"
        return (
            f'<polygon class="pt-regression" points="{pts}"/>'
            f'<text class="tag" x="{x:.1f}" y="{y - 10:.1f}" text-anchor="middle">{html.escape(label)}</text>'
        )
    if verdict == "improvement":
        label = f"I {delta_pct}%" if delta_pct else "I"
        return (
            f'<rect class="pt-improvement" x="{x - 4.5:.1f}" y="{y - 4.5:.1f}" width="9" height="9"/>'
            f'<text class="tag" x="{x:.1f}" y="{y - 10:.1f}" text-anchor="middle">{html.escape(label)}</text>'
        )
    return f'<circle class="pt-normal" cx="{x:.1f}" cy="{y:.1f}" r="3.5"/>'


def render_series_svg(
    *,
    repo: str,
    device_or_host: str,
    workload_or_command: str,
    metric: str,
    statistic: str,
    unit: str,
    points: list[tuple[str, float, str, str]],
) -> str:
    """Render one metric series across the chain as a standalone black-and-white SVG."""
    values = [p[1] for p in points]
    y_min, y_max = _y_bounds(values)
    y_span = y_max - y_min if y_max > y_min else 1.0

    def py(v: float) -> float:
        return PLOT_BOTTOM - (v - y_min) / y_span * (PLOT_BOTTOM - PLOT_TOP)

    count = len(points)
    if count == 1:
        xs = [(PLOT_LEFT + PLOT_RIGHT) / 2.0]
    else:
        step = (PLOT_RIGHT - PLOT_LEFT) / (count - 1)
        xs = [PLOT_LEFT + i * step for i in range(count)]

    title = f"{metric} ({statistic}, {unit}) — {device_or_host} · {workload_or_command}"
    parts: list[str] = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SVG_WIDTH} {SVG_HEIGHT}" '
            f'width="{SVG_WIDTH}" height="{SVG_HEIGHT}" role="img" '
            f'aria-label="{html.escape(title, quote=True)}" '
            f'data-generator="{GENERATOR_ID}" data-repo="{html.escape(repo, quote=True)}">'
        ),
        SVG_STYLE,
        f'<text class="title" x="20" y="24">{html.escape(title)}</text>',
    ]

    for step_idx in range(5):
        tick_val = y_min + y_span * step_idx / 4.0
        ty = py(tick_val)
        parts.append(f'<line class="grid" x1="{PLOT_LEFT}" y1="{ty:.1f}" x2="{PLOT_RIGHT}" y2="{ty:.1f}"/>')
        parts.append(f'<text class="muted" x="{PLOT_LEFT - 8}" y="{ty + 4:.1f}" text-anchor="end">{_fmt_num(tick_val)}</text>')
    parts.append(f'<line class="axis" x1="{PLOT_LEFT}" y1="{PLOT_BOTTOM}" x2="{PLOT_RIGHT}" y2="{PLOT_BOTTOM}"/>')

    coords = [(xs[i], py(points[i][1])) for i in range(count)]
    if count > 1:
        polyline = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
        parts.append(f'<polyline class="series" points="{polyline}"/>')

    for i, (commit_short, _val, verdict, delta_pct) in enumerate(points):
        x, y = coords[i]
        parts.append(_marker_svg(x=x, y=y, verdict=verdict, delta_pct=delta_pct))
        parts.append(
            f'<text class="muted" x="{x:.1f}" y="{PLOT_BOTTOM + 18}" text-anchor="middle">'
            f"{html.escape(commit_short)}</text>"
        )

    legend = (
        f"unit: {unit or 'none'} · circle: baseline/within threshold · "
        "triangle (R): regression · square (I): improvement"
    )
    parts.append(f'<text class="muted" x="20" y="{SVG_HEIGHT - 16}">{html.escape(legend)}</text>')
    parts.append("</svg>\n")
    return "".join(parts)


def render_charts(*, repo: str, rows: list[dict[str, str]]) -> dict[str, str]:
    """Render all deterministic SVG charts for one repository's metrics rows."""
    groups: dict[tuple[str, str, str, str, str], list[tuple[str, float, str, str]]] = {}
    for row in rows:
        special, _ = parse_special_record_path(row.get("record_path", ""))
        if special is not None:
            continue
        val = parse_finite_float(row.get("value", ""))
        if val is None:
            continue
        key = (
            row.get("device_or_host", "").strip(),
            row.get("workload_or_command", "").strip(),
            row.get("metric", "").strip(),
            row.get("statistic", "").strip(),
            row.get("unit", "").strip(),
        )
        commit_short = (row.get("measured_commit", "").strip() or row.get("range_to", "").strip())[:7]
        groups.setdefault(key, []).append(
            (commit_short, val, row.get("verdict", "").strip(), row.get("delta_pct", "").strip())
        )

    rendered: dict[str, str] = {}
    for (device, workload, metric, stat, unit), pts in sorted(groups.items()):
        fname = chart_filename(
            device_or_host=device, workload_or_command=workload, metric=metric, statistic=stat
        )
        rendered[fname] = render_series_svg(
            repo=repo,
            device_or_host=device,
            workload_or_command=workload,
            metric=metric,
            statistic=stat,
            unit=unit,
            points=pts,
        )
    return rendered


def write_charts(*, repo: str, reports_dir: Path) -> list[Path]:
    """Render and write all SVG charts for repo under reports/<repo>/charts/."""
    csv_path = reports_dir / "metrics" / f"{repo}.csv"
    if not csv_path.exists():
        return []
    _, rows = read_csv_rows(csv_path)
    rendered = render_charts(repo=repo, rows=rows)
    charts_dir = reports_dir / repo / "charts"
    written: list[Path] = []
    if rendered:
        charts_dir.mkdir(parents=True, exist_ok=True)
    for fname, svg_text in sorted(rendered.items()):
        out_path = charts_dir / fname
        out_path.write_text(svg_text, encoding="utf-8")
        written.append(out_path)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render black-and-white SVG charts from metrics rows.")
    parser.add_argument("--repo", required=True, choices=SUPPORTED_REPOS, help="Target repository name")
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help="Path to unpolar-performance/reports directory",
    )
    args = parser.parse_args(argv)
    written = write_charts(repo=args.repo, reports_dir=args.reports_dir.resolve())
    print(f"wrote {len(written)} chart(s) for {args.repo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
