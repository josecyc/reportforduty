"""The promise tracker: what politicians, parties and governments promised to do about AI, in their
own quoted words, and whether they did it, checked every day.

  promises/model.json               the scope, the statuses, the aims, the countries, the US states
                                    and the rules
  promises/log/<YYYY-MM-DD>.json    one day's check: promises added, what happened to them, and
                                    which ones were looked at. A result, judged on GitHub like the
                                    others (rfd/results.py); the daily agent's instructions are in
                                    promises/AGENT.md

Nothing else holds a promise or its status: both are worked out from the day files, in order. A
promise starts "open" (not yet rated); each update sets a new status and must quote its evidence,
and a verdict (kept, partly kept, broken) needs sources from two different sites. Whether a promise
is overdue is worked out from its deadline and today's date, so it needs no one to notice.

Each promise also says what it is for ("aim"): safety (rules, testing, oversight, protection from
harm), capabilities (computing power, money to build or adopt AI, clearing rules out of its way) or
both; and who made it, with a US state for a state's governor, lawmakers or government.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from .registry import ROOT

PROMISE_DIR = ROOT / "promises"
SITE = "https://reportforduty.si"
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$")
URL = re.compile(r"^https://[^\s\"'<>]{4,500}$")


def load_model(root: Path | None = None) -> dict:
    return json.loads(((root or PROMISE_DIR) / "model.json").read_text(encoding="utf-8"))


def days(root: Path | None = None) -> dict[str, dict]:
    """Every day's check, {date: record}, oldest first."""
    out = {}
    folder = (root or PROMISE_DIR) / "log"
    if folder.is_dir():
        for f in sorted(folder.glob("*.json")):
            if DAY.match(f.stem):
                try:
                    rec = json.loads(f.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if isinstance(rec, dict):
                    out[f.stem] = rec
    return out


def need_ids(repo: Path | None = None) -> set[str]:
    """The needs on the map (site/map.json), which a promise is filed under."""
    try:
        return set(json.loads(((repo or ROOT) / "site" / "map.json").read_text(encoding="utf-8"))["needs"])
    except (OSError, ValueError, KeyError):
        return set()


def _date(s) -> dt.date | None:
    if isinstance(s, str) and DAY.match(s):
        try:
            return dt.date.fromisoformat(s)
        except ValueError:
            return None
    return None


def _s(x):
    """x if it is text, else None: a file from a pull request may put any JSON anywhere."""
    return x if isinstance(x, str) else None


def host(url: str) -> str:
    h = (urlsplit(url).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def who_id(who: dict) -> str:
    """A stable address for a person, party or government: their name, country and state, as a slug."""
    name = re.sub(r"[^a-z0-9]+", "-", str(who.get("name", "")).lower()).strip("-")
    state = f"-{who['state'].lower()}" if _s(who.get("state")) else ""
    return f"{name}-{str(who.get('country', '')).lower()}{state}"


def place(who: dict) -> str:
    """Where a promise was made, as the site files it: the country code, with the state for a US state's
    governor, lawmakers or government ("US", "US-CA")."""
    return f"{who.get('country', '')}-{who['state']}" if _s(who.get("state")) else str(who.get("country", ""))


# ---- checking one day's file -------------------------------------------------------------------
def _text(problems: list, where: str, val, lo: int, hi: int, optional: bool = False):
    if optional and val is None:
        return
    if not isinstance(val, str) or not (lo <= len(val.strip()) <= hi):
        problems.append(f"{where} must be text of {lo} to {hi} characters")


def _sources(problems: list, where: str, src, day: dt.date, earliest: dt.date | None, why_earliest: str) -> list[dict]:
    """Check a list of 1 to 3 quoted sources; returns the well-formed ones."""
    if not isinstance(src, list) or not 1 <= len(src) <= 3:
        problems.append(f"{where} needs 1 to 3 sources")
        return []
    good = []
    for k, s in enumerate(src, 1):
        sw = f"{where}, source {k}"
        if not isinstance(s, dict) or not isinstance(s.get("url"), str) or not URL.match(s["url"]):
            problems.append(f'{sw}: "url" must be an https address')
            continue
        _text(problems, f'{sw}: "quote"', s.get("quote"), 15, 500)
        pub = _date(s.get("published"))
        if pub is None:
            problems.append(f'{sw}: "published" must be the date the source came out (YYYY-MM-DD)')
        elif pub > day + dt.timedelta(days=1):
            problems.append(f"{sw}: published {pub} is after the day of the check")
        elif earliest and pub < earliest:
            problems.append(f"{sw}: published {pub}; {why_earliest}")
        good.append(s)
    return good


def _check_who(problems: list, where: str, who, model: dict):
    if not isinstance(who, dict):
        problems.append(f'{where}: "who" must be an object (name, role, country, kind)')
        return
    _text(problems, f'{where}: who "name"', who.get("name"), 2, 80)
    _text(problems, f'{where}: who "role"', who.get("role"), 3, 140)
    _text(problems, f'{where}: who "party"', who.get("party"), 2, 80, optional=True)
    country = _s(who.get("country"))
    if country not in model["countries"]:
        problems.append(f'{where}: who "country" must be one of the codes in promises/model.json (a maintainer adds new ones)')
    elif who.get("state") is not None:
        states = model.get("states", {}).get(country, {})
        if not states:
            problems.append(f'{where}: who "state" is only for countries whose states are in promises/model.json; leave it out')
        elif _s(who.get("state")) not in states:
            problems.append(f'{where}: who "state" must be a two-letter state code from promises/model.json, or left out for a national office')
    if _s(who.get("kind")) not in model["kinds"]:
        problems.append(f'{where}: who "kind" must be one of {", ".join(model["kinds"])}')


def known(earlier: dict[str, dict]) -> dict[str, dict]:
    """{id: promise} for every promise added on the days given."""
    out = {}
    for d in sorted(earlier):
        for p in earlier[d].get("new", []) if isinstance(earlier[d].get("new"), list) else []:
            if isinstance(p, dict) and _s(p.get("id")) and p["id"] not in out:
                out[p["id"]] = p
    return out


def used_urls(earlier: dict[str, dict]) -> dict[str, set]:
    """{promise id: every source address its earlier updates used}."""
    out: dict[str, set] = {}
    for d in earlier.values():
        for u in d.get("updates", []) if isinstance(d.get("updates"), list) else []:
            if isinstance(u, dict) and _s(u.get("promise")) and isinstance(u.get("sources"), list):
                out.setdefault(u["promise"], set()).update(
                    s["url"] for s in u["sources"] if isinstance(s, dict) and _s(s.get("url")))
    return out


def validate_day(rec: dict, day: str, model: dict, earlier: dict[str, dict] | None = None,
                 needs: set[str] | None = None, today: dt.date | None = None) -> list[str]:
    """Problems with promises/log/<day>.json (an empty list: it passes everything but the quote check).
    `earlier` is every other day's check already in the repository; `needs` the ids on the map."""
    rules, problems = model["rules"], []
    earlier = earlier or {}
    today = today or dt.datetime.now(dt.timezone.utc).date()
    d = _date(day)
    if d is None:
        return [f"{day} is not a date"]
    if rec.get("date") != day:
        problems.append(f'"date" must be "{day}", the date in the file name')
    if d > today + dt.timedelta(days=1):
        problems.append("the date is in the future")
    if d < dt.date.fromisoformat(model["start"]):
        problems.append(f"the tracker starts on {model['start']}")
    _text(problems, '"reader"', rec.get("reader"), 3, 80)
    new, updates, checked = rec.get("new", []), rec.get("updates", []), rec.get("checked", [])
    # the first day seeds the tracker, so it may add more
    most = rules.get("max_new_first_day", rules["max_new_per_day"]) if day == model["start"] else rules["max_new_per_day"]
    if not isinstance(new, list) or len(new) > most:
        return problems + [f'"new" must be a list of at most {most} promises (it may be empty)']
    if not isinstance(updates, list) or len(updates) > rules["max_updates_per_day"]:
        return problems + [f'"updates" must be a list of at most {rules["max_updates_per_day"]} updates (it may be empty)']
    if not isinstance(checked, list) or len(checked) > rules["max_checked_per_day"]:
        return problems + [f'"checked" must be a list of at most {rules["max_checked_per_day"]} promise ids (it may be empty)']

    before = known(earlier)
    today_new: dict[str, dict] = {}
    for n, p in enumerate(new, 1):
        where = f"new promise {n}"
        if not isinstance(p, dict):
            problems.append(f"{where} must be an object")
            continue
        pid = p.get("id")
        if not isinstance(pid, str) or not ID.match(pid):
            problems.append(f'{where}: "id" must be 3 to 64 lowercase letters, digits and dashes')
            continue
        where = f"new promise {pid}"
        if pid in before or pid in today_new:
            problems.append(f"{where}: that id is already taken; a promise is added once (update it instead)")
            continue
        today_new[pid] = p
        _check_who(problems, where, p.get("who"), model)
        _text(problems, f'{where}: "promise"', p.get("promise"), 20, 300)
        if _s(p.get("aim")) not in model["aims"]:
            problems.append(f'{where}: "aim" must be one of {", ".join(model["aims"])}: what the promise is for')
        _text(problems, f'{where}: "where"', p.get("where"), 3, 160)
        _text(problems, f'{where}: "measure"', p.get("measure"), 20, 300)
        made = _date(p.get("made"))
        if made is None or made > d:
            problems.append(f'{where}: "made" must be the date the promise was made (YYYY-MM-DD), not after {day}')
        if p.get("deadline") is not None:
            dl = _date(p.get("deadline"))
            if dl is None or (made and dl < made):
                problems.append(f'{where}: "deadline" must be a date after the promise was made, or null when they set none')
            _text(problems, f'{where}: "deadline_note"', p.get("deadline_note"), 3, 160)
        else:
            _text(problems, f'{where}: "deadline_note"', p.get("deadline_note"), 3, 160, optional=True)
        nd = p.get("needs")
        if not isinstance(nd, list) or not 1 <= len(nd) <= 3 or not all(_s(n) for n in nd) \
                or (needs is not None and not set(nd) <= needs):
            problems.append(f'{where}: "needs" must list 1 to 3 need ids from site/map.json')
        _sources(problems, where, p.get("sources"), d, None, "")

    used = used_urls(earlier)
    updated: set[str] = set()
    statuses = set(model["statuses"]) - {"open"}
    for n, u in enumerate(updates, 1):
        where = f"update {n}"
        if not isinstance(u, dict):
            problems.append(f"{where} must be an object")
            continue
        pid = _s(u.get("promise"))
        p = today_new.get(pid) or before.get(pid) if pid else None
        if p is None:
            problems.append(f'{where}: "promise" must be the id of a promise already tracked, or one added in this file')
            continue
        where = f"update {n} ({pid})"
        if pid in updated:
            problems.append(f"{where}: one update per promise per day; put everything in one")
            continue
        updated.add(pid)
        if _s(u.get("status")) not in statuses:
            problems.append(f'{where}: "status" must be one of {", ".join(s for s in model["statuses"] if s != "open")}')
            continue
        _text(problems, f'{where}: "headline"', u.get("headline"), 10, 160)
        _text(problems, f'{where}: "why"', u.get("why"), 20, 600)
        made = _date(p.get("made"))
        if pid in today_new:   # the promise's history so far, found when it is added: any age since it was made
            earliest, why = made, "evidence of what was done comes after the promise was made"
        else:
            earliest = d - dt.timedelta(days=rules["update_source_age_days"])
            if made and made > earliest:
                earliest = made
            why = f"an update needs news from the {rules['update_source_age_days']} days before {day}"
        good = _sources(problems, where, u.get("sources"), d, earliest, why)
        for s in good:
            if s["url"] in used.get(pid, set()):
                problems.append(f"{where}: {s['url']} was already used for this promise; a story counts once")
        if u["status"] in model["verdicts"] and len({host(s["url"]) for s in good}) < rules["verdict_sources"]:
            problems.append(f'{where}: "{u["status"]}" is a verdict, and a verdict needs sources from '
                            f'{rules["verdict_sources"]} different sites')

    seen = set()
    for c in checked:
        if not _s(c):
            problems.append('"checked" must list promise ids')
            continue
        if c not in before and c not in today_new:
            problems.append(f'"checked": {c!r} is not a tracked promise')
        elif c in seen:
            problems.append(f'"checked": {c} is listed twice')
        seen.add(c)
    return problems


def quote_record(rec: dict) -> dict:
    """Every source in the day's file, in the shape the quote checker reads (rfd/arena.check_quotes)."""
    src = [s for p in rec.get("new", []) for s in p.get("sources", [])] + \
          [s for u in rec.get("updates", []) for s in u.get("sources", [])]
    return {"sources": [{"url": s["url"], "quote": s["quote"]} for s in src]}


# ---- what the site shows -----------------------------------------------------------------------
def state(model: dict, all_days: dict[str, dict], today: dt.date) -> list[dict]:
    """Every promise with its status and history, worked out from the day files in order."""
    out: dict[str, dict] = {}
    for day in sorted(all_days):
        rec = all_days[day]
        for p in rec.get("new", []) if isinstance(rec.get("new"), list) else []:
            if isinstance(p, dict) and _s(p.get("id")) and p["id"] not in out and isinstance(p.get("who"), dict) \
                    and _s(p["who"].get("name")) and _s(p.get("promise")):
                out[p["id"]] = {k: p.get(k) for k in ("id", "who", "promise", "aim", "made", "where", "deadline", "deadline_note", "measure", "needs", "sources")} \
                    | {"added": day, "status": "open", "status_since": day, "last_checked": day, "history": []}
        for u in rec.get("updates", []) if isinstance(rec.get("updates"), list) else []:
            p = out.get(_s(u.get("promise"))) if isinstance(u, dict) else None
            if p is None or _s(u.get("status")) not in model["statuses"]:
                continue
            # "first": the status found on the day it was added, from its history so far, not a change that day
            p["history"].append({"date": day, "status": u["status"], "from": p["status"], "first": day == p["added"] and not p["history"],
                                 **{k: u.get(k) for k in ("headline", "why", "sources")}})
            if u["status"] != p["status"]:
                p["status_since"] = day
            p["status"], p["last_checked"] = u["status"], day
        for c in rec.get("checked", []) if isinstance(rec.get("checked"), list) else []:
            if _s(c) and c in out:
                out[c]["last_checked"] = max(out[c]["last_checked"], day)
    stale = model["rules"]["stale_days"]
    for p in out.values():
        p["who_id"], p["place"] = who_id(p["who"]), place(p["who"])
        p["history"].reverse()
        dl = _date(p.get("deadline"))
        p["days_left"] = (dl - today).days if dl else None
        p["overdue"] = bool(dl and dl < today and p["status"] not in model["verdicts"])
        p["stale"] = (today - dt.date.fromisoformat(p["last_checked"])).days > stale
    return list(out.values())


def changes(promises: list[dict], limit: int = 60) -> list[dict]:
    """The latest events, newest first: a promise added, or an update to one."""
    ev = [{"date": p["added"], "kind": "added", "promise": p["id"]} for p in promises]
    ev += [{"date": h["date"], "kind": "update", "promise": p["id"], "status": h["status"], "from": h["from"],
            "first": h.get("first", False), "headline": h["headline"]} for p in promises for h in p["history"]]
    ev.sort(key=lambda e: (e["date"], e["kind"] == "update"), reverse=True)
    return ev[:limit]


def public(root: Path | None = None, today: dt.date | None = None) -> dict | None:
    """Everything the promises page shows (None when there is no tracker)."""
    root = root or PROMISE_DIR
    if not (root / "model.json").exists():
        return None
    model = load_model(root)
    today = today or dt.datetime.now(dt.timezone.utc).date()
    all_days = days(root)
    ps = state(model, all_days, today)
    order = list(model["statuses"])
    ps.sort(key=lambda p: (not p["overdue"], order.index(p["status"]) if p["status"] in order else 99, p["who"]["name"].lower(), p["made"] or ""))
    counts = {s: sum(p["status"] == s for p in ps) for s in model["statuses"]}
    by_aim = {a: {s: sum(p["status"] == s and p.get("aim") == a for p in ps) for s in model["statuses"]} for a in model["aims"]}
    checks = sorted(all_days)
    return {"as_of": today.isoformat(), "start": model["start"], "scope": model["scope"], "statuses": model["statuses"],
            "verdicts": model["verdicts"], "kinds": model["kinds"], "aims": model["aims"], "countries": model["countries"],
            "states": model.get("states", {}), "rules": model["rules"],
            "promises": ps, "counts": counts, "by_aim": by_aim, "overdue": sum(p["overdue"] for p in ps),
            "people": len({p["who_id"] for p in ps}), "checks": len(checks), "last_check": checks[-1] if checks else None,
            "reader": all_days[checks[-1]].get("reader") if checks else None, "changes": changes(ps)}


def feed(pub: dict, site: str = SITE) -> str:
    """An Atom feed of every change, so a feed reader keeps track without visiting the site."""
    by = {p["id"]: p for p in pub["promises"]}
    label = lambda s: pub["statuses"].get(s, {}).get("label", s)   # noqa: E731
    entries = []
    for e in pub["changes"]:
        p = by[e["promise"]]
        state = pub.get("states", {}).get(p["who"].get("country"), {}).get(p["who"].get("state") or "")
        who = f"{p['who']['name']} ({state})" if state else p["who"]["name"]
        aim = pub.get("aims", {}).get(p.get("aim") or "", {}).get("label")
        if e["kind"] == "added":
            title = f"Now tracked: {who}: {p['promise']}"
            body = f"{p['promise']} ({p['where']}, {p['made']}). Kept when: {p['measure']}"
            uid = f"promise/{p['id']}/added"
        else:
            title = f"{label(e['status'])}: {who}: {e['headline']}"
            h = next(h for h in p["history"] if h["date"] == e["date"])
            was = "when first tracked" if e["first"] else f"was {label(e['from']).lower()}"
            body = f"The promise: {p['promise']} {label(e['status'])} ({was}). {h['why']}"
            uid = f"promise/{p['id']}/{e['date']}"
        if aim:
            body = f"{aim}. {body}"
        url = f"{site}/#/promise/{p['id']}"
        cat = f'\n    <category term="{escape(p["aim"], quote=True)}" label="{escape(aim, quote=True)}"/>' if aim else ""
        entries.append(f"""  <entry>
    <id>tag:reportforduty.si,2026:{escape(uid)}</id>
    <title>{escape(title)}</title>
    <link href="{escape(url, quote=True)}"/>
    <updated>{e['date']}T12:00:00Z</updated>{cat}
    <summary>{escape(body)}</summary>
  </entry>""")
    updated = pub["last_check"] or pub["start"]
    return f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <id>tag:reportforduty.si,2026:promises</id>
  <title>Promises about AI, checked daily · Report for Duty</title>
  <subtitle>What politicians, parties and governments promised to do about AI, and whether they did it. Every change, quoted and sourced.</subtitle>
  <link href="{site}/#/promises"/>
  <link rel="self" href="{site}/promises.xml"/>
  <updated>{updated}T12:00:00Z</updated>
  <author><name>Report for Duty</name></author>
{chr(10).join(entries)}
</feed>
"""


# ---- the daily agent's agenda ------------------------------------------------------------------
def agenda(pub: dict) -> list[tuple[dict, str]]:
    """The promises to look at today, with why: every one without a verdict whose deadline is
    past or within 30 days, then the ones checked longest ago, enough that every promise is looked
    at about once a week (at least 15 a day). A promise with a verdict waits two weeks longer: it
    changes only if the law is repealed or the money withdrawn."""
    ps, verdicts = pub["promises"], set(pub["verdicts"])
    due = [(p, "overdue" if p["overdue"] else f"deadline in {p['days_left']} days") for p in ps
           if p["status"] not in verdicts and p["days_left"] is not None and p["days_left"] <= 30]
    want = max(15, -(-len(ps) // 7))
    wait = lambda p: dt.date.fromisoformat(p["last_checked"]) + dt.timedelta(days=14 if p["status"] in verdicts else 0)   # noqa: E731
    rest = sorted((p for p in ps if p["id"] not in {q["id"] for q, _ in due}), key=lambda p: (wait(p), p["id"]))
    return due + [(p, f"last checked {p['last_checked']}") for p in rest[:max(0, want - len(due))]]


def main() -> int:
    """python3 -m rfd.promises: every tracked promise, then today's agenda for the daily agent."""
    pub = public()
    if not pub:
        print("no promise tracker (promises/model.json is missing)")
        return 1
    print(f"{len(pub['promises'])} promises by {pub['people']} people, parties and governments; "
          f"{pub['checks']} daily checks, the last on {pub['last_check']}.")
    for p in pub["promises"]:
        print(f"  {p['id']}  [{p['status']}{', OVERDUE' if p['overdue'] else ''}] [{p.get('aim')}]  {p['who']['name']} ({p['place']}): "
              f"{p['promise']}  · deadline {p['deadline'] or 'none'} · last checked {p['last_checked']}")
    places: dict[str, int] = {}
    for p in pub["promises"]:
        places[p["place"]] = places.get(p["place"], 0) + 1
    states = sorted(k for k in places if "-" in k)
    print(f"\nCoverage: {', '.join(f'{k} {n}' for k, n in sorted(places.items(), key=lambda kv: (-kv[1], kv[0])))}.")
    aims = {a: sum(p.get("aim") == a for p in pub["promises"]) for a in pub["aims"]}
    print(f"US states covered: {len(states)} of {len(pub['states'].get('US', {}))}"
          f"{' (' + ', '.join(s[3:] for s in states) + ')' if states else ''}. "
          f"Aims: {', '.join(f'{a} {n}' for a, n in aims.items())}.")
    print("\nToday's agenda (look at each; list every one you looked at in \"checked\"):")
    for p, why in agenda(pub):
        print(f"  {p['id']}  ({why})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
