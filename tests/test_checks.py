"""The checks that guard publication: a check that passes a broken page is worse than none."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build  # noqa: E402
import check_site  # noqa: E402

SOURCE = '<a href="https://github.com/bajor/unpolar-architecture/blob/main/docs/29-device-performance.md">29</a>'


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

    def test_given_a_legacy_entire_link_alongside_github_source_when_checked_then_it_is_reported(self):
        legacy = '<a href="https://entire.com/et/unpolar/unpolar-architecture/files/docs/30-inference-placement.md">30</a>'
        problems = self.problems({"a.html": page(f"{SOURCE}{legacy}")})
        self.assertIn("a.html: legacy reference entire.com/et/unpolar is forbidden", problems)
        self.assertIn("a.html: legacy reference et/unpolar/ is forbidden", problems)

    def test_given_legacy_hosts_and_stale_website_url_when_checked_then_each_is_reported(self):
        body = (
            f"{SOURCE}"
            "<p>unpolar-inference-releases unpolar-site-releases Buildkite "
            '<a href="https://bajor.github.io/unpolar/">old</a></p>'
        )
        problems = self.problems({"a.html": page(body)})
        self.assertIn("a.html: legacy reference unpolar-inference-releases is forbidden", problems)
        self.assertIn("a.html: legacy reference unpolar-site-releases is forbidden", problems)
        self.assertIn("a.html: legacy reference buildkite is forbidden", problems)
        self.assertIn("a.html: legacy reference stale website URL bajor.github.io/unpolar is forbidden", problems)

    def test_given_stale_website_url_with_punctuation_query_or_fragment_when_checked_then_it_is_reported(self):
        for variant in (
            "https://bajor.github.io/unpolar.",
            "https://bajor.github.io/unpolar,",
            "https://bajor.github.io/unpolar#top",
            "https://bajor.github.io/unpolar?x=1",
            "https://bajor.github.io/unpolar-website/",
        ):
            with self.subTest(variant=variant):
                problems = self.problems({"a.html": page(f"{SOURCE}<p>{variant}</p>")})
                self.assertIn("a.html: legacy reference stale website URL bajor.github.io/unpolar is forbidden", problems)

    def test_given_current_site_urls_when_checked_then_nothing_is_reported(self):
        body = (
            f"{SOURCE}"
            '<a href="https://unpolar.app/">site</a>'
            '<a href="https://bajor.github.io/unpolar-performance/">perf</a>'
        )
        self.assertEqual(self.problems({"a.html": page(body)}), [])

    def test_given_reports_readme_when_checked_for_legacy_references_then_none_are_found(self):
        readme = Path(__file__).resolve().parent.parent / "reports" / "README.md"
        self.assertEqual(check_site.legacy_problems(name="reports/README.md", text=readme.read_text(encoding="utf-8")), [])

    def test_given_overlong_box_paragraph_when_checked_then_it_is_reported(self):
        long_text = " ".join(["słowo"] * (check_site.MAX_BOX_P_WORDS + 1))
        body = f'{SOURCE}<div class="box"><p>{long_text}</p></div>'
        problems = self.problems({"a.html": page(body)})
        self.assertEqual(
            problems,
            [f"a.html: summary box paragraph has {check_site.MAX_BOX_P_WORDS + 1} words (max {check_site.MAX_BOX_P_WORDS}); split or use bullets"],
        )

    def test_given_sentence_with_too_many_architecture_ids_when_checked_then_narrative_fails_but_sources_pass(self):
        ids = "ADR-0072 ADR-0074 PERF-13 TCB-01 FORM-02"
        bad = self.problems({"a.html": page(f"{SOURCE}<p>Zmiana obejmuje {ids}.</p>")})
        self.assertEqual(
            bad,
            [f"a.html: narrative sentence packs 5 architecture IDs (max {check_site.MAX_IDS_PER_SENTENCE}); move citations to a sources line or table"],
        )
        ok = self.problems({"a.html": page(f'{SOURCE}<p class="sources">Źródła: {ids}.</p>')})
        self.assertEqual(ok, [])

    def test_given_a_page_with_inference_source_only_when_checked_then_nothing_is_reported(self):
        inf_source = '<a href="https://github.com/bajor/unpolar-inference/blob/main/docs/r2-engine-architecture.md">r2</a>'
        self.assertEqual(self.problems({"a.html": page(f"<p>Silnik R2 {inf_source}</p>")}), [])

    def test_given_overlong_box_list_item_when_checked_then_it_is_reported(self):
        long_li = " ".join(["słowo"] * (check_site.MAX_BOX_LI_WORDS + 1))
        body = f'{SOURCE}<div class="box"><ul><li>{long_li}</li></ul></div>'
        problems = self.problems({"a.html": page(body)})
        self.assertEqual(
            problems,
            [f"a.html: summary box list item has {check_site.MAX_BOX_LI_WORDS + 1} words (max {check_site.MAX_BOX_LI_WORDS}); tighten for bro-model clarity"],
        )

    def test_given_duplicate_element_ids_when_checked_then_it_is_reported(self):
        body = f'{SOURCE}<h2 id="dup">A</h2><figure id="dup"><figcaption>B</figcaption></figure>'
        self.assertEqual(self.problems({"a.html": page(body)}), ["a.html: duplicate id dup"])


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
