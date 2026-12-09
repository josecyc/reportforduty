"""The promise tracker (rfd/promises.py): promises and their status worked out from the day files, and
the judge for a day's check."""
import datetime as dt
import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from rfd import promises, results

ROOT = Path(__file__).resolve().parent.parent
MODEL = json.loads((ROOT / "promises" / "model.json").read_text(encoding="utf-8")) | {"start": "2026-12-01"}
MODEL["rules"] = MODEL["rules"] | {"trusted_readers": ["promise-reader"]}
NEEDS = {"rules", "race", "verify"}
GOVERNOR = {"name": "Test Governor", "role": "Governor of California", "country": "US", "state": "CA", "kind": "person", "party": "Independent"}
PAGE = ("<html><body><p>We will introduce binding regulation on the companies building the most powerful models.</p>"
        "<p>The bill was introduced in Parliament on Monday.</p><p>The bill received Royal Assent on Friday.</p></body></html>")


def promise(pid="gb-test-2024-ai-law", deadline=None, made="2024-06-13", url="https://example.org/manifesto", needs=("rules",),
            aim="safety", who=None):
    return {"id": pid, "who": who or {"name": "Test Party", "role": "Governing party", "country": "GB", "kind": "party"},
            "promise": "Introduce binding rules for the companies building the most powerful AI models.", "aim": aim,
            "made": made, "where": "The 2024 manifesto", "deadline": deadline,
            "deadline_note": "by the end of 2026" if deadline else None,
            "measure": "Kept when a law with binding rules for the most powerful models passes.", "needs": list(needs),
            "sources": [{"url": url, "quote": "We will introduce binding regulation on the companies building the most powerful models.",
                         "published": made}]}


def update(pid="gb-test-2024-ai-law", status="in_progress", urls=("https://example.org/bill",), published="2026-12-02",
           quote="The bill was introduced in Parliament on Monday."):
    return {"promise": pid, "status": status, "headline": "The government introduced the bill in Parliament",
            "why": "A bill is a concrete official step towards the promised law.",
            "sources": [{"url": u, "quote": quote, "published": published} for u in urls]}


def day(date, new=(), updates=(), checked=(), by="promise-reader"):
    return {"by": by, "date": date, "reader": "Claude agent (daily)", "checked": list(checked), "new": list(new), "updates": list(updates)}


