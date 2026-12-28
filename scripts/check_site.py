"""Check the built site before it is published.

Every relative link and anchor resolves, every external link is https, no page
runs a script or loads anything from another host, every page has a title and
a heading, every figure has a caption, every inline SVG passes structural,
accessibility, monochrome palette, and A4 geometry checks, and every page links
at least one authoritative source in unpolar-architecture or unpolar-inference.

Usage: python3 scripts/check_site.py SITE_DIR
"""

import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

SOURCE_PREFIX = "https://github.com/bajor/unpolar-architecture/blob/main/"
SOURCE_PREFIXES = (
    SOURCE_PREFIX,
    "https://github.com/bajor/unpolar-inference/blob/main/",
)
LEGACY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("entire.com/et/unpolar", re.compile(r"entire\.com/et/unpolar", re.IGNORECASE)),
    ("et/unpolar/", re.compile(r"et/unpolar/", re.IGNORECASE)),
    ("unpolar-inference-releases", re.compile(r"unpolar-inference-releases", re.IGNORECASE)),
    ("unpolar-site-releases", re.compile(r"unpolar-site-releases", re.IGNORECASE)),
    ("buildkite", re.compile(r"\bbuildkite\b", re.IGNORECASE)),
    ("stale website URL bajor.github.io/unpolar", re.compile(r"bajor\.github\.io/unpolar(?:-website)?(?![-\w])", re.IGNORECASE)),
)
FETCHING = {("link", "href"), ("img", "src"), ("script", "src"), ("source", "srcset"), ("iframe", "src")}
# Readability checks target narrative <p> blocks and .box summaries,
# excluding <table> cells and <p class="sources"> / <p class="refs"> citation lines.
MAX_BOX_P_WORDS = 95
MAX_BOX_LI_WORDS = 45
MAX_IDS_PER_SENTENCE = 4
ARCH_ID_RE = re.compile(
    r"\b(?:ADR-\d+|PERF-(?:R2-)?\d+|TCB-\d+|FORM-\d+|FV-\d+|BUDGET-\d+|"
    r"MODEL-\d+|DEC-\d+|TOK-\d+|BUILD-\d+|REL-\d+|REQ-[A-Z0-9-]+)\b"
)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
MOJIBAKE_RE = re.compile(r"(?:Ã[³¼¶]|Å[‚›¼º„]|Ä[…™‡])")
SVG_BLOCK_RE = re.compile(
    r'(<figure\b[^>]*>)?\s*(<svg\b.*?</svg>)',
    re.DOTALL | re.IGNORECASE,
)
ALLOWED_COLORS = {
    "none",
    "currentcolor",
    "transparent",
    "var(--ink)",
    "var(--muted)",
    "var(--faint)",
    "var(--rule)",
    "var(--wash)",
    "var(--paper)",
    "#1c1b19",
    "#6f6b64",
    "#a9a49b",
    "#e4e1da",
    "#f6f5f2",
    "#ffffff",
    "#fff",
}
DIAGRAM_WIDTH = 700.0
DIAGRAM_MAX_HEIGHT = 440.0
MIN_SVG_FONT_PX = 10.5
MAX_DIAGRAM_WORDS = 95
CLASS_FONT_PX = {"title": 13.0, "boxlabel": 11.5, "edgelabel": 10.5, "sub": 10.5, "legend": 10.5, "mono": 11.0}


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids, self.links, self.fetches, self.tags = set(), [], [], []
        self.duplicate_ids: list[str] = []
        self.figures = self.captions = 0
        self.empty_captions = 0
        self.box_long_paragraphs: list[int] = []
        self.box_long_items: list[int] = []
        self.dense_id_sentences: list[int] = []
        self._box_depth = 0
        self._table_depth = 0
        self._in_p = False
        self._in_box_li = False
        self._in_figcaption = False
        self._p_is_sources = False
        self._p_chunks: list[str] = []
        self._li_chunks: list[str] = []
        self._cap_chunks: list[str] = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set(attrs.get("class", "").split())
        self.tags.append(tag)
        if "id" in attrs:
            elem_id = attrs["id"]
            if elem_id in self.ids:
                self.duplicate_ids.append(elem_id)
            self.ids.add(elem_id)
        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])
        for name, value in attrs.items():
            if (tag, name) in FETCHING:
                self.fetches.append(value)
        if tag == "figure":
            self.figures += 1
        if tag == "figcaption":
            self.captions += 1
            self._in_figcaption = True
            self._cap_chunks = []
        if tag == "div" and ("box" in classes or self._box_depth > 0):
            self._box_depth += 1
        if tag == "table":
            self._table_depth += 1
        if tag == "li" and self._box_depth > 0:
            self._in_box_li = True
            self._li_chunks = []
        if tag == "p":
            self._in_p = True
            self._p_is_sources = bool({"sources", "refs"} & classes)
            self._p_chunks = []

    def handle_endtag(self, tag):
        if tag == "figcaption" and self._in_figcaption:
            if not " ".join("".join(self._cap_chunks).split()):
                self.empty_captions += 1
            self._in_figcaption = False
            self._cap_chunks = []
        if tag == "li" and self._in_box_li:
            text = " ".join("".join(self._li_chunks).split())
            words = len(text.split())
            if words > MAX_BOX_LI_WORDS:
                self.box_long_items.append(words)
            self._in_box_li = False
            self._li_chunks = []
        if tag == "p" and self._in_p:
            text = " ".join("".join(self._p_chunks).split())
            if self._box_depth > 0 and not self._p_is_sources:
                words = len(text.split())
                if words > MAX_BOX_P_WORDS:
                    self.box_long_paragraphs.append(words)
            if self._table_depth == 0 and not self._p_is_sources:
                for sentence in SENTENCE_SPLIT_RE.split(text):
                    id_count = len(ARCH_ID_RE.findall(sentence))
                    if id_count > MAX_IDS_PER_SENTENCE:
                        self.dense_id_sentences.append(id_count)
            self._in_p = False
            self._p_chunks = []
        if tag == "div" and self._box_depth > 0:
            self._box_depth -= 1
        if tag == "table" and self._table_depth > 0:
            self._table_depth -= 1

    def handle_data(self, data):
        if self._in_p:
            self._p_chunks.append(data)
        if self._in_box_li:
            self._li_chunks.append(data)
        if self._in_figcaption:
            self._cap_chunks.append(data)


