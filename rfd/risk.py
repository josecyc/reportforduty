"""The daily risk model: each risk starts from a published forecast (its anchor) and moves with the
news, one small, capped, sourced step at a time, and each step fades.

  risk/model.json                   the risks, their anchors, the forecasts shown beside them, the rules
  risk/news/<YYYY-MM-DD>.json       one day's reading of the news: a result, judged on GitHub like the
                                    others (rfd/results.py); the daily agent's instructions are in
                                    risk/AGENT.md
  risk/forecasts/<YYYY-MM-DD>.json  what forecasting platforms said that day (tools/risk_fetch.py)

A risk's number on day t is computed in log-odds: the anchor, plus every step recorded on or before
t, each multiplied by 0.5 ** (age in days / half-life), with the sum held within ±max_drift. A step
is small, medium or large (fixed sizes in the model's rules); nothing else moves the number. So
every change can be traced to dated items, each with its source quoted, and the news cannot drift
a risk far from its anchor: re-anchoring to a newer forecast or survey is a person's decision, made
in risk/model.json.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import re
from pathlib import Path

from .registry import ROOT

RISK_DIR = ROOT / "risk"
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DIRECTIONS = {"up": 1, "down": -1}
URL = re.compile(r"^https://[^\s\"'<>]{4,500}$")


def load_model(root: Path | None = None) -> dict:
    return json.loads(((root or RISK_DIR) / "model.json").read_text(encoding="utf-8"))


def _dated(folder: Path) -> dict[str, dict]:
    out = {}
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


def news(root: Path | None = None) -> dict[str, dict]:
    return _dated((root or RISK_DIR) / "news")


def forecasts(root: Path | None = None) -> dict[str, dict]:
    return _dated((root or RISK_DIR) / "forecasts")


def logit(p: float) -> float:
    return math.log(p / (1 - p))


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def step_size(rules: dict, item: dict) -> float:
    return DIRECTIONS[item["direction"]] * rules["sizes"][item["size"]]


def steps(model: dict, all_news: dict[str, dict]) -> list[dict]:
    """Every recorded step, oldest first: {risk, date, delta, item}."""
    ids = {r["id"] for r in model["risks"]}
    out = []
    for day in sorted(all_news):
        for item in all_news[day].get("items", []):
            if item.get("risk") in ids and item.get("direction") in DIRECTIONS and item.get("size") in model["rules"]["sizes"]:
                out.append({"risk": item["risk"], "date": day, "delta": step_size(model["rules"], item), "item": item})
    return out


def shift(rules: dict, risk_steps: list[dict], day: dt.date) -> float:
    """The log-odds the news adds to a risk's anchor on `day`."""
    half = rules["half_life_days"]
    total = sum(s["delta"] * 0.5 ** ((day - dt.date.fromisoformat(s["date"])).days / half)
                for s in risk_steps if dt.date.fromisoformat(s["date"]) <= day)
    cap = rules["max_drift"]
    return max(-cap, min(cap, total))


def level(model: dict, risk: dict, risk_steps: list[dict], day: dt.date) -> float:
    return sigmoid(logit(risk["anchor"]["p"]) + shift(model["rules"], risk_steps, day))


# ---- checking one day's reading of the news ------------------------------------------------------
def _text(problems: list, where: str, val, lo: int, hi: int):
    if not isinstance(val, str) or not (lo <= len(val.strip()) <= hi):
        problems.append(f"{where} must be text of {lo} to {hi} characters")


