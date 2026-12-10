"""When they say it will happen (rfd/timelines.py): people's words read as years, the forecasts read from
Futuras' TypeScript, what falls due, and the Lean file the page cites."""
import datetime as dt
import json
import re
import tempfile
import unittest
from pathlib import Path

from rfd import timelines

ROOT = Path(__file__).resolve().parent.parent

TS = '''
export const FORECASTS_AS_OF = "2026-11-23";
const SA: Source = {
  title: "Situational Awareness",
  url: "https://situational-awareness.ai/",
};
export const FORECASTERS: Forecaster[] = [
  {
    id: "leopold",
    name: "Leopold Aschenbrenner",
    url: SA.url,
    color: "#e040fb",
    arrival: { term: "AGI", year: 2027, when: "By 2027", source: SA },
    claims: [
      { label: "AGI", year: 2027, when: "By 2027", detail: "The essay's claim.", source: SA },
      { label: "Undated", when: "Over decades", detail: "No year.", source: { title: "X", url: "https://x.org/" } },
    ],
    gradings: [],
    updates: [],
  },
];
export const COMMUNITY_FORECASTS: CommunityForecast[] = [
  { community: "Metaculus", question: "Q?", snapshot: "median 2031", year: 2031.9, asOf: "22 November 2026", source: SA },
];
'''


def stance(statement, person, date, value=2, status="stated", detail="2029"):
    return {"statement": statement, "person": person, "name": person.title(), "short": person.title(), "role": "", "date": date,
            "status": status, "value": value, "detail": detail, "condition": "", "summary": "s", "evidence": "e",
            "url": "https://example.org/", "title": "t", "publisher": "p", "kind": "essay"}


