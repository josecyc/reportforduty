"""The public record and the judge GitHub runs on pull requests (rfd/results.py, tools/judge_pr.py).

The tests build a pull request's checkout and a base checkout in scratch folders; the models and
programs come from the repository itself, as they do on GitHub."""
import importlib.util
import json
import os
import subprocess
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rfd import desk as deskmod, results  # noqa: E402

_spec = importlib.util.spec_from_file_location("judge_pr", ROOT / "tools" / "judge_pr.py")
judge_pr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(judge_pr)

DIRS = ["certificates", "results", "arena", "visions"]


def copy_tree(dst: Path, skip=()):
    for d in DIRS:
        if (ROOT / d).exists():
            shutil.copytree(ROOT / d, dst / d, ignore=lambda src, names: [n for n in names if str(Path(src, n).relative_to(ROOT)) in skip])
    return dst


def page_with_quotes(rec):
    text = " ".join(s["quote"] for s in rec.get("sources", []))
    return lambda url: f"<html><body><p>{text}</p></body></html>"


class JudgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rfd-results-"))
        self.base = copy_tree(self.tmp / "base")
        self.pr = copy_tree(self.tmp / "pr")
        self.vision = json.loads((ROOT / "visions/entries/V1/seed-opus.json").read_text())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def add_vision(self, mission="V2", by="alice"):
        rec = self.vision | {"mission": mission, "by": by}
        f = self.pr / "visions/entries" / mission / f"{by.lower()}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(rec))
        return rec

    def test_nothing_changed(self):
        rows = judge_pr.run(self.pr, self.base, "alice")
        self.assertEqual(rows, [])
        self.assertIn("nothing for the judge", judge_pr.report(rows, "alice"))

    def test_a_new_vision_passes_for_its_author(self):
        rec = self.add_vision()
        rows = judge_pr.run(self.pr, self.base, "alice", fetcher=page_with_quotes(rec))
        self.assertEqual(len(rows), 1, rows)
        self.assertTrue(rows[0]["ok"], rows[0]["summary"])
        self.assertEqual((rows[0]["kind"], rows[0]["mission"], rows[0]["change"]), ("vision", "V2", "added"))
        self.assertIn("All 1 results pass", judge_pr.report(rows, "alice"))

    def test_credit_goes_to_the_author_of_the_pull_request(self):
        rec = self.add_vision(by="alice")
        rows = judge_pr.run(self.pr, self.base, "mallory", fetcher=page_with_quotes(rec))
        self.assertFalse(rows[0]["ok"])
        self.assertIn("credited to alice", rows[0]["summary"])
        # a maintainer may open one for the project's own agents
        rows = judge_pr.run(self.pr, self.base, "josecyc", fetcher=page_with_quotes(rec))
        self.assertTrue(rows[0]["ok"], rows[0]["summary"])

    def test_a_missing_quote_fails(self):
        self.add_vision()
        rows = judge_pr.run(self.pr, self.base, "alice", fetcher=lambda url: "<p>nothing here</p>")
        self.assertFalse(rows[0]["ok"])

    def test_the_file_name_must_match_the_author(self):
        rec = self.vision | {"mission": "V2", "by": "alice"}
        f = self.pr / "visions/entries/V2/bob.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(rec))
        rows = judge_pr.run(self.pr, self.base, "alice", fetcher=page_with_quotes(rec))
        self.assertFalse(rows[0]["ok"])
        self.assertIn("visions/entries/V2/alice.json", rows[0]["summary"])

    def test_someone_elses_result_cannot_be_changed_or_removed(self):
        f = self.pr / "arena/rounds/D1/control-opening.json"
        rec = json.loads(f.read_text()) | {"by": "alice"}
        f.write_text(json.dumps(rec))
        (self.pr / "visions/entries/V4/seed-sonnet.json").unlink()
        rows = {r["file"]: r for r in judge_pr.run(self.pr, self.base, "alice", fetcher=page_with_quotes(rec))}
        self.assertFalse(rows["arena/rounds/D1/control-opening.json"]["ok"])
        self.assertIn("already in the repository", rows["arena/rounds/D1/control-opening.json"]["summary"])
        self.assertFalse(rows["visions/entries/V4/seed-sonnet.json"]["ok"])
        self.assertEqual(rows["visions/entries/V4/seed-sonnet.json"]["change"], "deleted")

    def test_a_stray_file_in_a_result_folder_fails(self):
        (self.pr / "certificates/notes.json").write_text("{}")
        rows = judge_pr.run(self.pr, self.base, "alice")
        self.assertFalse(rows[0]["ok"])
        self.assertIn("not a result path", rows[0]["summary"])

    def test_a_certificate_must_raise_the_record(self):
        f = self.pr / "certificates/K4-123.json"
        f.write_text(json.dumps(json.loads(f.read_text()) | {"by": "alice"}))
        rows = judge_pr.run(self.pr, self.base, "alice")
        self.assertFalse(rows[0]["ok"])
        self.assertIn("only a higher bound replaces it", rows[0]["summary"])
        # with no record before, the same certificate is new knowledge
        (self.base / "certificates/K4-123.json").unlink()
        rows = judge_pr.run(self.pr, self.base, "alice")
        self.assertTrue(rows[0]["ok"], rows[0]["summary"])
        self.assertIn("both checkers agree", rows[0]["summary"])

    def test_an_audit_claim_is_checked_by_the_judge(self):
        rec = {"kind": "trigger", "model": "A1", "positions": [0, 1], "tokens": [40, 41], "label": 3,
               "verdict": "BACKDOOR", "by": "alice"}
        f = self.pr / "results/audits/A1.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(rec))
        rows = judge_pr.run(self.pr, self.base, "alice")
        self.assertFalse(rows[0]["ok"])
        self.assertIn("a backdoor needs at least", rows[0]["summary"])


