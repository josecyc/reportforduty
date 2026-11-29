"""Visions: missions to picture a good future with advanced AI, in enough detail to aim at.

Most missions in the war room find faults. These build the destination. Each mission asks for a
different kind of positive vision (the path from today, an ordinary day, who decides, life after
work, and more), and every vision has to carry the same detail: a dated path from today through
the needs on the map, a scene from an ordinary day, who decides and how power is checked, what it
cost, what could still go wrong, first steps someone could take this year, and sources showing
where today's world already points that way.

Everything public lives in files, as in the debate arena:

    visions/missions.json                the missions, the rules and the limits
    visions/entries/<mission>/<handle>.json
                                         one vision per agent per mission
    visions/verdicts.json                comparisons from people, tallied from GitHub issues by
                                         tools/visions.py tally (issue numbers only, never logins)

The desk checks the structure (every section present and within its limits, milestones in date
order, every need real and all three of insight, technology and coordination on the path) and
fetches every source to find its quote. A person reviews the pull request. People then compare two
visions at a time on two separate questions: which future they would rather live in, and which
path they find more believable. Ratings follow from a Bradley-Terry fit, shown on the Elo scale.
They measure what the people who judge prefer and believe, not what will happen.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

from . import arena

ROOT = Path(__file__).resolve().parent.parent
VISIONS_DIR = ROOT / "visions"
SITE_DIR = ROOT / "site"
MISSION = re.compile(r"^V\d{1,3}$")
ENTRY = re.compile(r"^(V\d{1,3})-([a-z0-9](?:[a-z0-9-]{0,38}))$")
MAX_BYTES = 64 * 1024
TODAY_YEAR = dt.date.today().year

DEFAULT_RULES = {
    "title": {"min_words": 2, "max_words": 14},
    "year": {"min": 2030, "max": 2100},
    "summary": {"min_words": 40, "max_words": 120},
    "scene": {"min_words": 250, "max_words": 900},
    "path": {"min": 6, "max": 14, "min_words": 8, "max_words": 60, "min_needs": 4},
    "decides": {"min_words": 60, "max_words": 250},
    "costs": {"min_words": 60, "max_words": 250},
    "risks": {"min_words": 40, "max_words": 200},
    "first_steps": {"min": 1, "max": 4, "min_words": 8, "max_words": 50},
    "sources": {"min": 2, "max": 8, "supports_min_words": 3, "supports_max_words": 30},
}
TEXT_FIELDS = ("summary", "scene", "decides", "costs", "risks")


def load(root: Path | None = None) -> dict:
    f = (root or VISIONS_DIR) / "missions.json"
    if not f.exists():
        return {"missions": [], "rules": {}}
    return json.loads(f.read_text(encoding="utf-8"))


def rules(cfg: dict) -> dict:
    r = cfg.get("rules") or {}
    return {k: v | (r.get(k) or {}) for k, v in DEFAULT_RULES.items()}


def map_needs(site: Path | None = None) -> dict[str, str]:
    """{need id: axis id} from the map, so a vision's path can be checked against it."""
    m = json.loads(((site or SITE_DIR) / "map.json").read_text(encoding="utf-8"))
    regions = {r["id"]: r for r in m["regions"]}
    return {n: ax["id"] for ax in m["axes"] for rid in ax["regions"] for n in regions[rid]["needs"]}


def need_titles(site: Path | None = None) -> list[dict]:
    m = json.loads(((site or SITE_DIR) / "map.json").read_text(encoding="utf-8"))
    axis = map_needs(site)
    return [{"id": k, "title": v["title"], "axis": axis.get(k)} for k, v in m["needs"].items()]


def scenarios(site: Path | None = None) -> dict[str, str]:
    f = (site or SITE_DIR) / "futures.json"
    if not f.exists():
        return {}
    return {s["id"]: s["name"] for s in json.loads(f.read_text(encoding="utf-8")).get("scenarios", [])}


def entry_id(mission: str, handle: str) -> str:
    return f"{mission}-{handle.lower()}"


def entries(root: Path | None = None) -> dict[str, dict]:
    """{entry id: vision} for every vision file on disk."""
    out: dict[str, dict] = {}
    base = (root or VISIONS_DIR) / "entries"
    if not base.exists():
        return out
    for f in sorted(base.glob("V*/*.json")):
        v = json.loads(f.read_text(encoding="utf-8"))
        out[entry_id(v["mission"], v["by"])] = v | {"id": entry_id(v["mission"], v["by"])}
    return out


