"""The daily risk model (rfd/risk.py): anchors, capped steps that fade, and the judge for a day's news."""
import datetime as dt
import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path

from rfd import results, risk

ROOT = Path(__file__).resolve().parent.parent

MODEL = {
    "start": "2026-12-01",
    "method": "test",
    "rules": {"sizes": {"small": 0.05, "medium": 0.1, "large": 0.2}, "half_life_days": 180, "max_drift": 1.0,
              "max_items_per_day": 12, "max_items_per_risk_per_day": 3, "max_move_per_risk_per_day": 0.2,
              "max_source_age_days": 7, "trusted_readers": ["risk-reader"]},
    "risks": [
        {"id": "control", "name": "Loss of control", "question": "q", "horizon": 2100, "needs": ["oversee"],
         "anchor": {"p": 0.05, "what": "w", "who": "x", "date": "2024-01-01", "url": "https://example.org/a", "quote": "five percent"}},
        {"id": "jobs", "name": "Mass unemployment", "question": "q", "horizon": 2035, "needs": [],
         "anchor": {"p": 0.2, "what": "w", "who": "x", "date": "2024-01-01", "url": "https://example.org/b", "quote": "twenty percent"}},
    ],
}
PAGE = "<html><body><p>Lab says its agents now write most of its training code, a first.</p></body></html>"


def item(risk_id="control", direction="up", size="small", url="https://example.org/news1", published="2026-12-02"):
    return {"risk": risk_id, "direction": direction, "size": size, "headline": "Lab says agents write most training code",
            "why": "Automated AI research inside labs is the main path to loss of control in this model.",
            "sources": [{"url": url, "quote": "its agents now write most of its training code", "published": published}]}


def day(date, items, by="risk-reader"):
    return {"by": by, "date": date, "reader": "Claude agent (daily)", "items": items}


