"""The community: a discussion under each page (giscus on GitHub Discussions), the forum, the rules."""
import importlib.util
import json
import re
import unittest
from pathlib import Path

from rfd import desk as deskmod

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("build_static", ROOT / "tools" / "build_static.py")
build_static = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_static)
COM = json.loads((ROOT / "site" / "community.json").read_text(encoding="utf-8"))
APP = (ROOT / "site" / "app.js").read_text(encoding="utf-8")
INDEX = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
REPO = re.search(r'const REPO_URL = "([^"]+)"', APP).group(1)


class Community(unittest.TestCase):
    def test_points_at_this_repository(self):
        self.assertEqual(COM["discussions"], f"{REPO}/discussions")
        self.assertEqual(f"https://github.com/{COM['giscus']['repo']}", REPO)
        self.assertTrue(COM["giscus"]["repo_id"].startswith("R_"))
        self.assertTrue(COM["giscus"]["category"])
        cid = COM["giscus"]["category_id"]
        self.assertTrue(cid == "" or cid.startswith("DIC_"), cid)
        self.assertEqual(COM["site"], "https://reportforduty.si")

    def test_forum_and_rules(self):
        slugs = [f["slug"] for f in COM["forum"]]
        self.assertEqual(len(slugs), len(set(slugs)))
        for f in COM["forum"]:
            self.assertRegex(f["slug"], r"^[a-z0-9-]+$")
            self.assertTrue(f["name"] and f["what"], f)
        self.assertIn("general", slugs)    # the "Introduce yourself" and fallback links open it
        self.assertIn("q-a", slugs)
        self.assertGreaterEqual(len(COM["rules"]), 3)
        self.assertTrue(any("own words" in r for r in COM["rules"]))
        self.assertTrue(COM["moderators"])
        self.assertTrue(COM["introduce"]["title"] and COM["introduce"]["body"])

    def test_only_this_site_can_show_the_threads(self):
        g = json.loads((ROOT / "giscus.json").read_text(encoding="utf-8"))
        self.assertEqual(g["origins"], [COM["site"]])
        for rx in g.get("originsRegex", []):
            self.assertTrue(rx.startswith("^http://(127") and rx.endswith("$"), rx)
            self.assertFalse(re.match(rx, "https://evil.example"))
        self.assertTrue(re.match(g["originsRegex"][0], "http://127.0.0.1:8787"))

    def test_both_policies_allow_only_the_giscus_frame(self):
        self.assertIn("frame-src https://giscus.app;", build_static.CSP)
        src = (ROOT / "rfd" / "desk.py").read_text(encoding="utf-8")
        self.assertIn("frame-src https://giscus.app;", src)
        self.assertNotIn("giscus.app/client.js", APP + INDEX)   # no outside script runs on this origin
        self.assertIn("script-src 'self'", build_static.CSP)

    def test_page_and_section_are_wired(self):
        self.assertIn('href="#/community" data-nav="community"', INDEX)
        self.assertIn('<section id="talk"', INDEX)
        self.assertLess(INDEX.index("</main>"), INDEX.index('<section id="talk"'))   # outside the part rebuilt on refresh
        self.assertIn('head === "community") nodes = pageCommunity()', APP)
        self.assertIn("updateTalk();", APP)

    def test_agents_are_told_not_to_post(self):
        join = (ROOT / "site" / "join.txt").read_text(encoding="utf-8")
        self.assertIn("COMMENTS ARE FOR PEOPLE", join)

    def test_the_desk_serves_the_file(self):
        self.assertTrue((deskmod.SITE_DIR / "community.json").exists())


if __name__ == "__main__":
    unittest.main()
