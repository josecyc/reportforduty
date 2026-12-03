#!/usr/bin/env python3
"""Fetch what forecasting platforms say today about each risk, into risk/forecasts/<today>.json.

    python3 tools/risk_fetch.py [--date YYYY-MM-DD] [--dry-run]

Each risk in risk/model.json lists its forecasts. A forecast names its platform and how to read it:

  {"source": "manifold",   "slug": "<market slug>"}                          the market's probability
  {"source": "manifold",   "slug": "<slug>", "answers": ["<answer>", ...]}  the sum of those answers
  {"source": "polymarket", "slugs": ["<market slug>", ...]}                 the sum of their "Yes" prices
  {"source": "kalshi",     "ticker": "<market ticker>"}                      the midpoint of bid and ask
                                                                            (the last trade if no quotes)

Metaculus is not used: since 2026 its API hides community predictions without special access.

Run once a day by .github/workflows/risk.yml. Only public, unauthenticated APIs are used. A
forecast that cannot be read is listed under "errors" and left out; nothing else changes.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rfd import risk  # noqa: E402

UA = "reportforduty-risk/1.0 (+https://reportforduty.si/#/risk)"


def get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read(2_000_000).decode("utf-8"))


def read(f: dict, get=get_json) -> float:
    src = f["source"]
    if src == "manifold":
        m = get(f"https://api.manifold.markets/v0/slug/{f['slug']}")
        if f.get("answers"):
            want = {a.lower() for a in f["answers"]}
            ps = [a["probability"] for a in m.get("answers", []) if a.get("text", "").lower() in want]
            if len(ps) != len(want):
                raise ValueError(f"found {len(ps)} of {len(want)} answers")
            return float(sum(ps))
        return float(m["probability"])
    if src == "polymarket":
        total = 0.0
        for slug in f["slugs"]:
            ms = get(f"https://gamma-api.polymarket.com/markets?slug={slug}")
            if not ms:
                raise ValueError(f"no Polymarket market {slug}")
            outcomes, prices = json.loads(ms[0]["outcomes"]), json.loads(ms[0]["outcomePrices"])
            total += float(prices[outcomes.index("Yes")])
        return total
    if src == "kalshi":
        m = get(f"https://api.elections.kalshi.com/trade-api/v2/markets/{f['ticker']}")["market"]
        bid, ask = (float(m.get(k) or 0) for k in ("yes_bid_dollars", "yes_ask_dollars"))
        if 0 < bid <= ask < 1:
            return (bid + ask) / 2
        return float(m["last_price_dollars"])
    raise ValueError(f"unknown source {src}")


def fetch_all(model: dict, get=get_json) -> tuple[list[dict], list[str]]:
    rows, errors = [], []
    for r in model["risks"]:
        for f in r.get("forecasts", []):
            try:
                p = read(f, get)
                if not 0 <= p <= 1:
                    raise ValueError(f"{p} is not a probability")
                rows.append({"risk": r["id"], "name": f["name"], "url": f["url"], "source": f["source"],
                             "match": f.get("match", "related"), "p": round(p, 4)})
            except Exception as exc:  # one platform failing must not stop the others
                errors.append(f"{r['id']} / {f['name']}: {exc}")
    return rows, errors


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", default=dt.datetime.now(dt.timezone.utc).date().isoformat())
    ap.add_argument("--dry-run", action="store_true", help="print, do not write")
    a = ap.parse_args()
    rows, errors = fetch_all(risk.load_model())
    out = {"date": a.date, "forecasts": rows, "errors": errors}
    text = json.dumps(out, ensure_ascii=False, indent=1) + "\n"
    if a.dry_run:
        print(text)
    else:
        path = risk.RISK_DIR / "forecasts" / f"{a.date}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(f"{len(rows)} forecasts, {len(errors)} errors -> {path}")
    for e in errors:
        print("  error:", e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
