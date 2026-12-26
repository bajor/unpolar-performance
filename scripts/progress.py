"""The measured trajectory of the optimization program, from data/progress.json.

Each step is one change measured on the floor iPhone in one shape, against the
first step: M1 item time, M2 peak footprint and M3 drift from the stock engine
(architecture section 34.2). A step without numbers is planned and appears in
the table only; the charts draw the measured steps.
"""

import html

from plan import anchor

PEAK_CAP_MIB = 124  # the iOS peak handler footprint cap (ADR-0072), architecture section 29.3
PEAK_CAP_MB = PEAK_CAP_MIB  # backward-compatible alias


def peak_value(step: dict) -> float:
    return step["peak_mib"] if "peak_mib" in step else step["peak_mb"]


def number(value: float, digits: int = 0) -> str:
    """Polish notation with a narrow no-break space between thousands: 1 339 and 118,69."""
    text = f"{value:,.{digits}f}"
    return text.replace(",", " ").replace(".", ",")


def measured(steps: list[dict]) -> list[dict]:
    return [step for step in steps if step.get("item_ms") is not None]


def delta(value: float, reference: float) -> str:
    """The change from the reference step, in percent, signed."""
    change = (value - reference) / reference * 100
    return "0%" if abs(change) < 0.05 else f"{change:+.1f}%".replace(".", ",").replace("-", "−")


def row(step: dict, reference: dict, cards: dict[str, str]) -> str:
    """One step: its ID, date and card; the change with its record; M1, M2, the margin and M3; the decision."""
    card = " · " + anchor(step["card"], "arch:" + cards[step["card"]]) if step.get("card") else ""
    record = " · " + anchor("rekord", step["record"]) if step.get("record") else ""
    when = f"<br><small>{step['date']}</small>" if step.get("date") else ""
    if step.get("item_ms") is None:
        numbers = '<td class="num" colspan="4">czeka na pomiar</td>'
    else:
        drift = "—" if step["max_dp"] is None else number(step["max_dp"], 4)
        peak = peak_value(step)
        numbers = (f'<td class="num">{number(step["item_ms"])}<br><small>{delta(step["item_ms"], reference["item_ms"])}</small></td>'
                   f'<td class="num">{number(peak, 2)}</td>'
                   f'<td class="num">{number(PEAK_CAP_MIB - peak, 2)}</td><td class="num">{drift}</td>')
    return (f"<tr><td>{html.escape(step['id'])}{card}{when}</td><td>{step['label']}{record}</td>"
            f"{numbers}<td>{step['decision']}</td></tr>")


def reference_step(data: dict) -> dict:
    """The step every change is compared with, named in the data: F0 until B0 is measured, then B0."""
    named = [step for step in data["steps"] if step["id"] == data["reference"]]
    if len(named) != 1 or named[0].get("item_ms") is None:
        raise SystemExit(f"progress.json: reference {data['reference']!r} must name one measured step")
    return named[0]


def table(data: dict, cards: dict[str, str]) -> str:
    steps = data["steps"]
    reference = reference_step(data)
    head = ("<tr><th>Krok</th><th>Zmiana i rekord</th><th class=\"num\">M1 ms</th>"
            "<th class=\"num\">M2 MiB</th><th class=\"num\">Zapas MiB</th><th class=\"num\">M3</th>"
            "<th>Decyzja</th></tr>")
    rows = "".join(row(step=s, reference=reference, cards=cards) for s in steps)
    return f'<div class="scroll"><table>{head}{rows}</table></div>'


def charts(data: dict) -> dict[str, dict]:
    """Three charts of the trajectory: M1 item time bars, M2 peak bars, and unified R1 -> R2 trend."""
    found = measured(data["steps"])
    if not found:
        return {}
    shape = data["shape"]
    time_rows = [{"label": f"{s['id']}: {s['short']}", "value": s["item_ms"], "text": f"{number(s['item_ms'])} ms"}
                 for s in found]
    peak_rows = [{"label": f"{s['id']}: {s['short']}", "value": peak_value(s), "text": f"{number(peak_value(s), 2)} MiB"}
                 for s in found]
    reference = reference_step(data)
    ref_ms = reference["item_ms"]
    noise_pct = float(data.get("noise_band_pct", 3.0))
    timeline_steps = data["steps"]
    labels = [s["id"] for s in timeline_steps]
    r2_start = next((i for i, s in enumerate(timeline_steps) if s["id"] in ("ENG-05", "O12")), None)
    r1_vals: list[float | None] = []
    r2_vals: list[float | None] = []
    for i, s in enumerate(timeline_steps):
        val = s.get("item_ms")
        if r2_start is not None and i >= r2_start:
            r1_vals.append(None)
            r2_vals.append(val)
        else:
            r1_vals.append(val)
            r2_vals.append(None)
    max_ms = max([r["value"] for r in time_rows] + [ref_ms * (1 + noise_pct / 100)]) * 1.15
    y_max = max(1600, int((max_ms + 399) // 400 * 400))
    y_ticks = list(range(0, y_max + 1, 400))
    trend_spec: dict = {
        "type": "trend",
        "labels": labels,
        "y_max": y_max,
        "y_ticks": y_ticks,
        "y_label": "M1 [ms]",
        "noise_band": {
            "low": ref_ms * (1 - noise_pct / 100),
            "high": ref_ms * (1 + noise_pct / 100),
            "label": f"pasmo szumu ±{number(noise_pct, 0)}% wokół {reference['id']} ({number(ref_ms)} ms)",
        },
        "series": [
            {"name": "R1 (llama.cpp)", "values": r1_vals, "style": ""},
            {"name": "R2 (silnik Rust)", "values": r2_vals, "style": "dashed"},
        ],
        "key": "ciągła linia: seria R1 · przerywana: seria R2 po ENG-05 · pasmo: szum powtórzeń niezmienionego builda",
        "alt": f"Wspólny wykres trendu R1 do R2 z pionowym znacznikiem ENG-05 i pasmem szumu ±{number(noise_pct, 0)}% wokół {reference['id']}.",
        "caption": f"Rysunek 3. Wspólny trend R1 → R2 na jednej osi z pasmem szumu powtórzeń (±{number(noise_pct, 0)}%, założenie do kalibracji w PERF-R2-02) i znacznikiem przełączenia <code>ENG-05</code>.",
    }
    if r2_start is not None and 0 < r2_start < len(timeline_steps):
        trend_spec["switch_index"] = r2_start - 0.5
        trend_spec["switch_label"] = "przełączenie ENG-05 (R1 → R2 Rust)"
    return {
        "progress-time": {
            "type": "bars", "max": max(r["value"] for r in time_rows) * 1.15, "label_width": 260, "value_width": 90,
            "alt": "Czas na element w kolejnych krokach: " + ", ".join(r["text"] for r in time_rows) + ".",
            "caption": f"Rysunek 1. M1, czas na element w każdym zmierzonym kroku ({shape}). Źródła w tabeli.",
            "rows": time_rows},
        "progress-peak": {
            "type": "bars", "max": 132, "label_width": 260, "value_width": 90,
            "alt": f"Szczyt pamięci w kolejnych krokach wobec limitu {PEAK_CAP_MIB} MiB: " + ", ".join(r["text"] for r in peak_rows) + ".",
            "caption": f"Rysunek 2. M2, szczyt footprintu wobec limitu {PEAK_CAP_MIB}&#8239;MiB ({shape}). Źródła w tabeli.",
            "rows": peak_rows, "marks": [{"value": PEAK_CAP_MIB, "label": f"limit {PEAK_CAP_MIB} MiB", "limit": True}]},
        "progress-trend": trend_spec,
    }
