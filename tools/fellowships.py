#!/usr/bin/env python3
"""Where AI safety fellowships train new researchers, set against the map's needs.

Reads the dataset behind Pranjal Garg, "AI safety research landscape through the lens of
fellowships" (LessWrong, 2026-12-02): public project and mentor listings of MATS, SPAR, Pivotal and
AI Safety Camp, cohorts 2021-2027, each tagged with technical research themes by an AI model and
checked against a second one. The dataset has no license, so this repository keeps only the counts
this script derives (site/fellowships.json), never the rows. Get the data and re-run:

    git clone https://github.com/neurogarg/res_fellowship_analysis /tmp/fellowships
    python3 tools/fellowships.py /tmp/fellowships/ai_safety_projects_claude_generated.csv

The counting follows the post's notebook: the same programs and themes left out, mentors split on
"; " with nicknames and "Dr" dropped, a project's weight split evenly across its themes, and cohorts
starting in 2025 or earlier compared with 2026-27. THEME_NEEDS and THEME_PARTLY, the links from each theme to the
needs on the map, are this project's judgement, shown on the site so anyone can dispute it.
"""
import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site" / "fellowships.json"

EXCLUDED_PROGRAMS = {"Constellation Astra", "LASR Labs"}   # too few rows (as in the notebook)
EXCLUDED_THEMES = {                                        # the post covers technical themes only
    "Biosecurity & AIxBio",
    "AI governance & policy (not labelled governance by the program)",
    "Other catastrophic/existential risk (non-AI)",
    "Unclassifiable (mentor name or generic label only)",
}

# Each theme, and the needs on the map whose question it is about. [] = no need on the map asks it.
THEME_NEEDS = {
    "Mechanistic interpretability": ["inside"],
    "Alignment/propensity evals & auditing": ["audit"],
    "Alignment training & post-training science": ["learn"],
    "Agent foundations & formal/theoretical alignment": ["specify"],
    "AI control": ["contain"],
    "Multi-agent safety": [],
    "Scheming, deception & sandbagging": ["learn"],
    "Dangerous-capability evaluations": ["evals"],
    "Adversarial robustness, jailbreaks & misuse safeguards": ["misuse"],
    "Model organisms & emergent misalignment": ["risk", "learn"],
    "Scalable oversight, debate & AI judges": ["oversee"],
    "AI security & hardware security": ["security"],
    "Forecasting, strategy & economics of AI": ["forecast", "timelines"],
    "Epistemics, persuasion & societal impacts": [],
    "Chain-of-thought faithfulness & monitorability": ["contain"],
    "Model character, personas & model psychology": ["specify"],
    "Learning dynamics, generalisation & DL theory": ["learn"],
    "Introspection, self-knowledge, situational & evaluation awareness": ["evals"],
    "Probes & white-box monitoring": ["inside", "contain"],
    "AI welfare & moral status": [],
    "Science of evals": ["evals"],
    "Field-building, education & communications": ["newcomers"],
    "Founding, startups & research infrastructure": [],
    "Reward hacking & specification gaming": ["specify"],
    "Automating alignment research & AI R&D automation": [],
    "Compute & AI verification (technical governance)": ["verify"],
    "Unlearning, data filtering & capability removal": ["misuse"],
    "Training-data attribution & influence functions": ["inside"],
}
# Themes that are only partly about a need: shown on the need's page, left out of its totals. (Of 106
# agent-foundations projects, about 13 mention proofs or guarantees and 5 corrigibility.)
THEME_PARTLY = {
    "Agent foundations & formal/theoretical alignment": ["offswitch", "prove"],
    "Alignment/propensity evals & auditing": ["learn"],
    "Scheming, deception & sandbagging": ["evals"],
    "Forecasting, strategy & economics of AI": ["priorities"],
    "Chain-of-thought faithfulness & monitorability": ["oversee"],
    "Introspection, self-knowledge, situational & evaluation awareness": ["learn"],
}
# Needs whose work the count leaves out on purpose (governance and policy projects were dropped).
OUT_OF_SCOPE = ["race", "rules", "accountability", "views"]


def short(theme):
    return re.sub(r" \(.*\)", "", theme)


