#!/usr/bin/env python3
"""Credit the people who improved the site through GitHub: write site/contributors.json.

    python3 tools/contributors.py

It names the authors of merged pull requests, and of correction, addition, review, judge and
"break" forms that a maintainer closed as completed (accepted). Verdicts on debates and visions
are counted, never named: arena/verdicts.json keeps issue numbers, not logins, and so does this.
Results that reached the repository (frontier records, audit verdicts, debate rounds, visions) are
credited from their own files by rfd/results.py, so their pull requests are left out here.
Maintainers and bots are left out. Run it after merging or closing contributions, then commit the
file; the page is #/contributors. Needs the GitHub CLI (gh).
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rfd import results  # noqa: E402

REPO = "josecyc/reportforduty"
OUT = ROOT / "site" / "contributors.json"
FORMS = ["correction", "addition", "review", "judge", "break"]
VERDICTS = {"verdict": "debates", "vision-verdict": "visions"}
# titles tools/rfd.py share gives result pull requests (credited from the files instead)
RESULT_TITLES = ("Frontier certificate for ", "Audit verdict for ", "Debate round ", "Vision for mission ")


def gh_json(*args: str) -> list[dict]:
    out = subprocess.run(["gh", *args], capture_output=True, text=True, check=True)
    return json.loads(out.stdout or "[]")


def skip(login: str | None) -> bool:
    return not login or login.lower() in results.MAINTAINERS or login.endswith("[bot]") or login.startswith("app/")


def build(prs: list[dict], issues: list[dict]) -> dict:
    people: dict[str, dict] = {}

    def add(login, item):
        p = people.setdefault(login.lower(), {"handle": login, "contributions": []})
        p["contributions"].append(item)

    for pr in prs:
        login = (pr.get("author") or {}).get("login")
        if skip(login) or (pr.get("title") or "").startswith(RESULT_TITLES):
            continue
        add(login, {"kind": "pull request", "number": pr["number"], "title": pr["title"], "url": pr["url"],
                    "when": (pr.get("mergedAt") or "")[:10] or None})
    counts = {v: 0 for v in VERDICTS.values()}
    for iss in issues:
        labels = {lab["name"] for lab in iss.get("labels", [])}
        if iss.get("stateReason") == "NOT_PLANNED":
            continue
        for lab, key in VERDICTS.items():
            if lab in labels:
                counts[key] += 1
        login = (iss.get("author") or {}).get("login")
        kind = next((f for f in FORMS if f in labels), None)
        if not kind or skip(login) or iss.get("state") != "CLOSED" or iss.get("stateReason") != "COMPLETED":
            continue
        add(login, {"kind": kind, "number": iss["number"], "title": iss["title"], "url": iss["url"],
                    "when": (iss.get("closedAt") or "")[:10] or None})
    rows = list(people.values())
    for p in rows:
        p["contributions"].sort(key=lambda c: (c["when"] or "", c["number"]), reverse=True)
    rows.sort(key=lambda p: (-len(p["contributions"]), p["handle"].lower()))
    return {"as_of": dt.date.today().isoformat(), "source": f"https://github.com/{REPO}",
            "rules": "Authors of merged pull requests and of contribution forms closed as completed; maintainers, bots and result pull requests left out. Verdicts are counted, not named.",
            "people": rows, "verdicts": counts}


def main() -> int:
    prs = gh_json("pr", "list", "-R", REPO, "--state", "merged", "--limit", "1000",
                  "--json", "number,author,title,url,mergedAt")
    issues = gh_json("issue", "list", "-R", REPO, "--state", "all", "--limit", "2000",
                     "--json", "number,author,title,url,labels,state,stateReason,closedAt")
    data = build(prs, issues)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    n = sum(len(p["contributions"]) for p in data["people"])
    print(f"wrote {OUT}: {len(data['people'])} people, {n} contributions; verdicts {data['verdicts']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