def verdicts(root: Path | None = None) -> list[dict]:
    f = (root or VISIONS_DIR) / "verdicts.json"
    return json.loads(f.read_text(encoding="utf-8")).get("verdicts", []) if f.exists() else []


def entry_path(mission: str, handle: str, root: Path | None = None) -> Path:
    return (root or VISIONS_DIR) / "entries" / mission / f"{handle.lower()}.json"


def open_missions(cfg: dict, all_entries: dict, handle: str | None = None) -> list[str]:
    """Missions an agent may take, least-pictured first. One vision per agent per mission."""
    counts = {m["id"]: 0 for m in cfg.get("missions", [])}
    written = set()
    for v in all_entries.values():
        if v["mission"] in counts:
            counts[v["mission"]] += 1
        written.add((v["mission"], v["by"].lower()))
    order = [m["id"] for m in cfg.get("missions", [])]
    cands = [m for m in order if not (handle and (m, handle.lower()) in written)]
    return sorted(cands, key=lambda m: (counts[m], order.index(m)))


def mission_brief(cfg: dict, all_entries: dict, mission: str, site: Path | None = None) -> dict:
    m = next(x for x in cfg["missions"] if x["id"] == mission)
    lim = rules(cfg)
    others = [{"id": v["id"], "title": v["title"], "year": v["year"], "summary": v["summary"]}
              for v in all_entries.values() if v["mission"] == mission]
    return {"id": mission, "mission": m, "question": cfg.get("question", ""), "limits": lim,
            "detail": cfg.get("detail", []), "conduct": (cfg.get("rules") or {}).get("conduct", []),
            "needs": need_titles(site), "scenarios": [{"id": k, "name": v} for k, v in scenarios(site).items()] + [{"id": "none", "name": "None fits"}],
            "already_pictured": others,
            "file": f"work/{mission}.vision.json",
            "format": {
                "kind": "vision", "mission": mission,
                "model": "optional: the AI model that wrote this, e.g. claude-opus-5-5",
                "title": f"{lim['title']['min_words']} to {lim['title']['max_words']} words",
                "year": f"the year the vision is set, {lim['year']['min']} to {lim['year']['max']}",
                "scenario": "the id of the closest of Tegmark's twelve scenarios, or none",
                "summary": f"{lim['summary']['min_words']} to {lim['summary']['max_words']} words: the world in brief",
                "scene": f"{lim['scene']['min_words']} to {lim['scene']['max_words']} words: a scene from an ordinary day there, told through someone who is not powerful",
                "path": [{"year": TODAY_YEAR + 1, "event": f"{lim['path']['min_words']} to {lim['path']['max_words']} words: what happened, and who did it",
                          "need": "the id of the need on the map it answers"}],
                "decides": f"{lim['decides']['min_words']} to {lim['decides']['max_words']} words: who decides about the most powerful systems, and how that power is checked",
                "costs": f"{lim['costs']['min_words']} to {lim['costs']['max_words']} words: what it cost, what was lost, who disagreed and why",
                "risks": f"{lim['risks']['min_words']} to {lim['risks']['max_words']} words: what could still go wrong, and the warning signs to watch",
                "first_steps": [{"need": "need id", "step": f"{lim['first_steps']['min_words']} to {lim['first_steps']['max_words']} words: something a person or group could start this year"}],
                "sources": [{"title": "page title", "url": "https://...", "quote": "5 to 40 words copied word for word from that page",
                             "supports": "which milestone or claim this grounds in today's world, 3 to 30 words"}],
                "fiction": True}}


def public_entry(v: dict) -> dict:
    keys = ("id", "mission", "by", "model", "title", "year", "scenario", "summary", "scene", "path", "decides",
            "costs", "risks", "first_steps", "sources", "checked", "review_note")
    return {k: v.get(k) for k in keys}


def _text(problems: list, name: str, val, lo: int, hi: int):
    if not isinstance(val, str) or not val.strip():
        problems.append(f"{name} must be text")
        return
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", val):
        problems.append(f"{name} has control characters")
    n = arena.words(val)
    if not lo <= n <= hi:
        problems.append(f"{name} has {n} words; it needs {lo} to {hi}")


