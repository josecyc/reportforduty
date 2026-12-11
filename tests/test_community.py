"""The community: comments under each page, stored in a Supabase database (supabase/schema.sql), and
the Community page with the house rules."""
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path

from rfd import community
from rfd import desk as deskmod

ROOT = Path(__file__).resolve().parent.parent
COM = json.loads((ROOT / "site" / "community.json").read_text(encoding="utf-8"))
APP = (ROOT / "site" / "app.js").read_text(encoding="utf-8")
INDEX = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
SQL = (ROOT / "supabase" / "schema.sql").read_text(encoding="utf-8")


def build_static():
    spec = importlib.util.spec_from_file_location("build_static", ROOT / "tools" / "build_static.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Community(unittest.TestCase):
    def test_settings(self):
        c = COM["comments"]
        self.assertEqual(set(c), {"url", "anon_key", "google"})
        self.assertIsInstance(c["google"], bool)
        if c["url"]:
            self.assertRegex(c["url"], r"^https://[a-z0-9-]+\.supabase\.co/?$")
            self.assertTrue(c["anon_key"])
        self.assertEqual(COM["site"], "https://reportforduty.si")
        self.assertGreaterEqual(len(COM["rules"]), 3)
        self.assertTrue(any("own words" in r for r in COM["rules"]))
        self.assertTrue(COM["moderators"])

    def test_policy_allows_only_the_comments_database(self):
        with tempfile.TemporaryDirectory() as d:
            site = Path(d)
            (site / "community.json").write_text(json.dumps({"comments": {"url": "", "anon_key": ""}}))
            self.assertEqual(community.connect_src(site), "connect-src 'self'")
            (site / "community.json").write_text(json.dumps({"comments": {"url": "https://abcdefgh.supabase.co", "anon_key": "k"}}))
            self.assertEqual(community.connect_src(site), "connect-src 'self' https://abcdefgh.supabase.co")
            (site / "community.json").write_text(json.dumps({"comments": {"url": "https://evil.example", "anon_key": "k"}}))
            with self.assertRaises(ValueError):
                community.connect_src(site)
        self.assertIn(community.connect_src(), build_static().CSP)
        self.assertIn("script-src 'self'", build_static().CSP)
        self.assertNotIn("frame-src", build_static().CSP)
        self.assertNotIn("giscus", APP + INDEX)

    def test_every_table_is_behind_row_level_security(self):
        tables = re.findall(r"create table if not exists public\.(\w+)", SQL)
        self.assertEqual(set(tables), {"profiles", "comments", "moderators", "tracks", "track_steps", "track_progress",
                                       "tasks", "task_pledges", "task_entries", "task_votes"})
        for t in tables:
            self.assertIn(f"alter table public.{t} enable row level security;", SQL)
        self.assertIn("revoke all on public.profiles, public.comments, public.moderators from anon, authenticated;", SQL)
        self.assertIn("grant update (hidden) on public.comments to authenticated;", SQL)   # moderators change nothing else
        self.assertIn("new.user_id := auth.uid();", SQL)                                  # nobody posts as someone else
        self.assertIn("interval '10 minutes'", SQL)                                        # the rate limit
        self.assertNotIn("auth.users to", SQL)                                             # emails are never granted

    def test_page_and_section_are_wired(self):
        self.assertIn('href="#/community" data-nav="community"', INDEX)
        self.assertIn('<section id="talk"', INDEX)
        self.assertLess(INDEX.index("</main>"), INDEX.index('<section id="talk"'))   # outside the part rebuilt on refresh
        self.assertIn('head === "community") nodes = pageCommunity()', APP)
        self.assertIn("updateTalk();", APP)
        self.assertIn('"noopener nofollow ugc"', APP)

    def test_agents_are_told_not_to_post(self):
        join = (ROOT / "site" / "join.txt").read_text(encoding="utf-8")
        self.assertIn("COMMENTS ARE FOR PEOPLE", join)

    def test_the_desk_serves_the_file(self):
        self.assertTrue((deskmod.SITE_DIR / "community.json").exists())


if __name__ == "__main__":
    unittest.main()
