"""Check the built site before it is published.

Every relative link and anchor resolves, every external link is https, no page
runs a script or loads anything from another host, every page has a title and
a heading, every chart has a caption, and every page links at least one source
in the architecture repository.

Usage: python3 scripts/check_site.py SITE_DIR
"""

import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

SOURCE_PREFIX = "https://entire.com/et/unpolar/unpolar-architecture"
FETCHING = {("link", "href"), ("img", "src"), ("script", "src"), ("source", "srcset"), ("iframe", "src")}


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids, self.links, self.fetches, self.tags = set(), [], [], []
        self.figures = self.captions = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append(tag)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])
        for name, value in attrs.items():
            if (tag, name) in FETCHING:
                self.fetches.append(value)
        if tag == "figure":
            self.figures += 1
        if tag == "figcaption":
            self.captions += 1


def check(site: Path) -> list[str]:
    pages = {p.name: p for p in site.glob("*.html")}
    parsed = {}
    for name, path in pages.items():
        parser = Page()
        parser.feed(path.read_text())
        parsed[name] = parser
    problems = []
    for name, page in parsed.items():
        if "script" in page.tags or "iframe" in page.tags:
            problems.append(f"{name}: runs a script or embeds a frame")
        if "title" not in page.tags or "h1" not in page.tags:
            problems.append(f"{name}: needs a <title> and an <h1>")
        if page.figures != page.captions:
            problems.append(f"{name}: {page.figures} figures but {page.captions} captions")
        problems += [f"{name}: fetches {url} from outside the site" for url in page.fetches
                     if urlsplit(url).scheme or url.startswith("//")]
        if not any(link.startswith(SOURCE_PREFIX) for link in page.links):
            problems.append(f"{name}: links no source in the architecture repository")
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