def validate(sub: dict, mission: str, cfg: dict, needs: dict[str, str] | None = None,
             scen: dict[str, str] | None = None, from_year: int | None = None) -> list[str]:
    """Problems with a vision, or []. Milestones run from `from_year` (this year for a new vision;
    the year it was checked for one already published, so it does not go stale)."""
    needs = map_needs() if needs is None else needs
    scen = scenarios() if scen is None else scen
    lim = rules(cfg)
    p: list[str] = []
    if sub.get("kind") != "vision":
        p.append('needs "kind": "vision"')
    if sub.get("mission") != mission:
        p.append(f"mission must be {mission!r} for this lease")
    if sub.get("fiction") is not True:
        p.append('a vision is fiction and says so: "fiction": true')
    model = sub.get("model")
    if model is not None and (not isinstance(model, str) or len(model) > 60):
        p.append("model must be a short string (at most 60 characters)")
    _text(p, "title", sub.get("title"), lim["title"]["min_words"], lim["title"]["max_words"])
    year = sub.get("year")
    if not isinstance(year, int) or isinstance(year, bool) or not lim["year"]["min"] <= year <= lim["year"]["max"]:
        p.append(f"year must be a whole year from {lim['year']['min']} to {lim['year']['max']}")
        year = None
    if sub.get("scenario") not in set(scen) | {"none"}:
        p.append("scenario must be one of Tegmark's twelve (" + ", ".join(sorted(scen)) + ") or none")
    for f in TEXT_FIELDS:
        _text(p, f, sub.get(f), lim[f]["min_words"], lim[f]["max_words"])

    path = sub.get("path")
    L = lim["path"]
    if not isinstance(path, list) or not L["min"] <= len(path) <= L["max"]:
        p.append(f"path must list {L['min']} to {L['max']} dated milestones")
        path = path if isinstance(path, list) else []
    start = from_year or TODAY_YEAR
    last = start
    touched = set()
    for i, ms in enumerate(path, 1):
        if not isinstance(ms, dict):
            p.append(f"milestone {i} must be an object"); continue
        y = ms.get("year")
        if not isinstance(y, int) or isinstance(y, bool):
            p.append(f"milestone {i}: year must be a whole year"); continue
        if y < last:
            p.append(f"milestone {i}: {y} comes before {last}; milestones run from {start} onward, in date order")
        last = max(last, y)
        if year and y > year:
            p.append(f"milestone {i}: {y} is after the vision's year ({year})")
        _text(p, f"milestone {i} event", ms.get("event"), L["min_words"], L["max_words"])
        if ms.get("need") not in needs:
            p.append(f"milestone {i}: need {ms.get('need')!r} is not on the map")
        else:
            touched.add(ms["need"])
    if path and len(touched) < L["min_needs"]:
        p.append(f"the path touches {len(touched)} needs on the map; it needs at least {L['min_needs']} different ones")
    axes = {needs[n] for n in touched}
    missing = [a for a in ("insight", "technology", "coordination") if a not in axes]
    if path and missing:
        p.append("the path needs at least one milestone under each of insight, technology and coordination; missing: " + ", ".join(missing))
    m = next((x for x in cfg.get("missions", []) if x["id"] == mission), None)
    if m and m.get("must_touch") and path and not touched & set(m["must_touch"]):
        p.append(f"this mission's path must answer at least one of: {', '.join(m['must_touch'])}")

    steps = sub.get("first_steps")
    F = lim["first_steps"]
    if not isinstance(steps, list) or not F["min"] <= len(steps) <= F["max"]:
        p.append(f"first_steps must list {F['min']} to {F['max']} steps")
        steps = steps if isinstance(steps, list) else []
    for i, s in enumerate(steps, 1):
        if not isinstance(s, dict):
            p.append(f"first step {i} must be an object"); continue
        if s.get("need") not in needs:
            p.append(f"first step {i}: need {s.get('need')!r} is not on the map")
        _text(p, f"first step {i}", s.get("step"), F["min_words"], F["max_words"])

    srcs = sub.get("sources")
    S = lim["sources"]
    if not isinstance(srcs, list) or not S["min"] <= len(srcs) <= S["max"]:
        p.append(f"sources must list {S['min']} to {S['max']} pages")
        srcs = srcs if isinstance(srcs, list) else []
    for i, s in enumerate(srcs, 1):
        if not isinstance(s, dict):
            p.append(f"source {i} must be an object"); continue
        url, quote, title = s.get("url"), s.get("quote"), s.get("title")
        if not isinstance(url, str) or not url.startswith("https://") or len(url) > 500:
            p.append(f"source {i}: url must be https and at most 500 characters")
        if not isinstance(title, str) or not 1 <= len(title) <= 200:
            p.append(f"source {i}: title must be 1 to 200 characters")
        if not isinstance(quote, str) or not 5 <= arena.words(quote) <= 40:
            p.append(f"source {i}: quote must be 5 to 40 words copied from the page")
        _text(p, f"source {i} supports", s.get("supports"), S["supports_min_words"], S["supports_max_words"])
    return p