class Model(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "risk" / "news").mkdir(parents=True)
        (self.tmp / "risk" / "model.json").write_text(json.dumps(MODEL))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self, date, rec):
        (self.tmp / "risk" / "news" / f"{date}.json").write_text(json.dumps(rec))

    def test_anchor_alone(self):
        p = risk.public(self.tmp / "risk", today=dt.date(2026, 12, 5))
        c = p["risks"][0]
        self.assertAlmostEqual(c["today"], 0.05, places=5)
        self.assertEqual(len(c["series"]), 5)
        self.assertEqual(c["series"][0][0], "2026-12-01")

    def test_a_step_moves_then_fades(self):
        self.write("2026-12-02", day("2026-12-02", [item(size="medium")]))
        m = risk.load_model(self.tmp / "risk")
        st = [s for s in risk.steps(m, risk.news(self.tmp / "risk")) if s["risk"] == "control"]
        r = m["risks"][0]
        before = risk.level(m, r, st, dt.date(2026, 12, 1))
        on = risk.level(m, r, st, dt.date(2026, 12, 2))
        half = risk.level(m, r, st, dt.date(2026, 12, 2) + dt.timedelta(days=180))
        self.assertAlmostEqual(before, 0.05, places=6)
        self.assertAlmostEqual(on, risk.sigmoid(risk.logit(0.05) + 0.1), places=6)
        self.assertAlmostEqual(half, risk.sigmoid(risk.logit(0.05) + 0.05), places=6)
        p = risk.public(self.tmp / "risk", today=dt.date(2026, 12, 3))
        self.assertGreater(p["risks"][0]["today"], p["risks"][0]["month_ago"])
        self.assertEqual(p["risks"][0]["items"][0]["headline"], "Lab says agents write most training code")
        self.assertAlmostEqual(p["risks"][1]["today"], 0.2, places=5)      # other risks untouched

    def test_drift_is_capped(self):
        for i in range(30):
            d = (dt.date(2026, 12, 1) + dt.timedelta(days=i)).isoformat()
            self.write(d, day(d, [item(size="large", url=f"https://example.org/n{i}", published=d)]))
        m = risk.load_model(self.tmp / "risk")
        st = risk.steps(m, risk.news(self.tmp / "risk"))
        p = risk.level(m, m["risks"][0], [s for s in st if s["risk"] == "control"], dt.date(2026, 12, 31))
        self.assertAlmostEqual(p, risk.sigmoid(risk.logit(0.05) + 1.0), places=6)
        self.assertLess(p, 0.13)

    def test_validation(self):
        ok = day("2026-12-02", [item()])
        self.assertEqual(risk.validate_news(ok, "2026-12-02", MODEL, today=dt.date(2026, 12, 2)), [])
        self.assertEqual(risk.validate_news(day("2026-12-02", []), "2026-12-02", MODEL, today=dt.date(2026, 12, 2)), [])
        bad = [
            (day("2026-12-03", [item()]), "the date in the file name"),
            (day("2026-12-02", [item(risk_id="nope")]), '"risk" must be one of'),
            (day("2026-12-02", [item(size="huge")]), '"size" must be one of'),
            (day("2026-12-02", [item(published="2026-10-01")]), "must be from the 7 days before it"),
            (day("2026-12-02", [item(url="http://example.org/x")]), "https address"),
            (day("2026-12-02", [item(size="large"), item(size="small", url="https://example.org/n2")]), "the most a day may move"),
            (day("2026-12-02", [item(url=f"https://example.org/m{i}") for i in range(4)]), "at most 3 items a day"),
            (day("2026-11-20", [item(published="2026-11-19")]), "the model starts on"),
        ]
        for rec, why in bad:
            problems = risk.validate_news(rec, rec["date"] if rec["date"] != "2026-12-03" else "2026-12-02", MODEL, today=dt.date(2026, 12, 2))
            self.assertTrue(any(why in p for p in problems), (why, problems))
        earlier = {"2026-12-01": day("2026-12-01", [item(published="2026-12-01")])}
        again = risk.validate_news(day("2026-12-02", [item()]), "2026-12-02", MODEL, earlier, today=dt.date(2026, 12, 2))
        self.assertTrue(any("already counted" in p for p in again), again)

    def test_judge_on_a_pull_request(self):
        base = self.tmp
        data = json.dumps(day("2026-12-02", [item()])).encode()
        fetch = lambda url: PAGE  # noqa: E731
        r = results.judge("risk/news/2026-12-02.json", data, base, "risk-reader", fetcher=fetch)
        self.assertTrue(r["ok"], r)
        self.assertTrue(r["trusted"])
        self.assertEqual((r["kind"], r["mission"]), ("news", "2026-12-02"))

    def test_only_trusted_readers_merge_on_their_own(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("judge_pr", ROOT / "tools" / "judge_pr.py")
        jp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(jp)
        fetch = lambda url: PAGE  # noqa: E731
        trusted = results.judge("risk/news/2026-12-02.json", json.dumps(day("2026-12-02", [item()])).encode(),
                                self.tmp, "risk-reader", fetcher=fetch) | {"change": "added", "file": "risk/news/2026-12-02.json"}
        stranger = results.judge("risk/news/2026-12-02.json", json.dumps(day("2026-12-02", [item()], by="someone")).encode(),
                                 self.tmp, "someone", fetcher=fetch) | {"change": "added", "file": "risk/news/2026-12-02.json"}
        self.assertTrue(stranger["ok"])
        self.assertTrue(jp.auto_merge([trusted]))
        self.assertFalse(jp.auto_merge([stranger]))
        self.assertIn("a person reads it", stranger["summary"])
        missing = results.judge("risk/news/2026-12-02.json", json.dumps(day("2026-12-02", [item()])).encode(),
                                self.tmp, "risk-reader", fetcher=lambda url: "<p>nothing here</p>")
        self.assertFalse(missing["ok"])

    def test_the_repository_model(self):
        if not (ROOT / "risk" / "model.json").exists():
            self.skipTest("no model yet")
        m = risk.load_model()
        needs = json.loads((ROOT / "site" / "map.json").read_text(encoding="utf-8"))["needs"]
        ids = [r["id"] for r in m["risks"]]
        self.assertEqual(len(ids), len(set(ids)))
        for r in m["risks"]:
            a = r["anchor"]
            self.assertTrue(0 < a["p"] < 1 and a["url"].startswith("https://") and a["quote"] and a["date"], r["id"])
            self.assertTrue(r["question"] and r["name"] and r["drivers"], r["id"])
            for n in r["needs"]:
                self.assertIn(n, needs, r["id"])
            for f in r.get("forecasts", []):
                self.assertIn(f["source"], ("manifold", "polymarket", "kalshi"), r["id"])
                self.assertIn(f["match"], ("same", "related"), r["id"])
        for d, rec in risk.news().items():
            self.assertEqual(risk.validate_news(rec, d, m, {k: v for k, v in risk.news().items() if k < d}), [], d)
        self.assertTrue(math.isclose(sum(m["rules"]["sizes"].values()), 0.35))


if __name__ == "__main__":
    unittest.main()
