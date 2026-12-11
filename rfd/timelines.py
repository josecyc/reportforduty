"""When people say it will happen: dated predictions about AI on one timeline (site: #/timelines).

Three files in timelines/, so the site builds anywhere, with or without a Futuras checkout:

  from-futuras.json         copied from Futuras by `python3 -m rfd.timelines --refresh`: every statement
                            on the map of views that answers "when will AI match top human experts?"
                            (lib/views.json, the 'arrival' question), and the dated milestones of the
                            published forecasts and the Metaculus community forecast (lib/forecasters.ts).
                            None of Futuras' code runs; its TypeScript data is read as literals.
  arrival.json              this site's reading of each statement's words as years, so they can share
                            one axis. The words are always shown beside the mark.
  situational-awareness.json what Situational Awareness (June 2024) said would happen by when, what has
                            happened since, and the premises its timeline rests on, each with the
                            passage it comes from.

When a Futuras checkout is configured (RFD_FUTURAS or futuras_dir in rfd.local.json), public() reads
it live, so the local desk shows statements added since the last refresh.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

from . import settings, views
from .registry import ROOT

DIR = "timelines"
FUTURAS_FILE = "from-futuras.json"
READINGS_FILE = "arrival.json"
SA_FILE = "situational-awareness.json"
POINTS_FILE = "points.json"
RECORDS_FILE = "track-records.json"
PRICE_FILE = "price-performance.json"
UNSCORED = {"earliest": "Sets no latest date, so no date can prove it wrong.",
            "never": "No date to check.",
            "bucket": "Not yet read as years."}
KINDS = {"point", "median", "by", "between", "earliest", "not_before", "never", "bucket"}
RECORD_STATUS = ("happened", "late", "did_not", "partly", "unclear", "graded")
SA_STATUS = ["happened", "late", "partly", "not_yet", "too_early", "unclear"]
# A statement Futuras placed on the arrival question but this site has not read as years yet is drawn
# over the range of its answer on the question's own scale.
DATE_RE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")
BUCKETS = {1: (None, 2027.99), 2: (2028.0, 2030.99), 3: (2031.0, 2040.99), 4: (2041.0, None)}


def decimal_year(date: str) -> float:
    """'2024', '2024-06' or '2024-06-29' as a decimal year (the middle of a year or month when that is all there is)."""
    parts = [int(p) for p in str(date).split("-")]
    if len(parts) == 1:
        return parts[0] + 0.5
    if len(parts) == 2:
        return round(parts[0] + (parts[1] - 1) / 12 + 1 / 24, 2)
    return round(parts[0] + (parts[1] - 1) / 12 + (parts[2] - 1) / 365, 2)


# ---------- reading Futuras ----------

def _ts_consts(ts: str) -> dict:
    """The `const NAME: Source = {...};` objects that forecasters.ts refers to by name."""
    return {m.group(1): views.js_literal_to_json(m.group(2))
            for m in re.finditer(r"^const (\w+): Source = (\{.*?\});", ts, re.S | re.M)}


def _ts_array(ts: str, name: str, typ: str, consts: dict):
    m = re.search(rf"export const {name}: {typ}\[\] = (\[.*?\n\]);", ts, re.S)
    if not m:
        raise views.ViewsError(f"{name} not found")
    text = m.group(1)
    for k, v in consts.items():
        text = re.sub(rf"(?<![\w\"]){k}\.(\w+)\b", lambda mm, v=v: json.dumps(v[mm.group(1)]), text)
        text = re.sub(rf"(:\s*){k}(?=\s*[,}}\]])", lambda mm, v=v: mm.group(1) + json.dumps(v), text)
    return views.js_literal_to_json(text)


def parse_forecasters(ts: str) -> dict:
    consts = _ts_consts(ts)
    as_of = re.search(r'export const FORECASTS_AS_OF = "([^"]+)"', ts)
    keep = ("id", "name", "publication", "published", "url", "arrival", "arrivalNote", "claims", "risk",
            "gradings", "gradingNote", "updates", "updateNote")
    return {
        "as_of": as_of.group(1) if as_of else "",
        "forecasts": [{k: f[k] for k in keep if k in f} for f in _ts_array(ts, "FORECASTERS", "Forecaster", consts)],
        "community": _ts_array(ts, "COMMUNITY_FORECASTS", "CommunityForecast", consts),
    }


def extract(futuras: Path) -> dict:
    """The parts of Futuras the timeline uses. Raises OSError or ValueError when they cannot be read."""
    data = json.loads((futuras / "lib" / "views.json").read_text(encoding="utf-8"))
    views_as_of, dims = views.parse_dimensions((futuras / "lib" / "views.ts").read_text(encoding="utf-8"))
    question = next(d for d in dims if d["id"] == "arrival")
    people = {p["id"]: p for p in data["people"]}
    statements = {s["id"]: s for s in data["statements"]}
    rows = []
    for s in data["stances"]:
        if s["dimension"] != "arrival":
            continue
        st, p = statements.get(s["statement"]) or {}, people.get(s["person"]) or {}
        rows.append({
            "statement": s["statement"], "person": s["person"], "name": p.get("name", s["person"]),
            "short": p.get("short", s["person"]), "role": p.get("role", ""), "date": st.get("date", ""),
            "status": s["status"], "value": s.get("value"), "detail": s.get("detail", ""),
            "condition": s.get("condition", ""), "summary": s.get("summary", ""), "evidence": s.get("evidence", ""),
            "url": s.get("url") or st.get("url", ""), "title": st.get("title", ""), "publisher": st.get("publisher", ""),
            "kind": st.get("kind", ""),
        })
    rows.sort(key=lambda r: (r["person"], r["date"]))
    fc = parse_forecasters((futuras / "lib" / "forecasters.ts").read_text(encoding="utf-8"))
    return {
        "_about": "Copied from a Futuras checkout by `python3 -m rfd.timelines --refresh`; do not edit by hand. See rfd/timelines.py.",
        "views_as_of": views_as_of, "forecasts_as_of": fc["as_of"],
        "question": {k: question.get(k) for k in ("id", "question", "short", "note", "points") if k in question},
        "arrival": rows, "forecasts": fc["forecasts"], "community": fc["community"],
    }


def _futuras() -> Path | None:
    return settings.path_setting("RFD_FUTURAS", "futuras_dir")


def refresh(root: Path | None = None, futuras: Path | None = None) -> Path:
    root, futuras = root or ROOT, futuras or _futuras()
    if not futuras:
        raise SystemExit("no Futuras checkout configured (RFD_FUTURAS or futuras_dir in rfd.local.json)")
    out = root / DIR / FUTURAS_FILE
    out.write_text(json.dumps(extract(futuras), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return out


# ---------- the public timeline ----------

def _read(root: Path, name: str):
    f = root / DIR / name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def reading_for(row: dict, readings: dict) -> dict | None:
    """The years for one statement: this site's reading of its words, else its answer's range on the scale."""
    if row["status"] == "declined":
        return None
    r = readings.get(f"{row['statement']}/{row['person']}") or readings.get(row["statement"])
    if r:
        return dict(r, read_by="words")
    lo, hi = BUCKETS.get(row.get("value"), (None, None))
    if lo is None and hi is None:
        return None
    if lo is None:
        lo = decimal_year(row["date"]) if row.get("date") else None
    return {"kind": "bucket", "from": lo, "to": hi, "open": hi is None, "read": "Placed by the range of its answer; not yet read as years.", "read_by": "scale"}


def sort_key(r: dict) -> float:
    if r["kind"] == "never":
        return 9999.0
    if r.get("at") is not None:
        return r["at"]
    if r["kind"] == "by" and r.get("to") is not None:
        return r["to"]
    if r.get("from") is not None and r.get("to") is not None and r["kind"] not in ("earliest", "not_before"):
        return (r["from"] + r["to"]) / 2
    return r.get("from") if r.get("from") is not None else r.get("to", 9999.0)


def deadline(r: dict) -> float | None:
    """The date by which the words say it will have happened, for the kinds that name one."""
    if r["kind"] in ("by", "between", "bucket"):
        return r.get("to")
    if r["kind"] == "point":
        return r.get("to") if r.get("to") is not None else r.get("at")
    return None


def people_rows(fut: dict, readings: dict) -> tuple[list, list]:
    """One entry per person: every statement in date order, each with its years, and the latest one placed."""
    by: dict[str, list] = {}
    for row in fut["arrival"]:
        years = reading_for(row, readings)
        if years:
            years["key"] = round(sort_key(years), 2)
        by.setdefault(row["person"], []).append(dict(row, years=years))
    placed, declined_only = [], []
    for pid, rows in by.items():
        rows.sort(key=lambda r: r["date"])
        dated = [r for r in rows if r["years"]]
        if not dated:
            declined_only.append({"person": pid, "name": rows[-1]["name"], "short": rows[-1]["short"], "latest": rows[-1]})
            continue
        latest = rows[-1]
        cur = dated[-1]
        placed.append({
            "person": pid, "name": cur["name"], "short": cur["short"], "role": cur["role"],
            "current": cur, "earlier": dated[:-1],
            "now_declines": latest if latest["status"] == "declined" else None,
            "key": sort_key(cur["years"]),
        })
    placed.sort(key=lambda p: (p["key"], p["short"].lower()))
    declined_only.sort(key=lambda p: p["short"].lower())
    return placed, declined_only


def coming_due(placed: list, today: float, sa: dict | None) -> list:
    """Dated words whose deadline falls before the end of next year, and those whose deadline passed in the last two years.
    Situational Awareness predictions already met are left out: they are settled, not coming due."""
    out, until = [], int(today) + 1.99
    for p in placed:
        for r in [*p["earlier"], p["current"]]:
            d = deadline(r["years"])
            if d is not None and today - 2 <= d <= until:
                out.append({"who": p["name"], "short": p["short"], "person": p["person"], "said": r["date"], "detail": r["detail"],
                            "read": r["years"].get("read", ""), "deadline": d, "passed": d < today, "latest": r is p["current"],
                            "url": r["url"], "title": r["title"], "statement": r["statement"]})
    if sa:
        for x in sa.get("predictions", []):
            d = _due_year(x.get("due", ""))
            if x.get("status") in ("happened", "late"):   # settled; shown with its evidence in the essay's own section
                continue
            if d is not None and today - 2 <= d <= until:
                out.append({"who": "Situational Awareness", "short": "Aschenbrenner", "person": "aschenbrenner", "said": sa["source"]["date"],
                            "detail": x["claim"], "read": "", "deadline": d, "passed": d < today, "latest": True,
                            "url": x["url"], "title": sa["source"]["title"], "statement": f"sa:{x['id']}", "status": x.get("status")})
    out.sort(key=lambda x: x["deadline"])
    return out


def _due_year(due: str) -> float | None:
    """A due date as the decimal year by which it falls due ('2026' is its last day)."""
    m = re.match(r"^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?$", str(due))
    if not m:
        return None
    y, mo, d = int(m.group(1)), m.group(2), m.group(3)
    if mo is None:
        return y + 0.99
    if d is None:
        return round(y + int(mo) / 12 - 0.01, 2)
    return decimal_year(due)


# ---------- points ----------

def window(y: dict) -> tuple[float | None, float]:
    """(earliest, latest) date the words allow for it to happen; earliest is None when they set none."""
    k = y["kind"]
    if k == "by":
        return None, y["to"]
    if k == "median":   # even odds by this date; the percentiles around it are not a window
        return None, y["at"]
    if k == "not_before":
        return y["from"], y["from"]
    lo = y["from"] if y.get("from") is not None else y["at"] - 0.5
    hi = y["to"] if y.get("to") is not None else y["at"] + 0.5
    return lo, hi


def score(y: dict, start: float, today: float, happened: float | None, per_year: float) -> dict:
    """What one prediction is worth, and whether it has come true, by the rules in timelines/points.json.
    start: when it was first made. happened: when the yardstick says the milestone arrived, or None."""
    k = y["kind"]
    if k in UNSCORED:
        return {"scored": False, "why": UNSCORED[k]}
    if k == "median":   # a 50/50 date counts as half a call
        s = score({"kind": "by", "to": y["at"]}, start, today, happened, per_year)
        return dict(s, worth=round(s["worth"] / 2), points=round(s["points"] / 2), half=True)
    lo, hi = window(y)
    width = hi - lo if lo is not None and k in ("point", "between") else 0.0
    sharp = 1.0 if width <= 2 else 2 / width
    if k == "not_before":   # a call that it will NOT happen before hi
        status, when = ("wrong", happened) if happened is not None and happened < hi else ("right", hi) if today >= hi else ("open", None)
    elif happened is not None and happened <= hi and (lo is None or happened >= lo):
        status, when = "right", happened
    elif happened is not None and lo is not None and happened < lo:
        status, when = "wrong", happened
    elif today > hi:
        status, when = "wrong", hi
    else:
        status, when = "open", None
    worth = round(per_year * max(0.0, hi - start) * sharp)
    earned = round(per_year * max(0.0, when - start) * sharp) if status == "right" else -worth if status == "wrong" else 0
    return {"scored": True, "status": status, "resolved": when, "deadline": hi, "start": round(start, 2),
            "notice": round(hi - start, 1), "sharpness": round(sharp, 2), "worth": worth, "points": earned}


def first_said(y: dict, said: float) -> float:
    f = y.get("first_said")
    return decimal_year(f["date"]) if f and f.get("date") else said


def score_person(rows: list, today: float, happened: float | None, per_year: float) -> list:
    """Score a person's statements in date order. Statements that repeat the same call are one prediction,
    counted from the first. A call replaced before it came due is not scored; the latest one stands."""
    preds = []
    for r in rows:
        y = r["years"]
        said = decimal_year(r["date"]) if r.get("date") else today
        if y is None:   # declined: withdraws whatever came before
            preds.append({"statements": [r["statement"]], "declined": True, "said": said})
            continue
        same = preds and not preds[-1].get("declined") and preds[-1]["kind"] == y["kind"] and \
            preds[-1]["key"] == (window(y)[1] if y["kind"] not in UNSCORED else y.get("key"))
        if same:
            preds[-1]["statements"].append(r["statement"])
            continue
        preds.append({"statements": [r["statement"]], "kind": y["kind"], "said": said, "start": first_said(y, said), "years": y,
                      "key": window(y)[1] if y["kind"] not in UNSCORED else y.get("key")})
    out = []
    for i, p in enumerate(preds):
        if p.get("declined"):
            continue
        nxt = preds[i + 1]["said"] if i + 1 < len(preds) else None
        s = score(p["years"], p["start"], today, happened, per_year)
        if s["scored"] and nxt is not None and not (s["status"] in ("right", "wrong") and s["resolved"] <= nxt):
            s = dict(s, status="replaced", points=0)
        out.append({"statements": p["statements"], "start": round(p["start"], 2), **s})
    return out


def score_sa(sa: dict, today: float, per_year: float, weights: dict) -> list:
    start = decimal_year(sa["source"]["date"])
    out = []
    for x in sa.get("predictions", []):
        d = _due_year(x.get("due", ""))
        st = x.get("status")
        if st not in weights and st != "too_early":
            out.append({"id": x["id"], "scored": False, "why": "No reliable published figure yet."})
            continue
        worth = round(per_year * max(0.0, d - start))
        if st == "too_early":
            out.append({"id": x["id"], "scored": True, "status": "open", "deadline": d, "worth": worth, "points": 0, "start": start})
            continue
        when = d
        if st == "happened":
            dates = [decimal_year(r["date"]) for r in x.get("reality", []) if r.get("date")]
            when = min([d, *[t for t in dates if t >= start]]) if dates else d
            pts = round(per_year * max(0.0, when - start))
        else:
            pts = round(weights[st] * worth)
        out.append({"id": x["id"], "scored": True, "status": {"happened": "right", "late": "late", "partly": "partly", "not_yet": "wrong"}[st],
                    "deadline": d, "resolved": when, "worth": worth, "points": pts, "start": start})
    return out


def score_record(x: dict, today: float, per_year: float, late: float = 0.5) -> dict:
    """An earlier prediction from timelines/track-records.json. A set of many predictions graded together is
    scored once: the share judged true minus the share judged false, times what the set was worth. A single
    prediction met after its date ('late') earns `late` times its worth."""
    start, due = decimal_year(x["said"]), _due_year(x["due"])
    o = x.get("outcome") or {}
    if x["kind"] == "set":
        worth = round(per_year * max(0.0, due - start))
        if o.get("status") == "graded":
            return {"scored": True, "status": "graded", "start": start, "deadline": due, "worth": worth,
                    "points": round((o["true"] - o["false"]) * worth), "share_true": o["true"], "share_false": o["false"]}
        return {"scored": True, "status": "open" if today <= due else "ungraded", "start": start, "deadline": due, "worth": worth, "points": 0}
    st = o.get("status")
    if st == "unclear":
        return {"scored": False, "why": "No published fact settles it either way."}
    happened = decimal_year(o["date"]) if st == "happened" and o.get("date") else None
    s = score({"kind": "by", "to": due}, start, today, happened, per_year)
    if st == "partly" and s["status"] in ("wrong", "open") and today > due:
        s = dict(s, status="partly", points=0)
    if st == "late" and o.get("date") and decimal_year(o["date"]) > due:   # met after its date: half, as for Situational Awareness
        s = dict(s, status="late", resolved=decimal_year(o["date"]), points=round(late * s["worth"]))
    return s


def leaderboard(people: list, sa_scores: list | None) -> list:
    rows = {}
    def add(pid, name, short, s):
        e = rows.setdefault(pid, {"person": pid, "name": name, "short": short, "earned": 0, "at_stake": 0,
                                  "right": 0, "wrong": 0, "open": 0, "other": 0, "biggest": 0})   # other: graded sets, partly
        if not s.get("scored"):
            return
        if s["status"] == "open":
            e["open"] += 1
            e["at_stake"] += s["worth"]
            e["biggest"] = max(e["biggest"], s["worth"])
        elif s["status"] in ("right", "wrong", "late", "partly", "graded"):
            e["earned"] += s["points"]
            e["right" if s["status"] in ("right", "late") else "wrong" if s["status"] == "wrong" else "other"] += 1
    for p in people:
        for s in [*p.get("scores", []), *[x["score"] for x in p.get("record", [])]]:
            add(p["person"], p["name"], p["short"], s)
    for s in sa_scores or []:
        add("aschenbrenner", "Leopold Aschenbrenner", "Aschenbrenner", s)
    out = [r for r in rows.values() if r["earned"] or r["at_stake"] or r["right"] or r["wrong"]]
    out.sort(key=lambda r: (-r["earned"], -r["at_stake"], r["short"].lower()))
    return out


def _with_scores(due: list, placed: list, sa_scores: list | None) -> list:
    by = {st: s for p in placed for s in p.get("scores", []) for st in s["statements"]}
    by.update({f"sa:{s['id']}": s for s in sa_scores or []})
    return [dict(x, score=by.get(x["statement"])) for x in due]


def public(root: Path | None = None, today: dt.date | None = None) -> dict | None:
    root = root or ROOT
    today = today or dt.date.today()
    fut = None
    futuras = _futuras() if root == ROOT else None
    if futuras:
        try:
            fut = extract(futuras)
        except (OSError, ValueError, StopIteration, KeyError):
            fut = None
    fut = fut or _read(root, FUTURAS_FILE)
    if not fut:
        return None
    readings = (_read(root, READINGS_FILE) or {}).get("readings", {})
    sa = _read(root, SA_FILE)
    rules = _read(root, POINTS_FILE) or {"per_year": 10, "yardstick": {"happened": None}, "sa_points": {}}
    per_year = rules.get("per_year", 10)
    late = (rules.get("sa_points") or {}).get("late", 0.5)
    hap = rules.get("yardstick", {}).get("happened")
    happened = decimal_year(hap) if hap else None
    now = decimal_year(today.isoformat())
    placed, declined_only = people_rows(fut, readings)
    records, names, gradings = {}, {}, {}
    for f in sorted((root / DIR).glob("track-records*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        for pid, xs in d.get("people", {}).items():
            records.setdefault(pid, []).extend(xs)
        for pid, xs in d.get("gradings", {}).items():
            gradings.setdefault(pid, []).extend(xs)
        names.update(d.get("names", {}))
    for p in placed:
        rows = sorted([*p["earlier"], p["current"], *([p["now_declines"]] if p["now_declines"] else [])], key=lambda r: r["date"])
        p["scores"] = score_person(rows, now, happened, per_year)
        p["record"] = [dict(x, score=score_record(x, now, per_year, late)) for x in records.get(p["person"], [])]
        p["start"] = first_said(p["current"]["years"], decimal_year(p["current"]["date"]))
    on_map = {p["person"] for p in placed} | {d["person"] for d in declined_only}
    others = [{"person": pid, "name": names.get(pid, {}).get("name", pid), "short": names.get(pid, {}).get("short", pid),
               "members": names.get(pid, {}).get("members", ""), "scores": [],
               "record": [dict(x, score=score_record(x, now, per_year, late)) for x in xs]}
              for pid, xs in records.items() if pid not in on_map]
    for d in declined_only:
        d["record"] = [dict(x, score=score_record(x, now, per_year, late)) for x in records.get(d["person"], [])]
    sa_scores = score_sa(sa, now, per_year, rules.get("sa_points", {})) if sa else None
    if sa:
        by_id = {s["id"]: s for s in sa_scores}
        sa = dict(sa, predictions=[dict(x, score=by_id.get(x["id"])) for x in sa["predictions"]])
    if sa:
        counts = {s: 0 for s in SA_STATUS}
        for x in sa.get("predictions", []):
            counts[x.get("status", "unclear")] = counts.get(x.get("status", "unclear"), 0) + 1
        sa = dict(sa, counts=counts)
    return {
        "as_of": today.isoformat(), "today": now,
        "views_as_of": fut.get("views_as_of", ""), "forecasts_as_of": fut.get("forecasts_as_of", ""),
        "question": fut.get("question"),
        "people": placed, "declined": declined_only,
        "unread": sorted({r["statement"] for p in placed for r in [*p["earlier"], p["current"]] if r["years"]["read_by"] == "scale"}),
        "forecasts": fut.get("forecasts", []), "community": fut.get("community", []),
        "sa": sa,
        "due": _with_scores(coming_due(placed, now, sa), placed, sa_scores),
        "points": {k: rules.get(k) for k in ("per_year", "rules", "yardstick")},
        "others": others,
        "gradings": gradings,
        "leaderboard": leaderboard([*placed, *declined_only, *others], sa_scores),
        "price": _read(root, PRICE_FILE),
    }


def validate(root: Path | None = None) -> list[str]:
    """Problems with the readings and the Situational Awareness record; empty when all is well."""
    root = root or ROOT
    errs = []
    fut = _read(root, FUTURAS_FILE)
    readings = (_read(root, READINGS_FILE) or {}).get("readings", {})
    known = {r["statement"] for r in fut["arrival"]} | {f"{r['statement']}/{r['person']}" for r in fut["arrival"]} if fut else set()
    for k, r in readings.items():
        if fut and k not in known:
            errs.append(f"arrival.json: {k} is not a statement on the arrival question")
        if r.get("kind") not in KINDS - {"bucket"}:
            errs.append(f"arrival.json: {k}: kind must be one of {sorted(KINDS - {'bucket'})}")
        for f in ("from", "to", "at"):
            if r.get(f) is not None and not (1990 <= r[f] <= 2200):
                errs.append(f"arrival.json: {k}: {f} is not a year")
        if r.get("from") is not None and r.get("to") is not None and r["from"] > r["to"]:
            errs.append(f"arrival.json: {k}: from is after to")
        if r.get("kind") in ("point", "median") and r.get("at") is None:
            errs.append(f"arrival.json: {k}: a {r['kind']} needs at")
        if r.get("kind") in ("by", "between") and (r.get("from") is None or r.get("to") is None):
            errs.append(f"arrival.json: {k}: a {r['kind']} needs from and to")
        if not r.get("read"):
            errs.append(f"arrival.json: {k}: say how the words were read")
        f = r.get("first_said")
        if f is not None and not (f.get("date") and str(f.get("url", "")).startswith("https://") and f.get("evidence")):
            errs.append(f"arrival.json: {k}: first_said needs a date, an https url and the passage that shows it")
    all_records = [(pid, x) for f in sorted((root / DIR).glob("track-records*.json"))
                   for pid, xs in json.loads(f.read_text(encoding="utf-8")).get("people", {}).items() for x in xs]
    for pid, x in all_records:
        if True:
            o = x.get("outcome") or {}
            if x.get("kind") not in ("by", "set") or _due_year(x.get("due", "")) is None or not DATE_RE.match(str(x.get("said", ""))):
                errs.append(f"{RECORDS_FILE}: {pid}/{x.get('id')}: needs kind by or set, said and due dates")
            for f in ("url", "evidence", "claim"):
                if not x.get(f):
                    errs.append(f"{RECORDS_FILE}: {pid}/{x.get('id')}: {f} is missing")
            if o and not (o.get("url") and o.get("evidence")):
                errs.append(f"{RECORDS_FILE}: {pid}/{x.get('id')}: the outcome needs a url and its passage")
            if o and o.get("status") not in RECORD_STATUS:
                errs.append(f"{RECORDS_FILE}: {pid}/{x.get('id')}: outcome status must be one of {RECORD_STATUS}")
            if o.get("status") == "late" and not (o.get("date") and _due_year(o["date"]) and decimal_year(o["date"]) > _due_year(x.get("due", "0"))):
                errs.append(f"{RECORDS_FILE}: {pid}/{x.get('id')}: a late outcome needs the date it was met, after the due date")
            if o.get("status") == "graded" and not (0 <= o.get("true", -1) <= 1 and 0 <= o.get("false", -1) <= 1 and o["true"] + o["false"] <= 1):
                errs.append(f"{RECORDS_FILE}: {pid}/{x.get('id')}: graded shares must be between 0 and 1 and add up to at most 1")
    pts = _read(root, POINTS_FILE)
    if pts is not None:
        if not (isinstance(pts.get("per_year"), (int, float)) and pts["per_year"] > 0):
            errs.append(f"{POINTS_FILE}: per_year must be a positive number")
        y = pts.get("yardstick") or {}
        if not str(y.get("url", "")).startswith("https://") or not y.get("checked"):
            errs.append(f"{POINTS_FILE}: the yardstick needs an https url and the date it was checked")
        if y.get("happened") is not None and not DATE_RE.match(str(y["happened"])):
            errs.append(f"{POINTS_FILE}: yardstick.happened must be a date or null")
    sa = _read(root, SA_FILE)
    if sa:
        for x in sa.get("predictions", []):
            if x.get("status") not in SA_STATUS:
                errs.append(f"{SA_FILE}: {x.get('id')}: status must be one of {SA_STATUS}")
            if _due_year(x.get("due", "")) is None:
                errs.append(f"{SA_FILE}: {x.get('id')}: due must be YYYY, YYYY-MM or YYYY-MM-DD")
            for f in ("url", "evidence", "claim"):
                if not x.get(f):
                    errs.append(f"{SA_FILE}: {x.get('id')}: {f} is missing")
            for r in x.get("reality", []):
                if not r.get("url") or not r.get("evidence"):
                    errs.append(f"{SA_FILE}: {x.get('id')}: every reality item needs a url and its passage")
    return errs


def main() -> int:
    if "--refresh" in sys.argv:
        print(f"wrote {refresh()}")
    errs = validate()
    p = public(today=dt.date.today())
    if not p:
        print("no timeline: timelines/from-futuras.json is missing and no Futuras checkout is configured")
        return 1
    print(f"{len(p['people'])} people with a date, {len(p['declined'])} who decline; map of views as of {p['views_as_of']}, forecasts as of {p['forecasts_as_of']}")
    if p["unread"]:
        print(f"not yet read as years ({len(p['unread'])}), add them to timelines/arrival.json: {', '.join(p['unread'])}")
    for x in p["due"]:
        print(f"  {'passed' if x['passed'] else 'due   '} {x['deadline']:.2f}  {x['short']}: {x['detail'][:90]}")
    if p["sa"]:
        print("Situational Awareness: " + ", ".join(f"{k} {v}" for k, v in p["sa"]["counts"].items()))
    print("Points (earned, at stake, right-wrong-open):")
    for r in p["leaderboard"]:
        print(f"  {r['short']:<16} {r['earned']:>5}  {r['at_stake']:>5}  {r['right']}-{r['wrong']}-{r['open']}")
    for e in errs:
        print("ERROR", e)
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