class Tracker(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "promises" / "log").mkdir(parents=True)
        (self.tmp / "promises" / "model.json").write_text(json.dumps(MODEL))
        (self.tmp / "site").mkdir()
        (self.tmp / "site" / "map.json").write_text(json.dumps({"needs": {n: {} for n in NEEDS}}))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self, date, rec):
        (self.tmp / "promises" / "log" / f"{date}.json").write_text(json.dumps(rec))

    def check(self, rec, earlier=None, today=dt.date(2026, 12, 5)):
        return promises.validate_day(rec, rec["date"], MODEL, earlier or {}, NEEDS, today=today)

    def test_status_comes_from_the_updates_in_order(self):
        self.write("2026-12-01", day("2026-12-01", [promise(deadline="2026-12-31")], checked=["gb-test-2024-ai-law"]))
        p = promises.public(self.tmp / "promises", today=dt.date(2026, 12, 1))["promises"][0]
        self.assertEqual((p["status"], p["history"], p["days_left"], p["overdue"]), ("open", [], 30, False))
        self.write("2026-12-03", day("2026-12-03", updates=[update(published="2026-12-02")]))
        self.write("2026-12-04", day("2026-12-04", checked=["gb-test-2024-ai-law"]))
        pub = promises.public(self.tmp / "promises", today=dt.date(2026, 12, 4))
        p = pub["promises"][0]
        self.assertEqual((p["status"], p["status_since"], p["last_checked"]), ("in_progress", "2026-12-03", "2026-12-04"))
        self.assertEqual((p["history"][0]["from"], p["history"][0]["first"]), ("open", False))
        self.assertEqual(pub["counts"]["in_progress"], 1)
        self.assertEqual([e["kind"] for e in pub["changes"]], ["update", "added"])
        later = promises.public(self.tmp / "promises", today=dt.date(2027, 1, 20))["promises"][0]
        self.assertTrue(later["overdue"] and later["stale"])
        self.write("2027-01-20", day("2027-01-20", updates=[update(status="kept", urls=("https://example.org/assent", "https://news.example.com/a"),
                                                                    published="2027-01-19", quote="The bill received Royal Assent on Friday.")]))
        kept = promises.public(self.tmp / "promises", today=dt.date(2027, 1, 20))["promises"][0]
        self.assertEqual(kept["status"], "kept")
        self.assertFalse(kept["overdue"])       # a verdict ends the clock
        self.assertEqual([h["status"] for h in kept["history"]], ["kept", "in_progress"])

    def test_validation(self):
        self.assertEqual(self.check(day("2026-12-05", [promise()], [update(published="2025-03-01")], ["gb-test-2024-ai-law"])), [])
        self.assertEqual(self.check(day("2026-12-05")), [])
        earlier = {"2026-12-01": day("2026-12-01", [promise()])}
        bad = [
            (day("2026-12-05", [promise(pid="Bad Id")]), '"id" must be'),
            (day("2026-12-05", [promise(made="2027-01-01")]), '"made" must be the date'),
            (day("2026-12-05", [promise(deadline="2020-01-01")]), '"deadline" must be a date after'),
            (day("2026-12-05", [promise(needs=("nope",))]), '"needs" must list'),
            (day("2026-12-05", [promise(url="http://example.org/x")]), "https address"),
            (day("2026-12-05", updates=[update(pid="nobody")]), "already tracked"),
            (day("2026-12-05", [promise()], [update(status="open")]), '"status" must be one of'),
            (day("2026-12-05", [promise()], [update(status="kept")]), "2 different sites"),
            (day("2026-12-05", [promise()], [update(status="broken", urls=("https://a.example.org/1", "https://www.a.example.org/2"))]), "2 different sites"),
            (day("2026-12-05", [promise()], [update(), update()]), "one update per promise per day"),
            (day("2026-12-05", [promise()], [update(published="2024-01-01")]), "after the promise was made"),
            (day("2026-12-05", checked=["nobody"]), "not a tracked promise"),
            (day("2026-11-20"), "the tracker starts on"),
            (day("2026-12-05", [promise(pid=f"gb-p-{i}") for i in range(11)]), "at most 10 promises"),
            (day("2026-12-05", [promise(aim=None)]), '"aim" must be one of'),
            (day("2026-12-05", [promise(aim="progress")]), '"aim" must be one of'),
            (day("2026-12-05", [promise(who=GOVERNOR | {"state": "ZZ"})]), "two-letter state code"),
            (day("2026-12-05", [promise(who=GOVERNOR | {"country": "GB"})]), "only for countries whose states"),
        ]
        for rec, why in bad:
            problems = self.check(rec)
            self.assertTrue(any(why in p for p in problems), (why, problems))
        # a promise tracked earlier: the id is taken, and updates need recent news used once
        self.assertTrue(any("already taken" in p for p in self.check(day("2026-12-05", [promise()]), earlier)))
        self.assertTrue(any("30 days before" in p for p in self.check(day("2026-12-05", updates=[update(published="2026-10-01")]), earlier)))
        self.assertEqual(self.check(day("2026-12-05", updates=[update()], checked=["gb-test-2024-ai-law"]), earlier), [])
        twice = {**earlier, "2026-12-03": day("2026-12-03", updates=[update()])}
        self.assertTrue(any("counts once" in p for p in self.check(day("2026-12-05", updates=[update(status="stalled")]), twice)))
        self.assertTrue(any("listed twice" in p for p in self.check(day("2026-12-05", checked=["gb-test-2024-ai-law"] * 2), earlier)))

    def test_aims_and_states(self):
        state_one = promise(pid="us-ca-test-2025-compute", aim="capabilities", who=GOVERNOR)
        self.assertEqual(self.check(day("2026-12-05", [promise(), state_one])), [])
        # the first day seeds the tracker and may add more than the daily cap
        seed = day("2026-12-01", [promise(pid=f"gb-p-{i}") for i in range(12)])
        self.assertEqual(promises.validate_day(seed, "2026-12-01", MODEL, {}, NEEDS, today=dt.date(2026, 12, 5)), [])
        self.write("2026-12-01", day("2026-12-01", [promise(), state_one]))
        pub = promises.public(self.tmp / "promises", today=dt.date(2026, 12, 2))
        by = {p["id"]: p for p in pub["promises"]}
        self.assertEqual((by["us-ca-test-2025-compute"]["who_id"], by["us-ca-test-2025-compute"]["place"]), ("test-governor-us-ca", "US-CA"))
        self.assertEqual((by["gb-test-2024-ai-law"]["who_id"], by["gb-test-2024-ai-law"]["place"]), ("test-party-gb", "GB"))
        self.assertEqual((pub["by_aim"]["safety"]["open"], pub["by_aim"]["capabilities"]["open"], pub["by_aim"]["both"]["open"]), (1, 1, 0))
        self.assertEqual(pub["states"]["US"]["CA"], "California")
        xml = promises.feed(pub)
        self.assertIn("Test Governor (California)", xml)
        self.assertIn('<category term="capabilities" label="For capabilities"/>', xml)

    def test_judge_on_a_pull_request(self):
        data = json.dumps(day("2026-12-02", [promise()], [update()], ["gb-test-2024-ai-law"])).encode()
        r = results.judge("promises/log/2026-12-02.json", data, self.tmp, "promise-reader", fetcher=lambda url: PAGE)
        self.assertTrue(r["ok"], r)
        self.assertTrue(r["trusted"])
        self.assertEqual((r["kind"], r["mission"]), ("promises", "2026-12-02"))
        missing = results.judge("promises/log/2026-12-02.json", data, self.tmp, "promise-reader", fetcher=lambda url: "<p>nothing</p>")
        self.assertFalse(missing["ok"])
        quiet = results.judge("promises/log/2026-12-02.json", json.dumps(day("2026-12-02")).encode(), self.tmp, "promise-reader",
                              fetcher=lambda url: 1 / 0)
        self.assertTrue(quiet["ok"], quiet)       # nothing to quote, nothing fetched

    def test_only_trusted_readers_merge_on_their_own(self):
        spec = importlib.util.spec_from_file_location("judge_pr", ROOT / "tools" / "judge_pr.py")
        jp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(jp)
        rel = "promises/log/2026-12-02.json"
        trusted = results.judge(rel, json.dumps(day("2026-12-02", [promise()])).encode(), self.tmp, "promise-reader",
                                fetcher=lambda url: PAGE) | {"change": "added", "file": rel}
        stranger = results.judge(rel, json.dumps(day("2026-12-02", [promise()], by="someone")).encode(), self.tmp, "someone",
                                 fetcher=lambda url: PAGE) | {"change": "added", "file": rel}
        self.assertTrue(stranger["ok"])
        self.assertTrue(jp.auto_merge([trusted]))
        self.assertFalse(jp.auto_merge([stranger]))
        self.assertIn("a person reads it", stranger["summary"])
        self.assertEqual(jp.merge_title([trusted], "promise-reader"), "Promise check for 2026-12-02, by promise-reader")

    def test_feed(self):
        self.write("2026-12-01", day("2026-12-01", [promise()], [update(published="2026-11-30")]))
        pub = promises.public(self.tmp / "promises", today=dt.date(2026, 12, 2))
        xml = promises.feed(pub)
        import xml.etree.ElementTree as ET
        root = ET.fromstring(xml)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        titles = [e.find("a:title", ns).text for e in root.findall("a:entry", ns)]
        self.assertEqual(len(titles), 2)
        self.assertTrue(titles[0].startswith("In progress: Test Party"), titles)
        self.assertIn("(when first tracked)", xml)        # the status found on the day it was added is not a change
        self.assertTrue(pub["promises"][0]["history"][0]["first"])
        self.assertIn("#/promise/gb-test-2024-ai-law", xml)

    def test_the_repository_tracker(self):
        m = promises.load_model()
        self.assertEqual(set(m["verdicts"]) - set(m["statuses"]), set())
        self.assertIn("open", m["statuses"])
        needs = promises.need_ids()
        all_days = promises.days()
        for d, rec in all_days.items():
            earlier = {k: v for k, v in all_days.items() if k < d}
            self.assertEqual(promises.validate_day(rec, d, m, earlier, needs), [], d)
        self.assertIsNotNone(promises.public())


if __name__ == "__main__":
    unittest.main()
