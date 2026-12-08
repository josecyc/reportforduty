"""Who represents where (site/reps/, written by tools/reps.py from official open data): the lists are
complete, every seat has a shape and a way to write, and known places land in the right seat. Runs on
the committed files, without the network; the weekly job (reps.yml) runs it on fresh data before
committing."""
import collections
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
R = ROOT / "site" / "reps"
APP = (ROOT / "site" / "app.js").read_text(encoding="utf-8")


def load(name):
    return json.loads((R / name).read_text(encoding="utf-8"))


spec = importlib.util.spec_from_file_location("reps", ROOT / "tools" / "reps.py")
reps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reps)


class UnitedStates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.us, cls.shapes, cls.zips = load("us.json"), load("us-shapes.json")["shapes"], load("us-zips.json")["zips"]

    def test_every_state_has_two_senators_and_every_member_a_way_to_write(self):
        sen = collections.Counter(m["state"] for m in self.us["members"] if m["chamber"] == "senate")
        self.assertEqual(len(sen), 50)
        self.assertTrue(all(n == 2 for n in sen.values()))
        for m in self.us["members"]:
            self.assertTrue(m["name"] and m["office"])
            self.assertTrue(m["form"] or m["url"] or m["chamber"] == "house", m["name"])   # the page falls back to the official finder
            for u in (m["form"], m["url"]):
                self.assertTrue(not u or u.startswith("https://") or u.startswith("http://"), u)

    def test_districts_and_shapes_agree(self):
        keys = {s["id"] for s in self.shapes}
        self.assertEqual(set(self.us["districts"]), keys)
        self.assertGreaterEqual(len(keys), 435)
        house = {m["district"] for m in self.us["members"] if m["chamber"] == "house"}
        self.assertLessEqual(house, keys)                       # every member's district can be found
        self.assertLessEqual(len(keys - house), 10)             # a few seats may be vacant
        for ks in self.zips.values():
            self.assertLessEqual(set(ks), keys)

    def test_known_places(self):
        for lon, lat, want in [(-77.0091, 38.8899, "DC-00"), (-122.4193, 37.7793, "CA-11"), (-149.9003, 61.2181, "AK-00"),
                               (-97.7431, 30.2672, "TX-37"), (-157.8583, 21.3069, "HI-01")]:
            self.assertEqual(reps.locate(self.shapes, lon, lat), [want])
        self.assertEqual(self.zips["43210"], ["OH-03"])
        self.assertEqual(reps.locate(self.shapes, -0.1248, 51.4995), [])   # London is not in a US district


class UnitedKingdom(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.uk, cls.shapes = load("uk.json"), load("uk-shapes.json")["shapes"]

    def test_every_seat_has_an_mp_a_shape_and_a_way_to_write(self):
        seats = {s["id"] for s in self.shapes}
        self.assertEqual(len(seats), 650)
        self.assertEqual(set(self.uk["constituencies"]), seats)
        self.assertLessEqual({m["constituency"] for m in self.uk["members"]}, seats)
        with_email = [m for m in self.uk["members"] if m["email"]]
        self.assertGreaterEqual(len(with_email), 600)
        for m in with_email:
            self.assertRegex(m["email"], r"^[^@\s]+@[^@\s]+\.[a-z]+$")
        for m in self.uk["members"]:
            self.assertTrue(m["email"] or m["url"])

    def test_known_places(self):
        self.assertEqual(reps.locate(self.shapes, -0.1248, 51.4995), ["Cities of London and Westminster"])
        self.assertEqual(reps.locate(self.shapes, -2.2453, 53.4794), ["Manchester Central"])
        self.assertEqual(reps.locate(self.shapes, -99.1332, 19.4326), [])


class Page(unittest.TestCase):
    def test_the_page_matches_locations_itself(self):
        self.assertIn("function decodeRing(r)", APP)
        self.assertIn("x / 1e4", APP)                     # the same scale as tools/reps.py
        self.assertEqual(reps.SCALE, 10000)
        self.assertIn("fetch(`reps/${kind}.json`)", APP)  # from this site, not a third party
        self.assertIn("navigator.geolocation.getCurrentPosition", APP)
        build = (ROOT / "tools" / "build_static.py").read_text(encoding="utf-8")
        self.assertIn('("media", "reps")', build)


if __name__ == "__main__":
    unittest.main()
