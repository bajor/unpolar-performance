"""The plan and progress pages: a wrong link, a stale print or a wrong sign misleads the owner."""

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build  # noqa: E402
import plan  # noqa: E402
import progress  # noqa: E402


def week(cards: list[str]) -> dict:
    return {"id": "T01", "dates": "07.12–13.12", "title": "t", "learn": "l", "do": "d", "measure": "m",
            "check": "c", "cards": cards, "links": []}


def step(step_id: str, item_ms: float | None, peak_mb: float | None = None, max_dp: float | None = None) -> dict:
    return {"id": step_id, "date": None, "label": step_id, "short": step_id, "card": None, "item_ms": item_ms,
            "peak_mb": peak_mb, "max_dp": max_dp, "decision": "—", "record": None}


class PlanLinksTest(unittest.TestCase):
    def test_given_prefixed_links_when_expanded_then_they_point_at_the_pinned_sources(self):
        self.assertEqual(plan.expand("lcpp:include/llama.h"),
                         "https://github.com/ggml-org/llama.cpp/blob/b12110/include/llama.h")
        self.assertEqual(plan.expand("arch:docs/34-inference-optimization.md"),
                         "https://github.com/bajor/unpolar-architecture/blob/main/docs/34-inference-optimization.md")
        self.assertEqual(plan.expand("postep.html"), "postep.html")

    def test_given_a_week_citing_a_card_without_a_file_when_rendered_then_the_build_stops_naming_it(self):
        with self.assertRaises(SystemExit) as stop:
            plan.week_html(week=week(cards=["O99"]), cards={"O01": "docs/optimization-delivery/tasks/O01.md"})
        self.assertIn("O99", str(stop.exception))


class PdfFreshnessTest(unittest.TestCase):
    def problem(self, printed_from: bytes, built_now: bytes) -> str | None:
        with tempfile.TemporaryDirectory() as src, tempfile.TemporaryDirectory() as built:
            (Path(src) / build.A4_PDF).write_bytes(b"%PDF-1.4")
            (Path(src) / build.PDF_DIGEST).write_text(hashlib.sha256(printed_from).hexdigest() + "\n")
            (Path(built) / build.A4_PAGE).write_bytes(built_now)
            return build.stale_pdf(built=Path(built), src=Path(src))

    def test_given_a_pdf_printed_from_the_current_a4_page_when_checked_then_nothing_is_reported(self):
        self.assertIsNone(self.problem(printed_from=b"<a4 v2>", built_now=b"<a4 v2>"))

    def test_given_an_a4_page_changed_after_printing_when_checked_then_the_pdf_is_reported_stale(self):
        self.assertIn("make pdf", self.problem(printed_from=b"<a4 v1>", built_now=b"<a4 v2>") or "")


class ProgressTableTest(unittest.TestCase):
    def test_given_a_faster_step_when_tabled_then_its_change_from_the_reference_is_negative(self):
        data = {"shape": "s", "reference": "F0",
                "steps": [step("F0", item_ms=1000, peak_mb=120.0), step("O05", item_ms=900, peak_mb=119.0, max_dp=0.002)]}
        self.assertIn("−10,0%", progress.table(data=data, cards={}))

    def test_given_a_reference_without_numbers_when_tabled_then_the_build_stops(self):
        data = {"shape": "s", "reference": "B0", "steps": [step("F0", item_ms=1000, peak_mb=120.0), step("B0", item_ms=None)]}
        with self.assertRaises(SystemExit):
            progress.table(data=data, cards={})

    def test_given_r1_and_r2_steps_when_charted_then_trend_includes_noise_band_and_eng05_marker(self):
        data = {"shape": "s", "reference": "F0",
                "steps": [step("F0", item_ms=1339, peak_mb=113.19), step("O12", item_ms=980, peak_mb=105.0)]}
        charts = progress.charts(data)
        self.assertIn("progress-trend", charts)
        svg_html = build.figure("progress-trend", charts["progress-trend"])
        self.assertIn("ENG-05", svg_html)
        self.assertIn('class="band"', svg_html)

    def test_given_no_o12_or_single_step_when_charted_then_no_switch_line_and_all_r1(self):
        for steps in ([step("F0", item_ms=1339, peak_mb=113.19)],
                      [step("F0", item_ms=1339, peak_mb=113.19), step("O05", item_ms=1200, peak_mb=110.0)]):
            spec = progress.charts({"shape": "s", "reference": "F0", "steps": steps})["progress-trend"]
            self.assertNotIn("switch_index", spec)
            self.assertEqual([v for v in spec["series"][1]["values"] if v is not None], [])
            svg_html = build.figure("progress-trend", spec)
            self.assertNotIn('class="limit"', svg_html)

    def test_given_o12_at_index_zero_when_charted_then_classified_as_r2_without_out_of_bounds_switch(self):
        data = {"shape": "s", "reference": "O12",
                "steps": [step("O12", item_ms=980, peak_mb=105.0), step("O15", item_ms=900, peak_mb=103.0)]}
        spec = progress.charts(data)["progress-trend"]
        self.assertNotIn("switch_index", spec)
        self.assertEqual(spec["series"][0]["values"], [None, None])
        self.assertEqual(spec["series"][1]["values"], [980, 900])


if __name__ == "__main__":
    unittest.main()