def legacy_problems(name: str, text: str) -> list[str]:
    return [
        f"{name}: legacy reference {label} is forbidden"
        for label, pattern in LEGACY_PATTERNS
        if pattern.search(text)
    ]


def _local_tag(elem: ET.Element) -> str:
    return elem.tag.rsplit("}", 1)[-1].lower()


def _parse_float(value: str | None) -> float | None:
    if value is None:
        return None
    cleaned = value.strip().rstrip("px")
    try:
        return float(cleaned)
    except ValueError:
        return None


def _color_allowed(value: str) -> bool:
    norm = value.strip().lower()
    if norm.startswith("url(#") and norm.endswith(")"):
        return True
    return norm in ALLOWED_COLORS


def _font_px_for(elem: ET.Element) -> float:
    explicit = _parse_float(elem.attrib.get("font-size"))
    if explicit is not None:
        return explicit
    classes = elem.attrib.get("class", "").split()
    for cls in classes:
        if cls in CLASS_FONT_PX:
            return CLASS_FONT_PX[cls]
    return 12.0


def svg_problems(name: str, text: str) -> list[str]:
    """Validate inline SVGs for XML well-formedness, a11y, monochrome palette, and A4 bounds."""
    problems: list[str] = []
    for idx, match in enumerate(SVG_BLOCK_RE.finditer(text), start=1):
        fig_open = match.group(1) or ""
        svg_src = match.group(2)
        is_diagram = bool(re.search(r'\bclass="[^"]*\bdiagram\b[^"]*"', fig_open))
        label = f"{name}: svg#{idx}"
        if MOJIBAKE_RE.search(svg_src):
            problems.append(f"{label}: contains UTF-8 mojibake sequence")
        try:
            root = ET.fromstring(svg_src)
        except ET.ParseError as exc:
            problems.append(f"{label}: invalid SVG XML ({exc})")
            continue
        vb = root.attrib.get("viewBox", "").split()
        if len(vb) != 4:
            if is_diagram:
                problems.append(f"{label}: conceptual diagram requires viewBox='0 0 W H'")
            continue
        try:
            vx, vy, vw, vh = (float(v) for v in vb)
        except ValueError:
            problems.append(f"{label}: non-numeric viewBox {root.attrib.get('viewBox')!r}")
            continue
        if is_diagram:
            if vx != 0 or vy != 0 or vw != DIAGRAM_WIDTH:
                problems.append(f"{label}: diagram viewBox must start at 0 0 with width {int(DIAGRAM_WIDTH)}")
            if vh > DIAGRAM_MAX_HEIGHT:
                problems.append(f"{label}: diagram height {vh:.0f} exceeds A4 ceiling {int(DIAGRAM_MAX_HEIGHT)}")
            if "width" in root.attrib or "height" in root.attrib:
                problems.append(f"{label}: diagram <svg> must not set inline width/height attributes")
            if root.attrib.get("role") != "img":
                problems.append(f"{label}: diagram <svg> requires role='img'")
            svg_ids = {el.attrib["id"] for el in root.iter() if "id" in el.attrib}
            titles = [el for el in root.iter() if _local_tag(el) == "title" and "".join(el.itertext()).strip()]
            descs = [el for el in root.iter() if _local_tag(el) == "desc" and "".join(el.itertext()).strip()]
            if not titles or not descs:
                problems.append(f"{label}: diagram requires non-empty <title> and <desc>")
            labelled = root.attrib.get("aria-labelledby", "").split()
            if not labelled or any(ref not in svg_ids for ref in labelled):
                problems.append(f"{label}: diagram requires aria-labelledby referencing existing <title>/<desc> IDs")

        total_words = 0
        for elem in root.iter():
            tag = _local_tag(elem)
            if tag == "script":
                problems.append(f"{label}: <script> is forbidden inside SVG")
            if tag == "image":
                href = elem.attrib.get("href") or elem.attrib.get("{http://www.w3.org/1999/xlink}href") or ""
                if href.startswith(("http://", "https://", "//")):
                    problems.append(f"{label}: remote <image> href is forbidden inside SVG")
            for attr in ("fill", "stroke"):
                val = elem.attrib.get(attr)
                if val is not None and not _color_allowed(val):
                    problems.append(f"{label}: non-monochrome {attr}={val!r} breaks ink-on-paper palette")
            if not is_diagram:
                continue
            if tag == "rect":
                x = _parse_float(elem.attrib.get("x")) or 0.0
                y = _parse_float(elem.attrib.get("y")) or 0.0
                w = _parse_float(elem.attrib.get("width")) or 0.0
                h = _parse_float(elem.attrib.get("height")) or 0.0
                if x < -0.5 or y < -0.5 or x + w > vw + 0.5 or y + h > vh + 0.5:
                    problems.append(f"{label}: <rect> out of viewBox bounds ({x},{y},{w},{h})")
            elif tag == "text":
                font_px = _font_px_for(elem)
                if font_px < MIN_SVG_FONT_PX:
                    problems.append(f"{label}: <text> font-size {font_px}px is below {MIN_SVG_FONT_PX}px")
                txt = " ".join("".join(elem.itertext()).split())
                total_words += len(txt.split())
                x = _parse_float(elem.attrib.get("x"))
                y = _parse_float(elem.attrib.get("y"))
                if x is not None and y is not None and txt:
                    est_w = len(txt) * font_px * 0.54
                    anchor = elem.attrib.get("text-anchor", "start")
                    if anchor == "middle":
                        x0, x1 = x - est_w / 2.0, x + est_w / 2.0
                    elif anchor == "end":
                        x0, x1 = x - est_w, x
                    else:
                        x0, x1 = x, x + est_w
                    if x0 < 1.0 or x1 > vw - 1.0 or y - font_px < -1.0 or y > vh - 1.0:
                        problems.append(f"{label}: <text> {txt[:28]!r} risks clipping viewBox ({x0:.0f}..{x1:.0f}, y={y:.0f})")
        if is_diagram and total_words > MAX_DIAGRAM_WORDS:
            problems.append(f"{label}: diagram has {total_words} text words (max {MAX_DIAGRAM_WORDS})")
    return problems


