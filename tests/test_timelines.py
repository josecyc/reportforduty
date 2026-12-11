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


class TestPoints(unittest.TestCase):
    def test_worth_grows_with_notice_and_shrinks_with_width(self):
        k = timelines.score({"kind": "by", "from": 2024.49, "to": 2029.99}, 1999.5, 2026.94, None, 10)
        self.assertEqual((k["status"], k["worth"], k["points"]), ("open", 305, 0))
        wide = timelines.score({"kind": "between", "from": 2029.0, "to": 2035.99}, 2025.71, 2026.94, None, 10)
        self.assertEqual(wide["sharpness"], round(2 / 6.99, 2))
        self.assertEqual(wide["worth"], round(10 * (2035.99 - 2025.71) * 2 / 6.99))
        for kind in ("earliest", "never"):
            self.assertFalse(timelines.score({"kind": kind, "at": 2030.0, "from": 2026.0}, 2025.0, 2026.94, None, 10)["scored"])
        med = timelines.score({"kind": "median", "at": 2034.99, "from": 2027.99, "to": 2045.99}, 2026.44, 2026.94, None, 10)
        self.assertEqual((med["status"], med["worth"], med.get("half")), ("open", round(round(10 * (2034.99 - 2026.44)) / 2), True))

    def test_right_wrong_and_not_before(self):
        by = {"kind": "by", "from": 2026.1, "to": 2026.99}
        self.assertEqual(timelines.score(by, 2026.1, 2027.2, None, 10)["status"], "wrong")
        self.assertEqual(timelines.score(by, 2026.1, 2027.2, None, 10)["points"], -9)
        right = timelines.score({"kind": "by", "from": 2024.49, "to": 2029.99}, 1999.5, 2028.6, 2028.5, 10)
        self.assertEqual((right["status"], right["points"]), ("right", 290))   # notice runs to when it happened
        nb = {"kind": "not_before", "from": 2031.25, "open": True}
        self.assertEqual(timelines.score(nb, 2026.25, 2026.94, None, 10)["status"], "open")
        self.assertEqual(timelines.score(nb, 2026.25, 2031.3, None, 10)["status"], "right")
        self.assertEqual(timelines.score(nb, 2026.25, 2030.0, 2029.5, 10)["status"], "wrong")
        early = timelines.score({"kind": "between", "from": 2031.0, "to": 2036.0}, 2026.4, 2029.0, 2028.0, 10)
        self.assertEqual(early["status"], "wrong")   # it came before the window

    def test_changing_your_date_restarts_the_clock(self):
        rows = [stance("m-2024", "m", "2024-04"), stance("m-2026", "m", "2026-02")]
        rows[0]["years"] = {"kind": "point", "at": 2025.5, "from": 2024.27, "to": 2026.27}
        rows[1]["years"] = {"kind": "by", "from": 2026.1, "to": 2026.99}
        s = timelines.score_person(rows, 2026.94, None, 10)
        self.assertEqual([x["status"] for x in s], ["replaced", "open"])   # replaced in Feb, before its April date
        later = timelines.score_person(rows, 2027.5, None, 10)
        self.assertEqual(later[1]["points"], -9)
        # a call that came due before it was replaced still counts
        rows[1]["date"] = "2026-06"
        self.assertEqual(timelines.score_person(rows, 2026.94, None, 10)[0]["status"], "wrong")

    def test_repeated_call_counts_from_the_first_time(self):
        first = {"date": "1999", "url": "https://x/", "evidence": "e"}
        rows = [stance("k-2024", "k", "2024-06"), stance("k-2026", "k", "2026-06")]
        rows[0]["years"] = {"kind": "by", "from": 2024.49, "to": 2029.99, "first_said": first}
        rows[1]["years"] = {"kind": "by", "from": 2026.42, "to": 2029.99, "first_said": first}
        s = timelines.score_person(rows, 2026.94, None, 10)
        self.assertEqual(len(s), 1)
        self.assertEqual((s[0]["statements"], s[0]["start"], s[0]["worth"]), (["k-2024", "k-2026"], 1999.5, 305))

    def test_leaderboard_from_the_repository(self):
        p = timelines.public(ROOT, dt.date(2026, 12, 10))
        lb = {r["person"]: r for r in p["leaderboard"]}
        self.assertEqual(max(p["leaderboard"], key=lambda r: r["at_stake"] if r["person"] != "aschenbrenner" else 0)["person"], "kurzweil")
        self.assertGreater(lb["kurzweil"]["biggest"], 300)
        sa = [x["score"] for x in p["sa"]["predictions"] if x["score"]["scored"] and x["score"]["status"] != "open"]
        self.assertEqual(lb["aschenbrenner"]["earned"], sum(s["points"] for s in sa))
        rules = json.loads((ROOT / "timelines" / "points.json").read_text(encoding="utf-8"))
        self.assertIsNone(rules["yardstick"]["happened"])