def mentors_of(text):
    out = []
    for m in text.split("; "):
        m = re.sub(r"\s*\(.*?\)", "", m)
        m = re.sub(r"^Dr\.? ", "", m).strip()
        if m:
            out.append(m)
    return out


def analyse(rows):
    """rows: dicts from the CSV. Returns the counts the site shows."""
    projects = []
    for r in rows:
        if r["program"] in EXCLUDED_PROGRAMS:
            continue
        themes = [t.strip() for t in r["themes"].split(";") if t.strip()]
        themes = [t for t in themes if t not in EXCLUDED_THEMES]
        if not themes:
            continue
        try:
            year = int(float(r["year"]))
        except ValueError:
            year = None
        projects.append({"id": r["row_id"], "program": r["program"], "year": year,
                         "themes": themes, "mentors": mentors_of(r["mentors"])})
    unknown = ({t for p in projects for t in p["themes"]} | set(THEME_PARTLY)) - set(THEME_NEEDS)
    if unknown:
        raise SystemExit(f"themes with no entry in THEME_NEEDS: {sorted(unknown)}")

    weight, early, late = defaultdict(float), defaultdict(float), defaultdict(float)
    count, mentors = defaultdict(set), defaultdict(set)
    need_count, need_mentors = defaultdict(set), defaultdict(set)
    for p in projects:
        w = 1 / len(p["themes"])
        for t in p["themes"]:
            weight[t] += w
            count[t].add(p["id"])
            mentors[t].update(p["mentors"])
            for n in THEME_NEEDS[t]:
                need_count[n].add(p["id"])
                need_mentors[n].update(p["mentors"])
            if p["year"] is not None:
                (early if p["year"] <= 2025 else late)[t] += w
    e_tot, l_tot = sum(early.values()), sum(late.values())
    themes = []
    for t in sorted(THEME_NEEDS, key=lambda t: (-len(mentors[t]), t)):
        if t not in weight:
            continue
        themes.append({"theme": short(t), "needs": THEME_NEEDS[t], "partly": THEME_PARTLY.get(t, []), "mentors": len(mentors[t]),
                       "projects": len(count[t]), "weighted": round(weight[t], 1),
                       "share_to_2025": round(100 * early[t] / e_tot, 1),
                       "share_2026_27": round(100 * late[t] / l_tot, 1)})
    return {
        "projects": len(projects),
        "programs": sorted({p["program"] for p in projects}),
        "years": [min(p["year"] for p in projects if p["year"]), max(p["year"] for p in projects if p["year"])],
        "mentors": len({m for p in projects for m in p["mentors"]}),
        "themes": themes,
        # distinct mentors and projects on any theme that serves the need
        "needs": {n: {"mentors": len(need_mentors[n]), "projects": len(need_count[n])}
                  for n in sorted({n for ns in THEME_NEEDS.values() for n in ns})},
    }


SOURCE = {
    "title": "AI safety research landscape through the lens of fellowships",
    "author": "Pranjal Garg",
    "where": "LessWrong",
    "date": "2026-12-02",
    "url": "https://www.lesswrong.com/posts/yyW9rifbXMe6BgkPi/ai-safety-research-landscape-through-the-lens-of-fellowships",
    "data": "https://github.com/neurogarg/res_fellowship_analysis",
}
# Checked word for word against the post on 2026-12-02.
QUOTES = [
    "I found that mechanistic interpretability is the largest theme, but its share fell from 21% to 12% between the pre-2026 and 2026–27 cohorts.",
    "Overall, fellowships seem to follow where the field's attention already is, more than leading it.",
    "For example, automating alignment research is central to many threat models but has only 25 mentors.",
    "These are project offers, not outcomes, and their impact cannot be determined from the current analysis.",
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", help="ai_safety_projects_claude_generated.csv from the dataset")
    ap.add_argument("--commit", default="", help="the dataset commit read, recorded with the counts")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    with open(a.csv, encoding="utf-8-sig", newline="") as f:
        result = analyse(list(csv.DictReader(f)))
    data = {"source": {**SOURCE, "data_commit": a.commit, "checked": "2026-12-02"}, "quotes": QUOTES,
            "out_of_scope": OUT_OF_SCOPE, **result}
    Path(a.out).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{result['projects']} projects, {result['mentors']} mentors, {len(result['themes'])} themes -> {a.out}")


if __name__ == "__main__":
    main()
