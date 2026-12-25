"""Conceptual SVG diagram rendering, ID scoping, manifest validation, and SVG quality linting."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build  # noqa: E402
import check_site  # noqa: E402

SOURCE_INF = '<a href="https://github.com/bajor/unpolar-inference/blob/main/docs/r2-engine-architecture.md">r2</a>'
VALID_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 700 180" role="img" aria-labelledby="t d">
  <title id="t">Przepływ danych</title>
  <desc id="d">Schemat pokazuje przepływ od wejścia do wyniku.</desc>
  <defs>
    <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
      <path d="M 0 0 L 10 5 L 0 10 z" fill="#1c1b19"/>
    </marker>
  </defs>
  <rect class="box" x="24" y="40" width="180" height="56" rx="4"/>
  <text class="boxlabel" x="114" y="72" text-anchor="middle">Wejście</text>
  <line class="edge" x1="204" y1="68" x2="320" y2="68" marker-end="url(#arrow)"/>
  <rect class="wash" x="320" y="40" width="180" height="56" rx="4"/>
  <text class="boxlabel" x="410" y="72" text-anchor="middle">Wynik</text>
</svg>"""


def wrap(body: str) -> str:
    return f'<!DOCTYPE html><html><head><title>t</title></head><body><h1>t</h1>{body}</body></html>'


class DiagramBuildTest(unittest.TestCase):
    def test_given_two_diagrams_with_local_arrow_ids_when_wrapped_then_ids_are_uniquely_prefixed(self):
        spec = {"caption": "Podpis diagramu z wnioskiem."}
        fig_a = build.diagram_figure("alpha", spec, VALID_SVG)
        fig_b = build.diagram_figure("beta", spec, VALID_SVG)
        self.assertIn('id="d-alpha-arrow"', fig_a)
        self.assertIn('url(#d-alpha-arrow)', fig_a)
        self.assertIn('aria-labelledby="d-alpha-t d-alpha-d"', fig_a)
        self.assertIn('id="d-beta-arrow"', fig_b)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.html").write_text(wrap(f"{SOURCE_INF}{fig_a}{fig_b}"), encoding="utf-8")
            self.assertEqual(check_site.check(Path(tmp)), [])

    def test_given_grouped_pages_when_nav_rendered_then_groups_and_active_link_appear(self):
        pages = [
            {"file": "index.html", "nav": "Start", "group": "Start i system"},
            {"file": "pamiec.html", "nav": "Pamięć", "group": "Silnik i limity"},
        ]
        nav = build.render_nav(pages, "pamiec.html")
        self.assertIn('<span class="nav-label">Start i system</span>', nav)
        self.assertIn('<a href="pamiec.html" class="here">Pamięć</a>', nav)

    def test_given_mismatched_meta_architecture_sha_when_validated_then_build_stops(self):
        meta = {
            "source_commit": "152c5bb",
            "source_commits": {"unpolar-architecture": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},
        }
        with self.assertRaises(SystemExit):
            build.validate_meta(meta)

    def test_given_sync_manifest_with_unknown_diagram_when_validated_then_build_stops(self):
        manifest = {
            "version": 1,
            "entries": [
                {
                    "page": "src/silnik-r2.html",
                    "diagrams": ["missing-diag"],
                    "skill": "sync-engine-architecture",
                    "sources": {"unpolar-inference": ["docs/r2-engine-architecture.md"]},
                    "verified_commits": {"unpolar-inference": "a" * 40},
                }
            ],
        }
        with self.assertRaises(SystemExit):
            build.validate_sync_manifest(manifest, [{"file": "silnik-r2.html"}], {})


class DiagramLintTest(unittest.TestCase):
    def check_html(self, html_body: str) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.html").write_text(wrap(f"{SOURCE_INF}{html_body}"), encoding="utf-8")
            return check_site.check(Path(tmp))

    def test_given_non_monochrome_color_in_diagram_when_checked_then_it_is_reported(self):
        bad_svg = VALID_SVG.replace('fill="#1c1b19"', 'fill="#3b82f6"')
        fig = build.diagram_figure("colored", {"caption": "Podpis diagramu."}, bad_svg)
        problems = self.check_html(fig)
        self.assertTrue(any("non-monochrome" in p for p in problems), problems)

    def test_given_diagram_taller_than_a4_ceiling_when_checked_then_it_is_reported(self):
        tall_svg = VALID_SVG.replace('viewBox="0 0 700 180"', 'viewBox="0 0 700 480"')
        fig = build.diagram_figure("tall", {"caption": "Podpis diagramu."}, tall_svg)
        problems = self.check_html(fig)
        self.assertTrue(any("exceeds A4 ceiling" in p for p in problems), problems)

    def test_given_diagram_without_desc_when_checked_then_it_is_reported(self):
        no_desc = VALID_SVG.replace('<desc id="d">Schemat pokazuje przepływ od wejścia do wyniku.</desc>', "")
        fig = build.diagram_figure("nodesc", {"caption": "Podpis diagramu."}, no_desc)
        problems = self.check_html(fig)
        self.assertTrue(any("non-empty <title> and <desc>" in p for p in problems), problems)

    def test_given_text_clipping_right_edge_when_checked_then_it_is_reported(self):
        clipped = VALID_SVG.replace('x="410" y="72" text-anchor="middle">Wynik', 'x="690" y="72" text-anchor="start">Bardzo długi tekst')
        fig = build.diagram_figure("clip", {"caption": "Podpis diagramu."}, clipped)
        problems = self.check_html(fig)
        self.assertTrue(any("risks clipping viewBox" in p for p in problems), problems)


if __name__ == "__main__":
    unittest.main()