def css_print_problems(site: Path) -> list[str]:
    css_path = site / "style.css"
    if not css_path.exists():
        return []
    css = css_path.read_text(encoding="utf-8")
    problems: list[str] = []
    if "print-color-adjust: exact" not in css:
        problems.append("style.css: missing 'print-color-adjust: exact' for A4 print fidelity")
    if "figure.diagram" not in css:
        problems.append("style.css: missing figure.diagram print/layout rules")
    return problems


def check(site: Path) -> list[str]:
    pages = {p.name: p for p in site.glob("*.html")}
    parsed = {}
    texts = {}
    for name, path in pages.items():
        text = path.read_text(encoding="utf-8")
        texts[name] = text
        parser = Page()
        parser.feed(text)
        parsed[name] = parser
    problems = css_print_problems(site)
    for name, page in parsed.items():
        if "script" in page.tags or "iframe" in page.tags:
            problems.append(f"{name}: runs a script or embeds a frame")
        if "title" not in page.tags or "h1" not in page.tags:
            problems.append(f"{name}: needs a <title> and an <h1>")
        if page.figures != page.captions:
            problems.append(f"{name}: {page.figures} figures but {page.captions} captions")
        if page.empty_captions:
            problems.append(f"{name}: {page.empty_captions} empty <figcaption> element(s)")
        problems += [f"{name}: fetches {url} from outside the site" for url in page.fetches
                     if urlsplit(url).scheme or url.startswith("//")]
        if not any(link.startswith(SOURCE_PREFIXES) for link in page.links):
            problems.append(f"{name}: links no source in the architecture repository")
        for elem_id in page.duplicate_ids:
            problems.append(f"{name}: duplicate id {elem_id}")
        for words in page.box_long_paragraphs:
            problems.append(
                f"{name}: summary box paragraph has {words} words (max {MAX_BOX_P_WORDS}); split or use bullets"
            )
        for words in page.box_long_items:
            problems.append(
                f"{name}: summary box list item has {words} words (max {MAX_BOX_LI_WORDS}); tighten for bro-model clarity"
            )
        for id_count in page.dense_id_sentences:
            problems.append(
                f"{name}: narrative sentence packs {id_count} architecture IDs (max {MAX_IDS_PER_SENTENCE}); "
                "move citations to a sources line or table"
            )
        problems += legacy_problems(name=name, text=texts[name])
        problems += svg_problems(name=name, text=texts[name])
        for link in page.links:
            parts = urlsplit(link)
            if parts.scheme:
                if parts.scheme not in ("https", "mailto"):
                    problems.append(f"{name}: insecure link {link}")
                continue
            target = parts.path or name
            if target not in pages and not (site / target).exists():
                problems.append(f"{name}: broken link {link}")
            elif parts.fragment and target in parsed and parts.fragment not in parsed[target].ids:
                problems.append(f"{name}: missing anchor {link}")
    return problems


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    site = Path(argv[0])
    problems = check(site)
    for problem in problems:
        print(problem)
    if problems:
        return 1
    print(f"ok: {len(list(site.glob('*.html')))} pages checked")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
