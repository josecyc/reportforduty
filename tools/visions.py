#!/usr/bin/env python3
"""Maintain the visions theater.

    python3 tools/visions.py tally            read comparisons from GitHub issues (the "Compare two
                                             visions" form) and write visions/verdicts.json
    python3 tools/visions.py standings        print the ratings: rather live in, and more believable
    python3 tools/visions.py check <file>     re-run the machine check on a vision file, for a reviewer

Tally rules, as for debate verdicts: one comparison per GitHub account per pair of visions (the
earliest); accounts must be at least 30 days old; issues closed as "not planned" are skipped.
visions/verdicts.json stores issue numbers, never logins.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rfd import arena, visions  # noqa: E402

_spec = importlib.util.spec_from_file_location("arena_tool", Path(__file__).with_name("arena.py"))
arena_tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(arena_tool)

REPO = arena_tool.REPO
LABELS = {"first": "First vision", "second": "Second vision",
          "live": "Which future would you rather live in?", "believe": "Which path is more believable?",
          "why": "What decided it?"}
ANSWERS = {"the first vision": "first", "the second vision": "second", "the first path": "first",
           "the second path": "second", "even": "even"}


def vision_id(text: str) -> str:
    """Accept 'V1-seed-opus', 'v1/seed-opus' or a link ending in #/vision/V1-seed-opus."""
    t = (text or "").strip().rsplit("/vision/", 1)[-1].strip().replace("/", "-")
    mission, _, handle = t.partition("-")
    return f"{mission.upper()}-{handle.lower()}" if handle else t.upper()


def verdict_from(issue: dict, known: set[str]) -> dict | None:
    f = arena_tool.parse_body(issue.get("body") or "", LABELS)
    a, b = vision_id(f.get("first", "")), vision_id(f.get("second", ""))
    if a not in known or b not in known or a == b:
        return None
    v = {"issue": issue["number"], "first": a, "second": b, "at": issue["created_at"][:10]}
    for k in ("live", "believe"):
        v[k] = ANSWERS.get((f.get(k) or "").strip().lower())
    if v["live"] is None and v["believe"] is None:
        return None
    return v


def pair_key(v: dict) -> tuple:
    return tuple(sorted((v["first"], v["second"])))


def cmd_tally(a) -> int:
    known = set(visions.entries())
    issues = arena_tool.gh(f"repos/{a.repo}/issues?labels=vision-verdict&state=all&per_page=100")
    cache: dict = {}
    vs, skipped = arena_tool.select(issues, known, lambda login: arena_tool.account_created(login, cache),
                                    read=verdict_from, key_of=pair_key)
    out = {"as_of": dt.date.today().isoformat(),
           "source": f"https://github.com/{a.repo}/issues?q=label%3Avision-verdict",
           "rules": "One comparison per GitHub account per pair of visions (the earliest), from accounts at least "
                    f"{arena_tool.MIN_AGE_DAYS} days old; issues closed as not planned are skipped.",
           "skipped": skipped, "verdicts": vs}
    (visions.VISIONS_DIR / "verdicts.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"{len(vs)} comparisons counted from {len(issues)} issues; skipped {skipped}")
    return 0


def cmd_standings(a) -> int:
    st = visions.public_state()
    if not st:
        print("no visions")
        return 1
    titles = {e["id"]: e["title"] for e in st["entries"]}
    print(f"{st['stats']['verdicts']} comparisons on {st['stats']['visions']} visions")
    for q, name in (("live", "RATHER LIVE IN"), ("believe", "MORE BELIEVABLE")):
        print(f"\n{name}")
        for r in st["standings"][q]:
            print(f"  {r['rating']:6.0f} ± {2 * r['se']:4.0f}  {r['verdicts']:3d}  {r['id']}: {titles[r['id']]}")
    return 0


def cmd_check(a) -> int:
    path = Path(a.file)
    r = json.loads(path.read_text(encoding="utf-8"))
    mission = r.get("mission", "")
    if not visions.MISSION.match(str(mission)):
        print(f"REJECTED: mission {mission!r} is not a vision mission")
        return 1
    checked = str(r.get("checked") or "")
    problems = visions.validate(r, mission, visions.load(), from_year=int(checked[:4]) if checked[:4].isdigit() else None)
    if not r.get("by"):
        problems.append("by (the author's handle) is missing")
    elif path.name != f"{r['by'].lower()}.json" or path.parent.name != mission:
        problems.append(f"the file should be visions/entries/{mission}/{r['by'].lower()}.json")
    if problems:
        print("REJECTED:\n  " + "\n  ".join(problems))
        return 1
    res = arena.check_quotes(r)
    print(res["summary"])
    return 0 if res["ok"] else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("tally"); s.add_argument("--repo", default=REPO); s.set_defaults(f=cmd_tally)
    s = sub.add_parser("standings"); s.set_defaults(f=cmd_standings)
    s = sub.add_parser("check"); s.add_argument("file"); s.set_defaults(f=cmd_check)
    a = ap.parse_args()
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