def validate_news(rec: dict, day: str, model: dict, earlier: dict[str, dict] | None = None,
                  today: dt.date | None = None) -> list[str]:
    """Problems with risk/news/<day>.json (an empty list means it passes everything but the quote check).
    `earlier` is the news already in the repository, so the same story is not counted twice."""
    rules, problems = model["rules"], []
    ids = {r["id"] for r in model["risks"]}
    today = today or dt.datetime.now(dt.timezone.utc).date()
    if not DAY.match(day):
        return [f"{day} is not a date"]
    d = dt.date.fromisoformat(day)
    if rec.get("date") != day:
        problems.append(f'"date" must be "{day}", the date in the file name')
    if d > today + dt.timedelta(days=1):
        problems.append("the date is in the future")
    if d < dt.date.fromisoformat(model["start"]):
        problems.append(f"the model starts on {model['start']}")
    _text(problems, '"reader"', rec.get("reader"), 3, 80)
    items = rec.get("items")
    if not isinstance(items, list) or len(items) > rules["max_items_per_day"]:
        return problems + [f'"items" must be a list of at most {rules["max_items_per_day"]} news items (it may be empty)']
    seen_urls = {s.get("url") for r in (earlier or {}).values() if isinstance(r, dict)
                 for it in r.get("items", []) if isinstance(it, dict) for s in it.get("sources", []) if isinstance(s, dict)}
    per_risk: dict[str, list[float]] = {}
    for n, it in enumerate(items, 1):
        where = f"item {n}"
        if not isinstance(it, dict):
            problems.append(f"{where} must be an object")
            continue
        if it.get("risk") not in ids:
            problems.append(f'{where}: "risk" must be one of {", ".join(sorted(ids))}')
            continue
        if it.get("direction") not in DIRECTIONS:
            problems.append(f'{where}: "direction" must be "up" or "down"')
            continue
        if it.get("size") not in rules["sizes"]:
            problems.append(f'{where}: "size" must be one of {", ".join(rules["sizes"])}')
            continue
        per_risk.setdefault(it["risk"], []).append(step_size(rules, it))
        _text(problems, f'{where}: "headline"', it.get("headline"), 10, 160)
        _text(problems, f'{where}: "why"', it.get("why"), 20, 500)
        src = it.get("sources")
        if not isinstance(src, list) or not 1 <= len(src) <= 3:
            problems.append(f"{where} needs 1 to 3 sources")
            continue
        for k, s in enumerate(src, 1):
            sw = f"{where}, source {k}"
            if not isinstance(s, dict) or not isinstance(s.get("url"), str) or not URL.match(s["url"]):
                problems.append(f'{sw}: "url" must be an https address')
                continue
            if s["url"] in seen_urls:
                problems.append(f"{sw}: {s['url']} was already counted on an earlier day; a story moves a risk once")
            _text(problems, f'{sw}: "quote"', s.get("quote"), 15, 500)
            pub = s.get("published")
            if not isinstance(pub, str) or not DAY.match(pub):
                problems.append(f'{sw}: "published" must be the date the source came out (YYYY-MM-DD)')
            elif not (d - dt.timedelta(days=rules["max_source_age_days"]) <= dt.date.fromisoformat(pub) <= d + dt.timedelta(days=1)):
                problems.append(f"{sw}: published {pub}; the news for {day} must be from the {rules['max_source_age_days']} days before it")
    for rid, deltas in per_risk.items():
        if len(deltas) > rules["max_items_per_risk_per_day"]:
            problems.append(f"{rid}: at most {rules['max_items_per_risk_per_day']} items a day for one risk")
        if abs(sum(deltas)) > rules["max_move_per_risk_per_day"] + 1e-9:
            problems.append(f"{rid}: the day's items move it by {sum(deltas):+.2f} in log-odds; the most a day may move a risk is "
                            f"±{rules['max_move_per_risk_per_day']}")
    return problems


def quote_record(rec: dict) -> dict:
    """The day's sources in the shape the quote checker reads (rfd/arena.check_quotes)."""
    return {"sources": [{"url": s["url"], "quote": s["quote"]} for it in rec.get("items", []) for s in it.get("sources", [])]}


# ---- what the site shows -----------------------------------------------------------------------
def _forecast_values(fc: dict[str, dict], rid: str) -> list[dict]:
    """[{name, url, series: [[day, p]], latest, latest_day}] for each forecast of a risk."""
    by: dict[str, dict] = {}
    for day in sorted(fc):
        for row in fc[day].get("forecasts", []):
            if row.get("risk") != rid or not isinstance(row.get("p"), (int, float)):
                continue
            f = by.setdefault(row["name"], {"name": row["name"], "url": row.get("url"), "match": row.get("match", "related"), "series": []})
            f["series"].append([day, round(float(row["p"]), 4)])
    for f in by.values():
        f["latest_day"], f["latest"] = f["series"][-1]
    return list(by.values())


def public(root: Path | None = None, today: dt.date | None = None) -> dict | None:
    """Everything the risk page shows, computed from the files (None when there is no model)."""
    root = root or RISK_DIR
    if not (root / "model.json").exists():
        return None
    model = load_model(root)
    all_news, fc = news(root), forecasts(root)
    today = today or dt.datetime.now(dt.timezone.utc).date()
    start = dt.date.fromisoformat(model["start"])
    days = [start + dt.timedelta(days=i) for i in range(max(0, (today - start).days) + 1)]
    st = steps(model, all_news)
    risks = []
    for r in model["risks"]:
        rs = [s for s in st if s["risk"] == r["id"]]
        series = [[d.isoformat(), round(level(model, r, rs, d), 5)] for d in days]
        at = lambda n: series[max(0, len(series) - 1 - n)][1]   # noqa: E731
        items = [{"date": s["date"], "delta": s["delta"],
                  "now": round(s["delta"] * 0.5 ** ((today - dt.date.fromisoformat(s["date"])).days / model["rules"]["half_life_days"]), 4),
                  **{k: s["item"].get(k) for k in ("direction", "size", "headline", "why", "sources")}} for s in reversed(rs)]
        risks.append({k: r.get(k) for k in ("id", "name", "short", "question", "horizon", "needs", "anchor", "drivers", "note")}
                     | {"today": at(0), "yesterday": at(1), "month_ago": at(30), "series": series, "items": items,
                        "shift": round(shift(model["rules"], rs, today), 4), "forecasts": _forecast_values(fc, r["id"])})
    readings = sorted(all_news)
    return {"as_of": today.isoformat(), "start": model["start"], "method": model.get("method"), "rules": model["rules"],
            "risks": risks, "readings": len(readings), "last_reading": readings[-1] if readings else None,
            "reader": all_news[readings[-1]].get("reader") if readings else None,
            "items": sum(len(r["items"]) for r in risks)}