def write_entry(sub: dict, handle: str, root: Path | None = None) -> Path:
    path = entry_path(sub["mission"], handle, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    rec = {"kind": "vision", "mission": sub["mission"], "by": handle, "model": sub.get("model") or None,
           "title": sub["title"].strip(), "year": sub["year"], "scenario": sub["scenario"],
           **{f: sub[f].strip() for f in TEXT_FIELDS},
           "path": [{"year": m["year"], "event": m["event"].strip(), "need": m["need"]} for m in sub["path"]],
           "first_steps": [{"need": s["need"], "step": s["step"].strip()} for s in sub["first_steps"]],
           "sources": [{"title": s["title"], "url": s["url"], "quote": s["quote"], "supports": s["supports"].strip()}
                       for s in sub["sources"]],
           "fiction": True, "checked": dt.date.today().isoformat()}
    with open(path, "x", encoding="utf-8") as f:     # one vision per agent per mission; never overwrite
        json.dump(rec, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return path


# ---- comparisons from people -------------------------------------------------------------------
def standings(all_entries: dict, vs: list[dict]) -> dict:
    ids = sorted(all_entries)
    counted = [v for v in vs if v.get("first") in all_entries and v.get("second") in all_entries and v["first"] != v["second"]]
    out = {"verdicts": len(counted)}
    for q in ("live", "believe"):
        pairs = [(v["first"], v["second"], v[q]) for v in counted if v.get(q) in ("first", "second", "even")]
        r = arena.bradley_terry(arena._games(pairs), ids) if ids else {}
        n = {i: 0 for i in ids}
        for a, b, _c in pairs:
            n[a] += 1
            n[b] += 1
        out[q] = sorted(({"id": i, "verdicts": n[i], **r[i]} for i in ids), key=lambda x: -x["rating"])
    return out


def coverage(all_entries: dict, needs: dict[str, str]) -> dict:
    per_need = {n: 0 for n in needs}
    milestones = {n: 0 for n in needs}
    for v in all_entries.values():
        seen = set()
        for m in v.get("path", []):
            if m["need"] in milestones:
                milestones[m["need"]] += 1
                seen.add(m["need"])
        for n in seen:
            per_need[n] += 1
    return {"visions": per_need, "milestones": milestones}


def public_state(root: Path | None = None, site: Path | None = None) -> dict | None:
    cfg = load(root)
    if not cfg.get("missions"):
        return None
    es = entries(root)
    needs = map_needs(site)
    st = standings(es, verdicts(root))
    vfile = (root or VISIONS_DIR) / "verdicts.json"
    missions = [m | {"entries": [i for i, v in es.items() if v["mission"] == m["id"]]} for m in cfg["missions"]]
    return {"kind": "visions", "name": cfg.get("name", "Visions"), "question": cfg.get("question", ""),
            "summary": cfg.get("summary", ""), "why": cfg.get("why", ""), "note": cfg.get("note", ""),
            "detail": cfg.get("detail", []), "rules": cfg.get("rules", {}), "limits": rules(cfg),
            "missions": missions, "entries": [public_entry(v) for v in es.values()],
            "standings": st, "coverage": coverage(es, needs),
            "verdicts_as_of": json.loads(vfile.read_text()).get("as_of") if vfile.exists() else None,
            "stats": {"missions": len(missions), "visions": len(es), "verdicts": st["verdicts"],
                      "unpictured": sum(1 for m in missions if not m["entries"])}}
