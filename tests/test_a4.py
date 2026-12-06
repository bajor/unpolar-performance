"""The wall print: a week missing from it is a week the owner cannot tick off."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import plan  # noqa: E402


class WallPrintTest(unittest.TestCase):
    def test_given_the_plan_when_printed_then_every_week_has_its_own_row(self):
        owner_plan = json.loads((ROOT / "data" / "plan.json").read_text())
        page = plan.a4_page(owner_plan)
        weeks = [w for m in owner_plan["months"] for w in m["weeks"]]
        self.assertEqual(page.count('<td class="when">'), len(weeks))
        for w in weeks:
            self.assertIn(f"{w['id']} · {w['dates']}", page)

    def test_given_a_week_without_a_wall_line_when_printed_then_the_build_stops_naming_it(self):
        month = {"id": "m", "a4_label": "M", "title": "t",
                 "weeks": [{"id": "T09", "dates": "d", "title": "t", "a4": ""}]}
        with self.assertRaises(SystemExit) as stop:
            plan.a4_rows(month=month)
        self.assertIn("T09", str(stop.exception))


if __name__ == "__main__":
    unittest.main()
