"""The checks that guard publication: a check that passes a broken page is worse than none."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build  # noqa: E402
import check_site  # noqa: E402

SOURCE = '<a href="https://entire.com/et/unpolar/unpolar-architecture/files/docs/29-device-performance.md">29</a>'


def page(body: str) -> str:
    return f'<!DOCTYPE html><html><head><title>t</title></head><body><h1>t</h1>{body}</body></html>'


class CheckSiteTest(unittest.TestCase):
    def problems(self, files: dict[str, str]) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in files.items():
                (Path(tmp) / name).write_text(text)
            return check_site.check(Path(tmp))

    def test_given_linked_pages_with_sources_when_checked_then_nothing_is_reported(self):
        files = {"a.html": page(f'{SOURCE}<a href="b.html#x">b</a>'), "b.html": page(f'<h2 id="x">x</h2>{SOURCE}')}
        self.assertEqual(self.problems(files), [])

    def test_given_a_link_to_a_missing_anchor_when_checked_then_it_is_reported(self):
        files = {"a.html": page(f'{SOURCE}<a href="b.html#gone">b</a>'), "b.html": page(SOURCE)}
        self.assertEqual(self.problems(files), ["a.html: missing anchor b.html#gone"])

    def test_given_a_page_without_an_architecture_source_when_checked_then_it_is_reported(self):
        self.assertEqual(self.problems({"a.html": page("<p>no source</p>")}),
                         ["a.html: links no source in the architecture repository"])

    def test_given_a_remote_stylesheet_when_checked_then_it_is_reported(self):
        files = {"a.html": page(f'<link rel="stylesheet" href="https://cdn.example/x.css">{SOURCE}')}
        self.assertEqual(self.problems(files), ["a.html: fetches https://cdn.example/x.css from outside the site"])

    def test_given_a_chart_without_a_caption_when_checked_then_it_is_reported(self):
        files = {"a.html": page(f"<figure><svg></svg></figure>{SOURCE}")}
        self.assertEqual(self.problems(files), ["a.html: 1 figures but 0 captions"])


class ReportsListTest(unittest.TestCase):
    def test_given_two_reports_of_one_repository_when_listed_then_the_newest_comes_first_with_its_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "unpolar"
            folder.mkdir()
            (folder / "2026-12-01-aaaaaaa.md").write_text("# 2026-12-01: first\n")
            (folder / "2026-12-05-bbbbbbb.md").write_text("# 2026-12-05: second\n")
            html = build.reports_list(Path(tmp))
        self.assertLess(html.index("2026-12-05: second"), html.index("2026-12-01: first"))
        self.assertIn("blob/main/reports/unpolar/2026-12-05-bbbbbbb.md", html)

    def test_given_no_reports_when_listed_then_each_repository_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            html = build.reports_list(Path(tmp))
        self.assertEqual(html.count("Jeszcze brak raportów."), len(build.REPORT_REPOS))


class NumberTest(unittest.TestCase):
    def test_given_numbers_when_formatted_then_they_use_polish_separators(self):
        self.assertEqual(build.number(1048.6), "1 048,6")
        self.assertEqual(build.number(0.39), "0,39")
        self.assertEqual(build.number(130), "130")


if __name__ == "__main__":
    unittest.main()
