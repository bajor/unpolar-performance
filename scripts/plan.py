"""Render the owner's weekly plan from data/plan.json in three forms.

The site page (plan.html, inside the layout), a standalone page to paste into
Apple Notes (plan-notatki.html) and a one-page A4 print (plan-a4.html). Text
fields are trusted HTML fragments; links use three short prefixes, expanded here.
"""

import html

ARCH = "https://github.com/bajor/unpolar-architecture/blob/main/"
ENGINES = "https://github.com/bajor/open-source-inference-engines/blob/main/analyses/"
LLAMA_CPP = "https://github.com/ggml-org/llama.cpp/blob/b12110/"
PREFIXES = {"arch:": ARCH, "eng:": ENGINES, "lcpp:": LLAMA_CPP}
FIELDS = (("learn", "Ucz się"), ("do", "Zrób"), ("measure", "Zmierz"), ("check", "Sprawdzian"), ("result", "Wynik"))


def expand(url: str) -> str:
    """The full address of a link written with a prefix, or the link unchanged."""
    for prefix, base in PREFIXES.items():
        if url.startswith(prefix):
            return base + url[len(prefix):]
    return url


def anchor(label: str, url: str) -> str:
    return f'<a href="{html.escape(expand(url), quote=True)}">{html.escape(label)}</a>'


def link_line(links: list[list[str]]) -> str:
    return " · ".join(anchor(label, url) for label, url in links)


def card_line(ids: list[str], cards: dict[str, str]) -> str:
    """Card IDs linked to their files in the architecture; an unknown ID stops the build."""
    unknown = [card for card in ids if card not in cards]
    if unknown:
        raise SystemExit(f"plan.json: cards {unknown} have no file in the cards map")
    return " · ".join(anchor(card, "arch:" + cards[card]) for card in ids)


def week_html(week: dict, cards: dict[str, str], heading: str = "h3") -> str:
    parts = [f'<{heading} id="{week["id"].lower()}">{week["id"]} · {week["dates"]} · {week["title"]}</{heading}>']
    parts += [f"<p><strong>{name}.</strong> {week[key]}</p>" for key, name in FIELDS if week.get(key)]
    if week["cards"]:
        parts.append(f"<p><strong>Karty.</strong> {card_line(week['cards'], cards)}</p>")
    if week["links"]:
        parts.append(f'<p class="refs">{link_line(week["links"])}</p>')
    return "\n".join(parts)


def intro_html(plan: dict) -> str:
    """Goal, principles, rhythm, metrics, the starting point and the first session."""
    session = plan["first_session"]
    metrics = "".join(f"<li><strong>{mid}</strong>: {text}</li>" for mid, text in plan["metrics"])
    principles = "".join(f"<li>{text}</li>" for text in plan["principles"])
    return "\n".join([
        f"<p><strong>Cel.</strong> {plan['goal']}</p>",
        f'<ol class="points">{principles}</ol>',
        f"<p><strong>Rytm.</strong> {plan['rhythm']}</p>",
        f"<p><strong>Punkt wyjścia.</strong> {plan['start']}</p>",
        f"<p><strong>Metryki każdego eksperymentu.</strong></p><ul>{metrics}</ul>",
        f'<h2 id="pierwsza-sesja">{session["title"]}</h2>',
        f"<p>{session['before']}</p>",
        f"<pre>{html.escape(session['command'])}</pre>",
        f"<p>{session['after']}</p>",
        f'<p class="refs">{link_line(session["links"])}</p>',
        f"<p><strong>Dziennik.</strong> {plan['journal']}</p>",
    ])


def months_html(plan: dict, heading: str = "h2") -> str:
    out = []
    for month in plan["months"]:
        out.append(f'<{heading} id="{month["id"]}">{month["title"]}</{heading}>')
        out += [week_html(week=w, cards=plan["cards"]) for w in month["weeks"]]
    return "\n".join(out)


def evaluation_html(plan: dict) -> str:
    evaluation = plan["evaluation"]
    return "\n".join([
        '<h2 id="ocena">Jak ocenić silnik</h2>',
        f"<p><strong>Teza robocza.</strong> {evaluation['thesis']}</p>",
        f"<p><strong>Sprawdzian.</strong> {evaluation['check']}</p>",
        f'<p class="refs">{link_line(plan["links"])}</p>',
    ])


def page_body(plan: dict) -> str:
    """The plan inside the site's layout: everything but the title, which the page source holds."""
    return "\n".join([intro_html(plan), months_html(plan), evaluation_html(plan)])


NOTES_STYLE = (
    "body{font:17px/1.53 -apple-system,BlinkMacSystemFont,'Helvetica Neue',Arial,sans-serif;color:#111;"
    "max-width:780px;margin:2.5rem auto;padding:0 1.2rem 4rem}h1{font-size:2.2em;line-height:1.1}"
    "h2{font-size:1.5em;border-top:2px solid #111;padding-top:.7em;margin-top:1.9em}"
    "h3{font-size:1.12em;margin:1.35em 0 .35em}a{color:#111}pre{white-space:pre-wrap;"
    "background:#f2f2f2;padding:1em;font-size:.87em}code,pre{font-family:ui-monospace,Menlo,monospace}"
    ".refs,.eyebrow{font-size:.92em}.eyebrow{font-weight:bold}"
)


