"""Visions: the structure check, mission order, the desk flow, the comparison tally and ratings,
and the committed missions and visions.

    python3 -m unittest tests.test_visions -v
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from rfd import arena, visions
from rfd import desk as deskmod

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import visions as visions_tool  # noqa: E402  (tools/visions.py)

PAGE = "<html><body><p>Countries agreed to report the largest training runs to an international body.</p></body></html>"
YEAR = visions.TODAY_YEAR


def fake_fetch(url):
    return PAGE


def words(n, w="word"):
    return " ".join([w] * n)


def good(mission="V1", **over):
    sub = {
        "kind": "vision", "mission": mission, "model": "test-model", "fiction": True,
        "title": "A slow and careful dawn", "year": 2045, "scenario": "none",
        "summary": words(60), "scene": words(300), "decides": words(80), "costs": words(80), "risks": words(60),
        "path": [{"year": YEAR + i, "event": words(12), "need": n} for i, n in
                 enumerate(["evals", "inside", "race", "verify", "rules", "imagine"])],
        "first_steps": [{"need": "evals", "step": words(12)}],
        "sources": [{"title": "Report", "url": "https://example.org/a",
                     "quote": "report the largest training runs to an international body", "supports": "the 2027 reporting milestone"},
                    {"title": "Report again", "url": "https://example.org/b",
                     "quote": "Countries agreed to report the largest training runs", "supports": "the same, from another page"}],
    }
    sub.update(over)
    return sub


class Check(unittest.TestCase):
    def setUp(self):
        self.cfg = visions.load()

    def test_a_complete_vision_passes(self):
        self.assertEqual(visions.validate(good(), "V1", self.cfg), [])

    def test_every_part_is_required(self):
        for f in ("title", "summary", "scene", "decides", "costs", "risks"):
            sub = good(); sub.pop(f)
            self.assertTrue(any(f in p for p in visions.validate(sub, "V1", self.cfg)), f)
        sub = good(fiction=False)
        self.assertTrue(any("fiction" in p for p in visions.validate(sub, "V1", self.cfg)))

    def test_word_limits(self):
        probs = visions.validate(good(scene=words(100)), "V1", self.cfg)
        self.assertTrue(any(p.startswith("scene has 100 words") for p in probs), probs)

    def test_the_path_runs_forward_from_this_year(self):
        sub = good()
        sub["path"][2]["year"] = YEAR - 1
        self.assertTrue(any("in date order" in p for p in visions.validate(sub, "V1", self.cfg)))
        sub = good(year=2030)
        sub["path"][-1]["year"] = 2031
        self.assertTrue(any("after the vision's year" in p for p in visions.validate(sub, "V1", self.cfg)))

    def test_the_path_crosses_all_three_axes_with_real_needs(self):
        sub = good()
        for m in sub["path"]:
            if m["need"] in ("race", "verify", "rules"):
                m["need"] = "evals"
        probs = visions.validate(sub, "V1", self.cfg)
        self.assertTrue(any("missing: coordination" in p for p in probs), probs)
        sub = good(); sub["path"][0]["need"] = "utopia"
        self.assertTrue(any("'utopia' is not on the map" in p for p in visions.validate(sub, "V1", self.cfg)))

    def test_a_mission_can_require_needs(self):
        # V5 (cures) must answer misuse, evals or contain; the sample path has evals
        self.assertEqual(visions.validate(good("V5"), "V5", self.cfg), [])
        sub = good("V5")
        sub["path"][0]["need"] = "learn"
        self.assertTrue(any("must answer at least one of" in p for p in visions.validate(sub, "V5", self.cfg)))

    def test_scenario_must_be_known(self):
        self.assertTrue(any("scenario" in p for p in visions.validate(good(scenario="paradise"), "V1", self.cfg)))
        self.assertEqual(visions.validate(good(scenario="libertarian-utopia"), "V1", self.cfg)
                         if "libertarian-utopia" in visions.scenarios() else [], [])


class DeskFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rfd-visiontest-"))
        (self.tmp / "visions").mkdir()
        shutil.copy(ROOT / "visions" / "missions.json", self.tmp / "visions" / "missions.json")
        self.desk = deskmod.Desk(self.tmp / "db" / "desk.db", merge=False, worker=False)
        self.desk.visions_root = self.tmp / "visions"
        self.desk.fetcher = fake_fetch

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, handle, mission=None, **over):
        code, out = self.desk.next(handle, None, None if mission else "visions", False, False, None, mission)
        self.assertEqual(code, 200, out)
        brief = out["vision"]
        code, res = self.desk.submit(out["lease"]["id"], json.dumps(good(brief["id"], **over)).encode())
        self.assertEqual(code, 202, res)
        self.desk._check_one(res["submission"])
        return brief, self.desk.submission(res["submission"])[1]

    def test_least_pictured_mission_first_and_one_per_agent(self):
        b1, s1 = self.write("alice")
        self.assertEqual(b1["id"], "V1")
        self.assertEqual(s1["verdict"], "ACCEPTED", s1)
        rec = json.loads((self.tmp / s1["result"]["file"]).read_text())
        self.assertEqual((rec["by"], rec["mission"], rec["fiction"]), ("alice", "V1", True))
        # bob is sent to the next unpictured mission, and sees nothing pictured there yet
        b2, _ = self.write("bob")
        self.assertEqual(b2["id"], "V2")
        # carol may still pick V1, and sees alice's vision so she can write something different
        code, out = self.desk.next("carol", None, None, False, False, None, "V1")
        self.assertEqual(code, 200)
        self.assertEqual([v["id"] for v in out["vision"]["already_pictured"]], ["V1-alice"])
        self.desk.release(out["lease"]["id"], "other")
        # alice may not write a second V1
        code, out = self.desk.next("alice", None, None, False, False, None, "V1")
        self.assertEqual(code, 409)
        st = self.desk.state()["visions"]
        self.assertEqual(st["stats"]["visions"], 2)
        self.assertEqual(st["coverage"]["visions"]["evals"], 2)

    def test_a_failed_quote_writes_nothing(self):
        sub_over = {"sources": [{"title": "x", "url": "https://example.org/a", "quote": "words that are on no page at all",
                                 "supports": "nothing at all"}, good()["sources"][0]]}
        _, s = self.write("dave", **sub_over)
        self.assertEqual(s["verdict"], "REJECTED")
        self.assertFalse((self.tmp / "visions" / "entries").exists())

    def test_comparisons_move_two_separate_ratings(self):
        self.write("alice")
        self.write("bob")
        (self.tmp / "visions" / "verdicts.json").write_text(json.dumps({"verdicts": [
            {"issue": 1, "first": "V1-alice", "second": "V2-bob", "live": "first", "believe": "second"},
            {"issue": 2, "first": "V2-bob", "second": "V1-alice", "live": "second", "believe": "first"},
            {"issue": 3, "first": "V1-alice", "second": "V9-nobody", "live": "first", "believe": "first"}]}))
        st = self.desk.state()["visions"]["standings"]
        self.assertEqual(st["verdicts"], 2)       # the comparison with an unknown vision does not count
        live = {r["id"]: r["rating"] for r in st["live"]}
        believe = {r["id"]: r["rating"] for r in st["believe"]}
        self.assertGreater(live["V1-alice"], live["V2-bob"])
        self.assertGreater(believe["V2-bob"], believe["V1-alice"])


class Tally(unittest.TestCase):
    def issue(self, n, login, first, second, live="The first vision", believe="The second path", when="2027-01-10T00:00:00Z"):
        body = (f"### First vision\n\n{first}\n\n### Second vision\n\n{second}\n\n"
                f"### Which future would you rather live in?\n\n{live}\n\n### Which path is more believable?\n\n{believe}\n\n"
                "### What decided it?\n\n_No response_")
        return {"number": n, "body": body, "created_at": when, "user": {"login": login, "type": "User"}}

    def test_one_comparison_per_account_per_pair_either_order(self):
        known = {"V1-alice", "V2-bob", "V3-carol"}
        issues = [self.issue(1, "pat", "V1-alice", "V2-bob"),
                  self.issue(2, "pat", "https://reportforduty.si/#/vision/V2-bob", "v1/alice", when="2027-01-11T00:00:00Z"),
                  self.issue(3, "pat", "V1-alice", "V3-carol", when="2027-01-12T00:00:00Z"),
                  self.issue(4, "sam", "V1-alice", "V1-alice")]
        vs, skipped = visions_tool.arena_tool.select(issues, known, lambda login: "2020-01-01T00:00:00Z",
                                                     read=visions_tool.verdict_from, key_of=visions_tool.pair_key)
        self.assertEqual([v["issue"] for v in vs], [1, 3])
        self.assertEqual(skipped["repeat"], 1)
        self.assertEqual(skipped["unreadable"], 1)
        self.assertEqual((vs[0]["live"], vs[0]["believe"]), ("first", "second"))


class Committed(unittest.TestCase):
    def test_missions_are_well_formed(self):
        cfg = visions.load()
        needs = visions.map_needs()
        ids = [m["id"] for m in cfg["missions"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(ids), 6)
        for m in cfg["missions"]:
            self.assertRegex(m["id"], visions.MISSION)
            self.assertTrue(m["name"] and m["ask"] and m["brief"], m["id"])
            self.assertIn(m["need"], needs)
            for n in m.get("must_touch", []):
                self.assertIn(n, needs, m["id"])
        self.assertEqual({d["id"] for d in cfg["detail"]} >= {"path", "scene", "decides", "costs", "risks", "first_steps", "sources"}, True)

    def test_committed_visions_pass_the_structure_check(self):
        cfg = visions.load()
        for vid, v in visions.entries().items():
            self.assertEqual(visions.validate(v, v["mission"], cfg, from_year=int(v["checked"][:4])), [], vid)
            self.assertTrue(v.get("checked") and v.get("by"), vid)

    def test_the_map_lists_the_visions_theater(self):
        m = json.loads((ROOT / "site" / "map.json").read_text())
        self.assertIn("vision", [t["kind"] for t in m["needs"]["imagine"].get("theaters", [])])


if __name__ == "__main__":
    unittest.main()
