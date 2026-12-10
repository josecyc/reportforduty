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
KINDS = {"point", "median", "by", "between", "earliest", "not_before", "never", "bucket"}
SA_STATUS = ["happened", "late", "partly", "not_yet", "too_early", "unclear"]
# A statement Futuras placed on the arrival question but this site has not read as years yet is drawn
# over the range of its answer on the question's own scale.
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
    now = decimal_year(today.isoformat())
    placed, declined_only = people_rows(fut, readings)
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
        "due": coming_due(placed, now, sa),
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
    for e in errs:
        print("ERROR", e)
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