def notes_page(plan: dict) -> str:
    """A standalone page: open it in Safari on the Mac, select all, copy, paste into Apple Notes."""
    howto = ("<p>Żeby przenieść plan do Apple Notes, otwórz tę stronę w Safari na Macu, zaznacz "
             "wszystko (⌘A), skopiuj (⌘C) i wklej do nowej notatki (⌘V).</p>")
    body = "\n".join([f'<p class="eyebrow">{plan["eyebrow"]}</p>', f"<h1>{plan['question']}</h1>",
                      howto, page_body(plan)])
    return standalone(title=plan["title"], style=NOTES_STYLE, body=body)


A4_STYLE = (
    "@page{size:A4;margin:9mm 13mm}*{box-sizing:border-box}body{margin:0;color:#111;"
    "font:8.6pt/1.12 -apple-system,'Helvetica Neue',Helvetica,Arial,sans-serif}"
    ".top{display:flex;justify-content:space-between;font-size:7.5pt;font-weight:600;letter-spacing:.06em;"
    "border-bottom:1px solid #111;padding-bottom:1.5mm}h1{font:400 17pt/1.1 Charter,Georgia,serif;margin:2.5mm 0 1mm}"
    ".goal{font-weight:600;margin:0}.lede{margin:0 0 2mm}table{width:100%;border-collapse:collapse}"
    "th{font-size:6.8pt;letter-spacing:.06em;text-align:left;padding:0 0 1mm;border-bottom:1px solid #111}"
    "td{vertical-align:top;padding:.7mm 1.5mm .7mm 0;border-bottom:.5px solid #bbb}"
    "tr.first td{border-top:1px solid #111}td.month{width:21mm;font-size:6.8pt;font-weight:700;"
    "letter-spacing:.04em;border-bottom:1px solid #111}td.when{width:27mm;font-size:7.6pt;font-weight:600;"
    "white-space:nowrap}td.when span{display:inline-block;width:2.8mm;height:2.8mm;border:1px solid #111;"
    "border-radius:.5mm;margin-right:1.5mm;vertical-align:-.4mm}td b{font-size:8.8pt}td i{font-style:normal;"
    "color:#333;font-size:7.8pt}.foot{margin-top:2mm;font-size:7.6pt}.foot p{margin:0 0 1mm}"
    "a{color:#111;text-decoration:none}"
)


def a4_rows(month: dict) -> str:
    """The weeks of one month, the month's label spanning their rows."""
    weeks = month["weeks"]
    missing = [w["id"] for w in weeks if not w.get("a4")]
    if missing:
        raise SystemExit(f"plan.json: weeks {missing} have no a4 line for the wall print")
    label = f'<td class="month" rowspan="{len(weeks)}">{month["a4_label"]}</td>'
    return "".join(
        f'<tr{" class=\"first\"" if i == 0 else ""}>{label if i == 0 else ""}'
        f'<td class="when"><span></span>{w["id"]} · {w["dates"]}</td>'
        f'<td><b>{w["title"]}</b><br><i>{w["a4"]}</i></td></tr>' for i, w in enumerate(weeks))


def a4_page(plan: dict) -> str:
    """One A4 page for the wall: every week with a box to tick and what it shows at its end."""
    rows = "".join(a4_rows(month=m) for m in plan["months"])
    body = "\n".join([
        '<div class="top"><span>UNPOLAR / PLAN POMIARÓW, TYDZIEŃ PO TYGODNIU</span><span>07.12.2026 – 06.2027</span></div>',
        f"<h1>{plan['a4_title']}</h1>", f'<p class="goal">{plan["a4_goal"]}</p>',
        f'<p class="lede">{plan["a4_lede"]}</p>',
        f"<table><tr><th>MIESIĄC</th><th>TYDZIEŃ</th><th>CO ROBIĘ · CO POKAŻĘ NA KONIEC TYGODNIA</th></tr>{rows}</table>",
        f'<div class="foot"><p><b>Pierwsza sesja:</b> {plan["a4_first"]}</p>',
        f"<p>{plan['a4_footer']}</p>",
        (f'<p>Szczegóły każdego tygodnia: bajor.github.io/unpolar-performance/plan.html · '
         f'{anchor("program optymalizacji, sekcja 34", "arch:docs/34-inference-optimization.md")}</p></div>'),
    ])
    return standalone(title=plan["a4_title"] + " · plan A4", style=A4_STYLE, body=body)


def standalone(title: str, style: str, body: str) -> str:
    return (f'<!DOCTYPE html>\n<html lang="pl">\n<head>\n<meta charset="utf-8">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{html.escape(title)}</title>\n<style>{style}</style>\n</head>\n<body>\n{body}\n</body>\n</html>\n")
