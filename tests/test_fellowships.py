"""Where new researchers are trained: counts from Garg (2026) set against the map (tools/fellowships.py)."""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
F = json.loads((ROOT / "site" / "fellowships.json").read_text(encoding="utf-8"))
MAP = json.loads((ROOT / "site" / "map.json").read_text(encoding="utf-8"))
_spec = importlib.util.spec_from_file_location("fellowships", ROOT / "tools" / "fellowships.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


class Fellowships(unittest.TestCase):
    def test_links_point_at_needs_on_the_map(self):
        for t in F["themes"]:
            for n in t["needs"] + t["partly"]:
                self.assertIn(n, MAP["needs"], t["theme"])
            self.assertFalse(set(t["needs"]) & set(t["partly"]), t["theme"])
        for n in F["out_of_scope"] + list(F["needs"]):
            self.assertIn(n, MAP["needs"])
        self.assertFalse(set(F["out_of_scope"]) & set(F["needs"]))

    def test_the_file_matches_the_tool(self):
        """The site's links between themes and needs are the ones the tool sets out."""
        by = {tool.short(t): t for t in tool.THEME_NEEDS}
        self.assertEqual({t["theme"] for t in F["themes"]}, set(by))
        for t in F["themes"]:
            self.assertEqual(t["needs"], tool.THEME_NEEDS[by[t["theme"]]])
            self.assertEqual(t["partly"], tool.THEME_PARTLY.get(by[t["theme"]], []))
        self.assertEqual(F["out_of_scope"], tool.OUT_OF_SCOPE)

    def test_counts_hang_together(self):
        """Matches the post's headline numbers, and a need has at least the mentors of its biggest theme."""
        mi = next(t for t in F["themes"] if t["theme"] == "Mechanistic interpretability")
        self.assertEqual((mi["mentors"], mi["projects"], round(mi["share_to_2025"]), round(mi["share_2026_27"])), (172, 223, 21, 12))
        self.assertEqual(F["mentors"], 671)
        for n, c in F["needs"].items():
            top = max(t["mentors"] for t in F["themes"] if n in t["needs"])
            self.assertGreaterEqual(c["mentors"], top, n)
        self.assertAlmostEqual(sum(t["share_2026_27"] for t in F["themes"]), 100, delta=1)

    def test_analysis_on_a_tiny_table(self):
        rows = [
            {"row_id": "1", "program": "MATS", "year": "2024", "mentors": "Dr. A; B (Bee)",
             "themes": "Mechanistic interpretability; AI control"},
            {"row_id": "2", "program": "SPAR", "year": "2026", "mentors": "A", "themes": "AI control"},
            {"row_id": "3", "program": "LASR Labs", "year": "2026", "mentors": "C", "themes": "AI control"},
            {"row_id": "4", "program": "SPAR", "year": "2026", "mentors": "D", "themes": "Biosecurity & AIxBio"},
        ]
        r = tool.analyse(rows)
        self.assertEqual(r["projects"], 2)      # a left-out program and a left-out theme
        self.assertEqual(r["mentors"], 2)       # "Dr. A" and "A" are one person; "(Bee)" dropped
        control = next(t for t in r["themes"] if t["theme"] == "AI control")
        self.assertEqual((control["mentors"], control["projects"]), (2, 2))
        self.assertEqual((control["share_to_2025"], control["share_2026_27"]), (50.0, 100.0))
        self.assertEqual(r["needs"]["contain"], {"mentors": 2, "projects": 2})

    def test_source_and_quotes(self):
        s = F["source"]
        self.assertTrue(s["url"].startswith("https://www.lesswrong.com/posts/"))
        self.assertTrue(s["data"].startswith("https://github.com/"))
        self.assertRegex(s["data_commit"], r"^[0-9a-f]{40}$")
        self.assertGreaterEqual(len(F["quotes"]), 2)


if __name__ == "__main__":
    unittest.main()