class TestTimelines(unittest.TestCase):
    def test_decimal_year(self):
        self.assertEqual(timelines.decimal_year("2027"), 2027.5)
        self.assertAlmostEqual(timelines.decimal_year("2027-03"), 2027.21, places=2)
        self.assertAlmostEqual(timelines.decimal_year("2026-12-10"), 2026.94, places=2)

    def test_reads_forecasters_typescript(self):
        f = timelines.parse_forecasters(TS)
        self.assertEqual(f["as_of"], "2026-11-23")
        lf = f["forecasts"][0]
        self.assertEqual(lf["url"], "https://situational-awareness.ai/")
        self.assertEqual(lf["claims"][0]["source"]["title"], "Situational Awareness")
        self.assertNotIn("color", lf)
        self.assertEqual(f["community"][0]["source"]["url"], "https://situational-awareness.ai/")

    def test_readings_scale_fallback_and_declined(self):
        readings = {"a-2024": {"kind": "point", "at": 2029.5, "read": "2029."}}
        self.assertEqual(timelines.reading_for(stance("a-2024", "a", "2024-06"), readings)["read_by"], "words")
        b = timelines.reading_for(stance("a-2025", "a", "2025-06", value=1), readings)
        self.assertEqual((b["kind"], b["read_by"], b["to"]), ("bucket", "scale", 2027.99))
        self.assertAlmostEqual(b["from"], 2025.46, places=2)
        self.assertIsNone(timelines.reading_for(stance("a-2026", "a", "2026-01", value=None, status="declined"), readings))
        self.assertEqual(timelines.sort_key({"kind": "by", "from": 2024.4, "to": 2027.99}), 2027.99)
        self.assertEqual(timelines.sort_key({"kind": "between", "from": 2030.0, "to": 2034.0}), 2032.0)
        self.assertEqual(timelines.sort_key({"kind": "never"}), 9999.0)

    def test_people_current_earlier_and_now_declines(self):
        fut = {"arrival": [stance("a-2023", "a", "2023-05", detail="2040"), stance("a-2026", "a", "2026-02", detail="2030"),
                           stance("b-2024", "b", "2024-01"), stance("b-2026", "b", "2026-11", value=None, status="declined"),
                           stance("c-2025", "c", "2025-09", value=None, status="declined")]}
        readings = {"a-2023": {"kind": "point", "at": 2040.5, "read": "2040."}, "a-2026": {"kind": "point", "at": 2030.5, "read": "2030."},
                    "b-2024": {"kind": "point", "at": 2029.5, "read": "2029."}}
        placed, declined = timelines.people_rows(fut, readings)
        self.assertEqual([p["person"] for p in placed], ["b", "a"])   # soonest first
        a = placed[1]
        self.assertEqual((a["current"]["statement"], [e["statement"] for e in a["earlier"]]), ("a-2026", ["a-2023"]))
        self.assertEqual(placed[0]["now_declines"]["statement"], "b-2026")
        self.assertEqual([d["person"] for d in declined], ["c"])

    def test_coming_due(self):
        fut = {"arrival": [stance("m-2024", "m", "2024-04"), stance("m-2026", "m", "2026-02"), stance("z-2025", "z", "2025-01")]}
        readings = {"m-2024": {"kind": "point", "at": 2025.5, "from": 2024.27, "to": 2026.27, "read": "Probably 2025."},
                    "m-2026": {"kind": "by", "from": 2026.1, "to": 2026.99, "read": "By the end of 2026."},
                    "z-2025": {"kind": "median", "at": 2027.5, "read": "Median 2027."}}   # a median is odds, not a deadline
        placed, _ = timelines.people_rows(fut, readings)
        sa = {"source": {"date": "2024-06", "title": "SA"}, "predictions": [
            {"id": "cluster-2026", "claim": "c", "due": "2026", "url": "https://x/", "status": "partly"},
            {"id": "cluster-2030", "claim": "c", "due": "2030", "url": "https://x/", "status": "too_early"}]}
        due = timelines.coming_due(placed, timelines.decimal_year("2026-12-10"), sa)
        self.assertEqual([(d["statement"], d["passed"], d["latest"]) for d in due],
                         [("m-2024", True, False), ("m-2026", False, True), ("sa:cluster-2026", False, True)])
        self.assertEqual(timelines._due_year("2026-06"), 2026.49)

    def test_public_from_committed_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "timelines").mkdir()
            for name in ("from-futuras.json", "arrival.json"):
                (root / "timelines" / name).write_text((ROOT / "timelines" / name).read_text(encoding="utf-8"), encoding="utf-8")
            p = timelines.public(root, dt.date(2026, 12, 10))
            self.assertIsNotNone(p)
            self.assertIsNone(p["sa"])
            self.assertGreater(len(p["people"]), 10)
            self.assertEqual(p["unread"], [], "every Futuras statement on the arrival question should be read as years in timelines/arrival.json")
            keys = [x["key"] for x in p["people"]]
            self.assertEqual(keys, sorted(keys))

    def test_repository_files_are_valid(self):
        self.assertEqual(timelines.validate(ROOT), [])

    def test_lean_theorems_cited_by_the_site_are_proved(self):
        lean = (ROOT / "lean" / "ReportForDuty" / "Views" / "SituationalAwareness.lean").read_text(encoding="utf-8")
        app = (ROOT / "site" / "app.js").read_text(encoding="utf-8")
        block = app[app.index("const TL_LEAN = ["):app.index("function tlLean()")]
        cited = re.findall(r'\["(\w+)", "', block)
        self.assertGreaterEqual(len(cited), 3)
        for name in cited:
            self.assertRegex(lean, rf"\btheorem {name}\b", f"{name} is cited on the site but not proved in the Lean file")
        self.assertNotRegex(lean, r"\bsorry\b|\badmit\b|^axiom ", "the Lean file must not assume what it claims to prove")
        lake = (ROOT / "lean" / "lakefile.toml").read_text(encoding="utf-8")
        self.assertIn('"ReportForDuty.Views.+"', lake)


if __name__ == "__main__":
    unittest.main()