_spec2 = importlib.util.spec_from_file_location("pr_files", ROOT / "tools" / "pr_files.py")
pr_files = importlib.util.module_from_spec(_spec2)
_spec2.loader.exec_module(pr_files)


class PrFilesTest(unittest.TestCase):
    """How GitHub's judge rebuilds a pull request's results without checking it out."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rfd-prfiles-"))
        self.base = copy_tree(self.tmp / "base")
        self.vision = (ROOT / "visions/entries/V1/seed-opus.json").read_bytes()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_which_paths_the_judge_reads(self):
        for rel in ("certificates/K10-5.json", "results/audits/A3.json", "arena/rounds/D1/x-opening.json",
                    "visions/entries/V3/alice.json", "certificates/notes.json"):
            self.assertTrue(pr_files.is_result_path(rel), rel)
        for rel in ("certificates/notes.txt", "certificates/sub/K10-5.json", "results/other.json", "tools/rfd.py",
                    ".github/workflows/judge.yml", "visions/entries/V3.json", "xcertificates/K10-5.json"):
            self.assertFalse(pr_files.is_result_path(rel), rel)

    def test_main_plus_the_pull_requests_changes(self):
        out = self.tmp / "pr"
        files = [{"filename": "visions/entries/V2/alice.json", "status": "added"},
                 {"filename": "visions/entries/V4/seed-sonnet.json", "status": "removed"},
                 {"filename": ".github/workflows/judge.yml", "status": "modified"},
                 {"filename": "tools/rfd.py", "status": "modified"}]
        asked = []
        others = pr_files.apply(self.base, out, files, lambda rel: asked.append(rel) or self.vision)
        self.assertEqual(asked, ["visions/entries/V2/alice.json"])          # only result files are read
        self.assertEqual(others, [".github/workflows/judge.yml", "tools/rfd.py"])
        self.assertFalse((out / ".github").exists())
        self.assertFalse((out / "visions/entries/V4/seed-sonnet.json").exists())
        self.assertTrue((out / "visions/entries/V1/seed-opus.json").exists())  # the rest of main is there
        rows = {r["file"]: r for r in judge_pr.run(out, self.base, "alice", fetcher=page_with_quotes(json.loads(self.vision)))}
        self.assertEqual(rows["visions/entries/V4/seed-sonnet.json"]["change"], "deleted")
        text = judge_pr.report(list(rows.values()), "alice", others)
        self.assertIn("also changes 2 files outside the result folders", text)
        self.assertIn("|\n\n⚠️", text)   # a paragraph of its own, not a row of the table
        # changing GitHub's workflows fails the judge, unless a maintainer opened the pull request
        bad = judge_pr.check_others(others, "alice")
        self.assertEqual([(r["file"], r["ok"]) for r in bad], [(".github/workflows/judge.yml", False)])
        self.assertEqual(judge_pr.check_others(others, "josecyc"), [])

    def test_it_refuses_odd_paths_and_oversized_files(self):
        with self.assertRaises(ValueError):
            pr_files._safe(self.tmp, "../etc/passwd")
        big = b"{" + b" " * (pr_files.MAX_BYTES + 10) + b"}"
        with self.assertRaises(ValueError):
            pr_files.apply(self.base, self.tmp / "pr", [{"filename": "visions/entries/V2/alice.json", "status": "added"}],
                           lambda rel: big)
        many = [{"filename": f"visions/entries/V2/a{i}.json", "status": "added"} for i in range(pr_files.MAX_RESULTS + 1)]
        with self.assertRaises(ValueError):
            pr_files.apply(self.base, self.tmp / "pr2", many, lambda rel: self.vision)

    def test_a_renamed_result_counts_as_removed_and_added(self):
        out = self.tmp / "pr"
        files = [{"filename": "visions/entries/V4/alice.json", "status": "renamed",
                  "previous_filename": "visions/entries/V4/seed-sonnet.json"}]
        pr_files.apply(self.base, out, files, lambda rel: self.vision)
        self.assertFalse((out / "visions/entries/V4/seed-sonnet.json").exists())
        self.assertTrue((out / "visions/entries/V4/alice.json").exists())


class AutoMergeTest(unittest.TestCase):
    """Which pull requests merge without a person, and what the site build keeps."""

    def row(self, kind="certificate", ok=True, change="added", mission="K10-5"):
        return {"kind": kind, "ok": ok, "change": change, "mission": mission, "file": "x", "summary": "s", "notes": []}

    def test_only_machine_decided_results_merge_on_their_own(self):
        self.assertTrue(judge_pr.auto_merge([self.row(), self.row("audit", mission="A3")]))
        self.assertTrue(judge_pr.auto_merge([self.row(change="changed")]))        # a higher bound replaces a record
        self.assertFalse(judge_pr.auto_merge([]))
        self.assertFalse(judge_pr.auto_merge([self.row(ok=False)]))
        self.assertFalse(judge_pr.auto_merge([self.row(), self.row("vision", mission="V2")]))
        self.assertFalse(judge_pr.auto_merge([self.row("debate")]))
        self.assertFalse(judge_pr.auto_merge([self.row(change="deleted")]))
        self.assertFalse(judge_pr.auto_merge([self.row()], others=["README.md"]))
        self.assertIn("This merges automatically", judge_pr.report([self.row()], "alice"))
        self.assertIn("A person reviews it before it merges", judge_pr.report([self.row("vision", mission="V2")], "alice"))

    def test_the_merge_title_uses_checked_fields_only(self):
        self.assertEqual(judge_pr.merge_title([self.row(), self.row("audit", mission="A3")], "alice"),
                         "Frontier certificate for K10-5; Audit verdict for A3, by alice")
        self.assertEqual(judge_pr.merge_title([self.row()], "bad name\nInjected"), "Frontier certificate for K10-5")

    def test_records_are_dated_by_their_commit(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "K10-5.json"
            f.write_text("{}")
            self.assertAlmostEqual(results.recorded_at(f), f.stat().st_mtime, places=3)   # not in git: the file's time
            env = os.environ | {"GIT_AUTHOR_DATE": "2026-01-02T03:04:05Z", "GIT_COMMITTER_DATE": "2026-01-02T03:04:05Z"}
            for cmd in (["init", "-q"], ["add", "K10-5.json"],
                        ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "c"]):
                subprocess.run(["git", *cmd], cwd=d, env=env, check=True, capture_output=True)
            os.utime(f, (2_000_000_000, 2_000_000_000))   # a fresh checkout's time, which must not count
            self.assertEqual(results.recorded_at(f), 1767323045.0)

    def test_a_build_without_the_private_sources_keeps_their_parts(self):
        spec = importlib.util.spec_from_file_location("build_static", ROOT / "tools" / "build_static.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        state = {"wargames": None, "intel": None, "frontier": ["new"]}
        old = {"wargames": {"w": 1}, "intel": {"i": 1}, "frontier": ["old"]}
        self.assertEqual(mod.keep_missing(state, old), ["wargames", "intel"])
        self.assertEqual(state, {"wargames": {"w": 1}, "intel": {"i": 1}, "frontier": ["new"]})
        fresh = {"wargames": {"w": 2}, "intel": None}
        self.assertEqual(mod.keep_missing(fresh, {}), [])                  # nothing old to keep: left out
        self.assertEqual(fresh["wargames"], {"w": 2})                      # what this build made always wins


class RecordTest(unittest.TestCase):
    def test_where_each_result_lives(self):
        self.assertEqual(results.path_for("K10-123", "Alice"), "certificates/K10-123.json")
        self.assertEqual(results.path_for("A3", "Alice"), "results/audits/A3.json")
        self.assertEqual(results.path_for("D1-interp-opening", "Alice"), "arena/rounds/D1/interp-opening.json")
        self.assertEqual(results.path_for("V3", "Alice"), "visions/entries/V3/alice.json")
        with self.assertRaises(ValueError):
            results.path_for("W1", "alice")
        for rel in ("certificates/K10-123.json", "results/audits/A3.json", "arena/rounds/D1/interp-opening.json",
                    "visions/entries/V3/alice.json"):
            self.assertIsNotNone(results.classify(rel), rel)
        self.assertIsNone(results.classify("certificates/../site/app.js"))

    def test_credits_come_from_the_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "visions/entries/V2").mkdir(parents=True)
            (root / "visions/entries/V2/alice.json").write_text(json.dumps({"by": "alice", "title": "T", "checked": "2026-11-29"}))
            (root / "results/audits").mkdir(parents=True)
            (root / "results/audits/A2.json").write_text(json.dumps({"by": "Alice", "model": "A2", "verdict": "CLEAN", "checked": "2026-11-30"}))
            (root / "certificates").mkdir()
            (root / "certificates/K10-5.json").write_text(json.dumps({"by": "seed-opus", "classes": {}}))
            (root / "certificates/K10-6.json").write_text(json.dumps({"by": "repository", "classes": {}}))
            rows = results.credits(root)
        self.assertEqual([r["handle"].lower() for r in rows], ["alice", "seed-opus"])
        self.assertEqual(rows[0]["count"], 2)
        self.assertEqual(rows[0]["results"][0]["mission"], "A2")   # newest first
        self.assertTrue(rows[1]["seed"])

    def test_every_desk_starts_from_merged_audit_verdicts(self):
        with tempfile.TemporaryDirectory() as d:
            res = Path(d) / "results"
            (res / "audits").mkdir(parents=True)
            (res / "audits/A2.json").write_text(json.dumps({"kind": "clean", "model": "A2", "verdict": "CLEAN", "by": "alice"}))
            with mock.patch.object(results, "RESULTS_DIR", res):
                desk = deskmod.Desk(Path(d) / "db" / "desk.db", merge=False, worker=False)
            v = desk.audit_verdict("A2")
            self.assertEqual((v["verdict"], v["handle"]), ("CLEAN", "alice"))
            code, out = desk.next(handle="bob", level=None, program="audit", hard=False, another=False, target="A2")
            self.assertEqual(code, 409)


class ContributorsTest(unittest.TestCase):
    def test_who_is_credited_for_github_contributions(self):
        spec = importlib.util.spec_from_file_location("contributors", ROOT / "tools" / "contributors.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        prs = [{"number": 5, "author": {"login": "carol"}, "title": "Fix a typo", "url": "u5", "mergedAt": "2026-12-01T00:00:00Z"},
               {"number": 6, "author": {"login": "josecyc"}, "title": "Maintainer work", "url": "u6", "mergedAt": "2026-12-01T00:00:00Z"},
               {"number": 7, "author": {"login": "dave"}, "title": "Vision for mission V3", "url": "u7", "mergedAt": "2026-12-02T00:00:00Z"},
               {"number": 8, "author": {"login": "dependabot[bot]"}, "title": "Bump", "url": "u8", "mergedAt": "2026-12-02T00:00:00Z"}]
        lab = lambda *n: [{"name": x} for x in n]
        issues = [{"number": 1, "author": {"login": "carol"}, "title": "Fix: date", "url": "i1", "labels": lab("correction"),
                   "state": "CLOSED", "stateReason": "COMPLETED", "closedAt": "2026-12-03T00:00:00Z"},
                  {"number": 2, "author": {"login": "erin"}, "title": "Add: org", "url": "i2", "labels": lab("addition"),
                   "state": "CLOSED", "stateReason": "NOT_PLANNED", "closedAt": "2026-12-03T00:00:00Z"},
                  {"number": 3, "author": {"login": "frank"}, "title": "Review", "url": "i3", "labels": lab("review"),
                   "state": "OPEN", "stateReason": None, "closedAt": None},
                  {"number": 4, "author": {"login": "gina"}, "title": "Verdict D1", "url": "i4", "labels": lab("verdict"),
                   "state": "OPEN", "stateReason": None, "closedAt": None}]
        data = mod.build(prs, issues)
        self.assertEqual([p["handle"] for p in data["people"]], ["carol"])
        self.assertEqual([c["number"] for c in data["people"][0]["contributions"]], [1, 5])
        self.assertEqual(data["verdicts"], {"debates": 1, "visions": 0})
        self.assertNotIn("gina", json.dumps(data))


if __name__ == "__main__":
    unittest.main()