class TestTrackRecords(unittest.TestCase):
    def test_sets_score_true_minus_false(self):
        x = {"said": "1999", "due": "2019", "kind": "set", "outcome": {"status": "graded", "true": 0.24, "false": 0.65}}
        s = timelines.score_record(x, 2026.94, 10)
        self.assertEqual((s["status"], s["worth"], s["points"]), ("graded", 205, round(-0.41 * 205)))

    def test_a_single_call_that_came_true_early(self):
        x = {"said": "1990", "due": "2000", "kind": "by", "outcome": {"status": "happened", "date": "1997-05-11"}}
        s = timelines.score_record(x, 2026.94, 10)
        self.assertEqual(s["status"], "right")
        self.assertEqual(s["points"], round(10 * (timelines.decimal_year("1997-05-11") - 1990.5)))

    def test_a_call_met_after_its_date_earns_half(self):
        x = {"said": "2025-04-03", "due": "2025-08", "kind": "by", "outcome": {"status": "late", "date": "2026-04-07"}}
        s = timelines.score_record(x, 2026.94, 10)
        self.assertEqual(s["status"], "late")
        self.assertEqual(s["points"], round(0.5 * s["worth"]))
        self.assertGreater(s["worth"], 0)

    def test_team_records_get_their_own_row(self):
        p = timelines.public(ROOT, dt.date(2026, 12, 10))
        team = next(o for o in p["others"] if o["person"] == "ai2027")
        self.assertIn("Kokotajlo", team["members"])
        lb = {r["person"]: r for r in p["leaderboard"]}
        self.assertEqual(lb["ai2027"]["earned"], sum(x["score"]["points"] for x in team["record"] if x["score"].get("scored") and x["score"]["status"] != "open"))
        k = next(x for x in p["people"] if x["person"] == "kokotajlo")
        self.assertGreaterEqual(len(k["record"]), 10)
        self.assertTrue(all(g["url"].startswith("https://") and g["evidence"] for g in p["gradings"]["kokotajlo"]))
        self.assertEqual(timelines.validate(ROOT), [])

    def test_kurzweil_whole_record_counts(self):
        p = timelines.public(ROOT, dt.date(2026, 12, 10))
        k = next(x for x in p["people"] if x["person"] == "kurzweil")
        lb = next(r for r in p["leaderboard"] if r["person"] == "kurzweil")
        self.assertEqual(lb["earned"], sum(x["score"]["points"] for x in k["record"]))
        self.assertEqual(lb["at_stake"], 305)
        refs = {r["id"]: r["log10"] for r in p["price"]["references"]}
        self.assertEqual(refs["human"], 15)
        self.assertLess(refs["mouse"], refs["human"])
        years = [timelines.decimal_year(d) for d, *_ in p["price"]["points"]]
        self.assertEqual(years, sorted(years))


class TestTeamsAndFiles(unittest.TestCase):
    def test_records_from_several_files_and_a_team_off_the_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "timelines").mkdir()
            for name in ("from-futuras.json", "arrival.json", "points.json"):
                (root / "timelines" / name).write_text((ROOT / "timelines" / name).read_text(encoding="utf-8"), encoding="utf-8")
            team = {"names": {"team-x": {"name": "Team X", "short": "Team X", "members": "A, B"}},
                    "people": {"team-x": [{"id": "x1", "said": "2021", "due": "2023", "kind": "by", "claim": "c", "url": "https://x/", "evidence": "e",
                                           "outcome": {"status": "happened", "date": "2022-11-30", "summary": "s", "url": "https://x/", "evidence": "e"}}],
                               "kurzweil": [{"id": "k1", "said": "2000", "due": "2005", "kind": "by", "claim": "c", "url": "https://x/", "evidence": "e",
                                             "outcome": {"status": "unclear", "summary": "s", "url": "https://x/", "evidence": "e"}}]},
                    "gradings": {"team-x": [{"by": "Someone", "self": False, "date": "2024-01-01", "title": "t", "url": "https://x/", "finding": "f", "evidence": "e"}]}}
            (root / "timelines" / "track-records-x.json").write_text(json.dumps(team), encoding="utf-8")
            p = timelines.public(root, dt.date(2026, 12, 10))
            t = next(o for o in p["others"] if o["person"] == "team-x")
            self.assertEqual((t["name"], t["record"][0]["score"]["status"]), ("Team X", "right"))
            self.assertEqual(t["record"][0]["score"]["points"], round(10 * (timelines.decimal_year("2022-11-30") - 2021.5)))
            self.assertIn("team-x", {r["person"] for r in p["leaderboard"]})
            k = next(x for x in p["people"] if x["person"] == "kurzweil")
            self.assertFalse(k["record"][0]["score"]["scored"])   # unclear: not scored
            self.assertEqual(p["gradings"]["team-x"][0]["by"], "Someone")
            self.assertEqual(timelines.validate(root), [])
