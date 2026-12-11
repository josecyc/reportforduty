"""Prize pools for tasks (site/tasks.json, site/app.js pageTask, supabase/schema.sql). The database
enforces when entries and voting close, so its copy of the dates must match the page's."""
import datetime as dt
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASKS = json.loads((ROOT / "site" / "tasks.json").read_text(encoding="utf-8"))
SQL = (ROOT / "supabase" / "schema.sql").read_text(encoding="utf-8")
APP = (ROOT / "site" / "app.js").read_text(encoding="utf-8")


def seeded():
    block = SQL.split("insert into public.tasks (id, entries_close, votes_close) values", 1)[1].split("on conflict", 1)[0]
    return {t: (e, v) for t, e, v in re.findall(r"\('([a-z0-9-]+)', '(\d{4}-\d\d-\d\d) 23:59:59\+00', '(\d{4}-\d\d-\d\d) 23:59:59\+00'\)", block)}


class Tasks(unittest.TestCase):
    def test_shape(self):
        ids = [t["id"] for t in TASKS["tasks"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(TASKS["lede"] and TASKS["how"] and TASKS["rules"])
        for t in TASKS["tasks"]:
            self.assertRegex(t["id"], r"^[a-z0-9-]{1,40}$")
            for k in ("eyebrow", "title", "summary", "why", "brief", "judging"):
                self.assertTrue(t[k], k)
            for k in ("title", "by", "date", "url", "passage"):
                self.assertTrue(t["source"][k], k)
            self.assertTrue(t["source"]["url"].startswith("https://"))
            self.assertIn(t["permission"]["status"], ("not_asked", "asked", "granted", "declined"))
            self.assertTrue(t["permission"]["note"])
            opens, ec, vc = (dt.date.fromisoformat(t[k]) for k in ("opens", "entries_close", "votes_close"))
            self.assertLess(opens, ec)
            self.assertLess(ec, vc)
            self.assertEqual(t["currency"], "USD")
            self.assertGreaterEqual(t["min_pledge"], 5)   # the database's lowest amount

    def test_database_has_the_same_dates(self):
        self.assertEqual(seeded(), {t["id"]: (t["entries_close"], t["votes_close"]) for t in TASKS["tasks"]})

    def test_database_rules(self):
        tail = SQL.split("-- Prize pools for tasks", 1)[1]
        for table in ("tasks", "task_pledges", "task_entries", "task_votes"):
            self.assertIn(f"alter table public.{table} enable row level security", tail)
        self.assertIn("now() > t.votes_close", tail.split("create or replace function public.task_tally", 1)[1])   # hidden until the close
        self.assertIn("you cannot vote for your own entry", tail)
        self.assertIn("only accounts made before entries closed can vote", tail)
        self.assertNotIn("user_id", tail.split("grant select (", 1)[1].split(")", 1)[0])   # the public key never reads who entered

    def test_page_is_wired(self):
        self.assertIn('head === "tasks"', APP)
        self.assertIn('fetch("tasks.json"', APP)
        for rpc in ("task_pool", "task_totals", "task_tally"):
            self.assertIn(f"/rest/v1/rpc/{rpc}", APP)
            self.assertIn(f"function public.{rpc}(", SQL)


if __name__ == "__main__":
    unittest.main()
