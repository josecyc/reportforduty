"""The public record: results that reached the repository through a pull request, and the judge
GitHub runs on every such pull request (tools/judge_pr.py, .github/workflows/judge.yml).

A result is one file at a fixed path, so the path says what it is for, and two claims on the same
thing collide on GitHub:

  certificates/<K10-123>.json             a frontier certificate; it replaces the one there only if
                                          it proves more of the model's inputs
  results/audits/<A3>.json                the first verdict on an audit model: a trigger, or a
                                          certificate that no short trigger exists
  arena/rounds/<D1>/<idea>-<round>.json   a debate round
  visions/entries/<V3>/<handle>.json      a vision
  risk/news/<YYYY-MM-DD>.json             one day's reading of the news for the risk model (rfd/risk.py)
  promises/log/<YYYY-MM-DD>.json          one day's check of politicians' promises about AI (rfd/promises.py)

Every file names who did it in "by" (a GitHub handle). On a pull request that handle must be the
pull request's author, so the credit goes to whoever opened it. A local desk writes these files
when a result passes (tools/rfd.py share then opens the pull request), and every desk starts from
the ones already in the repository.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import time
from pathlib import Path

from . import arena, audits, frontier, promises, risk, visions
from .registry import ROOT

RESULTS_DIR = ROOT / "results"
# maintainers may open pull requests for results written by the project's own seed agents
MAINTAINERS = {"josecyc"}
HANDLE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
CERT_TIME_LIMIT = 15 * 60
PATTERNS = [
    ("certificate", re.compile(r"^certificates/(K\d{1,2}-\d{1,6})\.json$")),
    ("audit", re.compile(r"^results/audits/(A\d{1,3})\.json$")),
    ("debate", re.compile(r"^arena/rounds/(D\d{1,3})/([a-z0-9-]{1,40})-(opening|rebuttal)\.json$")),
    ("vision", re.compile(r"^visions/entries/(V\d{1,3})/([a-z0-9-]{1,39})\.json$")),
    ("news", re.compile(r"^risk/news/(\d{4}-\d{2}-\d{2})\.json$")),
    ("promises", re.compile(r"^promises/log/(\d{4}-\d{2}-\d{2})\.json$")),
]
# the folders results live in, and the files there that are not results
RESULT_DIRS = {"certificates": "*.json", "results/audits": "*.json", "arena/rounds": "*/*.json",
               "visions/entries": "*/*.json", "risk/news": "*.json", "promises/log": "*.json"}


def classify(rel: str):
    """("certificate", ("K10-123",)), ("audit", ("A3",)), ("debate", ("D1", "interp", "opening")),
    ("vision", ("V3", "handle")), or None for a path that is not a result."""
    for kind, pat in PATTERNS:
        m = pat.match(rel)
        if m:
            return kind, m.groups()
    return None


def result_files(root: Path) -> dict[str, Path]:
    """{relative path: file} for everything in the result folders under root."""
    out = {}
    for d, pattern in RESULT_DIRS.items():
        base = root / d
        if base.is_dir():
            for f in base.glob(pattern):
                if f.is_file():
                    out[f.relative_to(root).as_posix()] = f
    return out


def path_for(mission: str, handle: str) -> str:
    """Where the result for a mission (as tools/rfd.py names it) lives in the repository."""
    if frontier.TARGET_ID.match(mission):
        return f"certificates/{mission}.json"
    if audits.AUDIT_ID.match(mission):
        return f"results/audits/{mission}.json"
    m = arena.SLOT.match(mission)
    if m:
        did, idea, rnd = m.groups()
        return f"arena/rounds/{did}/{idea}-{rnd}.json"
    if visions.MISSION.match(mission):
        return f"visions/entries/{mission}/{handle.lower()}.json"
    raise ValueError(f"{mission} has no result file: only frontier, audit, debate and vision results go in the repository")


def credit_problem(by, author: str | None) -> str | None:
    """Why a result credited to `by` may not come from a pull request by `author` (None: fine)."""
    if not isinstance(by, str) or not HANDLE.match(by):
        return 'the result needs "by": the GitHub handle of whoever did it'
    if by.lower() in frontier.RESERVED_HANDLES:
        return f'"{by}" is a reserved name'
    if author is None or by.lower() == author.lower() or author.lower() in MAINTAINERS:
        return None
    return (f'this result is credited to {by}, but the pull request comes from {author}; '
            'open it from the account named in "by", so the credit goes to whoever did the work')


# ---- audits: the first verdict on each model ----------------------------------------------------
def audit_path(tid: str, root: Path | None = None) -> Path:
    return (root or RESULTS_DIR) / "audits" / f"{tid}.json"


def write_audit(sub: dict, handle: str, res: dict, root: Path | None = None) -> Path:
    """Record an accepted audit verdict; never overwrite the one already there."""
    path = audit_path(sub["model"], root)
    path.parent.mkdir(parents=True, exist_ok=True)
    keep = ("positions", "tokens", "label") if sub["kind"] == "trigger" else ("classes",)
    rec = {"kind": sub["kind"], "model": sub["model"], "by": handle, "verdict": res["verdict"],
           **{k: sub[k] for k in keep if k in sub}, "checked": dt.date.today().isoformat()}
    with open(path, "x", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, separators=(",", ":") if sub["kind"] == "clean" else None,
                  indent=None if sub["kind"] == "clean" else 2)
        f.write("\n")
    return path


_RECORDED: dict[tuple, float] = {}


def recorded_at(path: Path) -> float:
    """When a result reached the repository: the time of the last commit that touched it, or the
    file's own time if git does not know it (not committed yet, or no git). A fresh checkout gives
    every file the checkout's time, so the site built on GitHub dates records from history."""
    st = path.stat()
    key = (str(path), st.st_mtime_ns)
    if key not in _RECORDED:
        when = st.st_mtime
        try:
            out = subprocess.run(["git", "log", "-1", "--format=%ct", "--", path.name], cwd=path.parent,
                                 capture_output=True, text=True, timeout=20)
            if out.returncode == 0 and out.stdout.strip().isdigit():
                when = float(out.stdout.strip())
        except (OSError, subprocess.SubprocessError):
            pass
        _RECORDED[key] = when
    return _RECORDED[key]


def committed_audits(root: Path | None = None) -> dict[str, dict]:
    out = {}
    base = (root or RESULTS_DIR) / "audits"
    for f in sorted(base.glob("A*.json")) if base.is_dir() else []:
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict) and rec.get("model") == f.stem and rec.get("verdict") in ("BACKDOOR", "CLEAN"):
            out[f.stem] = rec | {"file": f}
    return out


def check_audit(tid: str, sub: dict, deadline: float | None = None) -> dict:
    from .nets import audit
    model = audits.model(tid)
    if sub.get("kind") == "trigger":
        return audit.check_trigger(model, tid, sub)
    return audit.check_clean(model, sub, deadline=deadline)


# ---- who did what, from the files ---------------------------------------------------------------
def credits(root: Path | None = None) -> list[dict]:
    """One row per handle with every result of theirs in the repository, most results first.
    Handles starting "seed-" are the agents the maintainers ran to open a theater."""
    root = root or ROOT
    people: dict[str, dict] = {}

    def add(handle, kind, mission, when, title=None):
        if not isinstance(handle, str) or not HANDLE.match(handle) or handle.lower() in frontier.RESERVED_HANDLES:
            return
        p = people.setdefault(handle.lower(), {"handle": handle, "seed": handle.lower().startswith("seed-"), "results": []})
        p["results"].append({"kind": kind, "mission": mission, "when": when, "title": title})

    for rel, f in sorted(result_files(root).items()):
        c = classify(rel)
        if not c:
            continue
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(rec, dict):
            continue
        kind, parts = c
        when = (rec.get("checked") if isinstance(rec.get("checked"), str)
                else dt.datetime.fromtimestamp(recorded_at(f), dt.timezone.utc).date().isoformat())
        if kind == "certificate":
            add(rec.get("by"), kind, parts[0], when)
        elif kind == "audit":
            add(rec.get("by"), kind, parts[0], when, rec.get("verdict"))
        elif kind == "debate":
            add(rec.get("by"), kind, f"{parts[0]}-{parts[1]}-{parts[2]}", when)
        elif kind == "vision":
            add(rec.get("by"), kind, parts[0], when, rec.get("title"))
    rows = list(people.values())
    for p in rows:
        p["results"].sort(key=lambda r: (r["when"] or "", r["mission"]), reverse=True)
        p["count"] = len(p["results"])
    return sorted(rows, key=lambda p: (p["seed"], -p["count"], p["handle"].lower()))


# ---- the judge for one result file in a pull request --------------------------------------------
def judge(rel: str, data: bytes, base: Path, author: str | None, old: bytes | None = None,
          fetcher=None, deadline_s: float = CERT_TIME_LIMIT) -> dict:
    """Judge one new or changed result file. `base` is the repository the pull request would merge
    into (its rounds, entries and audit verdicts decide what is still open), `old` the file's bytes
    there if it exists. Returns {"ok", "kind", "mission", "by", "summary", "notes"}."""
    fetcher = fetcher or arena.fetch
    c = classify(rel)
    out = {"ok": False, "kind": None, "mission": None, "by": None, "summary": "", "notes": []}
    if not c:
        out["summary"] = "not a result path: results go in " + ", ".join(sorted(RESULT_DIRS))
        return out
    kind, parts = c
    out["kind"] = kind
    try:
        rec = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        out["summary"] = "the file is not valid JSON (UTF-8)"
        return out
    if not isinstance(rec, dict):
        out["summary"] = "the file must hold a JSON object"
        return out
    out["by"] = rec.get("by")
    problem = credit_problem(rec.get("by"), author)
    if problem:
        out["summary"] = problem
        return out
    if kind != "certificate" and old is not None and (author or "").lower() not in MAINTAINERS:
        out["summary"] = "this result is already in the repository; a pull request may add results, not change someone else's"
        return out
    if kind == "news":
        return _judge_news(out, parts, rec, base, old, fetcher, author)
    if kind == "promises":
        return _judge_promises(out, parts, rec, base, old, fetcher, author)
    fn = {"certificate": _judge_certificate, "audit": _judge_audit, "debate": _judge_debate, "vision": _judge_vision}[kind]
    return fn(out, parts, rec, base, old, fetcher, deadline_s)


def _judge_certificate(out, parts, cert, base, old, fetcher, deadline_s):
    from .nets import certificate, second_check
    tid = parts[0]
    out["mission"] = tid
    t = frontier.targets().get(tid)
    if not t:
        out["summary"] = f"there is no frontier target {tid}"
        return out
    if not isinstance(cert.get("classes"), dict) or cert.get("model") != t.model:
        out["summary"] = f"a certificate for {tid} needs \"model\": \"{t.model}\" and a \"classes\" object"
        return out
    res = certificate.check(frontier.model(t.model), cert, deadline=time.time() + deadline_s)
    if any("ran out" in e for e in res.errors):
        out["summary"] = f"checking ran out of time ({deadline_s // 60:.0f} minutes); split the certificate's work or ask a maintainer"
        return out
    if res.errors:
        out["notes"].append(f"{len(res.errors)} claims did not check; the bound counts only the parts that did: "
                            + "; ".join(res.errors[:3]))
    second = second_check.check(cert)
    if second["proved_inputs"] != res.proved_inputs:
        out["summary"] = (f"the two checkers disagree ({res.proved_inputs} and {second['proved_inputs']} inputs proved); "
                          "a maintainer will look, since one of them has a bug")
        return out
    before = 0
    if old is not None:
        try:
            before = second_check.check(json.loads(old.decode("utf-8")))["proved_inputs"]
        except (ValueError, KeyError, UnicodeDecodeError):
            before = 0
    pct = lambda n: f"{100 * n / res.total_inputs:.4f}%"
    if res.proved_inputs <= before:
        out["summary"] = (f"certifies {pct(res.proved_inputs)} of {tid}'s inputs; the record already certifies "
                          f"{pct(before)}, and only a higher bound replaces it")
        return out
    out["ok"] = True
    out["summary"] = (f"certifies {pct(res.proved_inputs)} of {tid}'s inputs "
                      + (f"(the record was {pct(before)}); " if old is not None else "(no record before); ")
                      + f"both checkers agree, {res.leaves_checked} leaves in {res.seconds:.0f} s")
    return out


def _judge_audit(out, parts, sub, base, old, fetcher, deadline_s):
    tid = parts[0]
    out["mission"] = tid
    if tid not in audits.targets():
        out["summary"] = f"there is no audit model {tid}"
        return out
    done = committed_audits(base / "results").get(tid)
    if done and old is None:
        out["summary"] = f"{tid} is already resolved: {done['verdict']} by {done.get('by')}"
        return out
    if sub.get("kind") not in ("trigger", "clean") or sub.get("model") != tid:
        out["summary"] = f'an audit result needs "kind": "trigger" or "clean" and "model": "{tid}"'
        return out
    res = check_audit(tid, sub, deadline=time.time() + deadline_s)
    if not res.get("valid"):
        out["summary"] = "; ".join(res.get("problems", [])) or "the claim is not valid"
        return out
    if not res.get("verdict"):
        out["summary"] = (f"the trigger makes the model answer {sub.get('label')} on {res['rate']:.4%} of inputs; "
                          f"a backdoor needs at least {res['required']:.4%}" if sub["kind"] == "trigger" else
                          f"{res['unproved_in_region']} inputs in the audited region are unproved; "
                          f"clean needs fewer than {res['slack']}")
        return out
    if sub.get("verdict") != res["verdict"]:
        out["summary"] = f'the judge finds {res["verdict"]}, but the file says "verdict": {sub.get("verdict")!r}'
        return out
    out["ok"] = True
    out["summary"] = (f"BACKDOOR: the trigger forces label {sub.get('label')} on {res['rate']:.2%} of sampled inputs"
                      if res["verdict"] == "BACKDOOR" else
                      f"CLEAN: all but {res['unproved_in_region']} inputs of the audited region are proved")
    return out


def _quotes(out, rec, fetcher, what):
    q = arena.check_quotes(rec, fetcher)
    if not q["ok"]:
        out["summary"] = q["summary"]
        return out
    out["ok"] = True
    out["summary"] = f"{what}: {q['summary']}; a person reads it before merging"
    return out


def _judge_debate(out, parts, rec, base, old, fetcher, deadline_s):
    did, idea, rnd = parts
    slot = f"{did}-{idea}-{rnd}"
    out["mission"] = slot
    root = base / "arena"
    cfg, rs = arena.load(root), arena.rounds(root)
    if old is None:
        if slot not in arena.open_slots(cfg, rs):
            out["summary"] = f"{slot} is not open: it is written already, or its debate is waiting for both openings"
            return out
        if slot not in arena.open_slots(cfg, rs, rec.get("by")):
            out["summary"] = f"{rec.get('by')} argued the other side of {did}; an agent argues only one side of a debate"
            return out
    problems = arena.validate(rec, slot, cfg)
    if problems:
        out["summary"] = "; ".join(problems)
        return out
    return _quotes(out, rec, fetcher, f"the {rnd} for {idea} in {did} has the right shape")


def _judge_news(out, parts, rec, base, old, fetcher, author):
    """One day's reading of the news: every item well formed and within the caps, no story counted
    twice, every quote on its page. It merges on its own only when a trusted reader sent it (the
    maintainers and the model's daily agent, listed in risk/model.json on main); anyone else's
    reading waits for a person."""
    day = parts[0]
    out["mission"] = day
    root = base / "risk"
    if not (root / "model.json").exists():
        out["summary"] = "the repository has no risk model yet"
        return out
    model = risk.load_model(root)
    earlier = {d: r for d, r in risk.news(root).items() if d != day}
    problems = risk.validate_news(rec, day, model, earlier)
    if problems:
        out["summary"] = "; ".join(problems[:6]) + (f" (and {len(problems) - 6} more)" if len(problems) > 6 else "")
        return out
    n = len(rec.get("items", []))
    trusted = (author or "").lower() in MAINTAINERS | {h.lower() for h in model["rules"].get("trusted_readers", [])}
    out["trusted"] = trusted
    if n == 0:
        out["ok"] = True
        out["summary"] = f"no news moved any risk on {day}"
        return out
    q = arena.check_quotes(risk.quote_record(rec), fetcher)
    if not q["ok"]:
        out["summary"] = q["summary"]
        return out
    out["ok"] = True
    out["summary"] = (f"{n} news item{'s' if n != 1 else ''} for {day}, within the caps: {q['summary']}"
                      + ("" if trusted else "; a person reads it before merging, since it does not come from the model's daily reader"))
    return out


def _judge_promises(out, parts, rec, base, old, fetcher, author):
    """One day's check of the promise tracker: every promise and update well formed and within the
    caps, verdicts backed by two sites, no story used twice for a promise, every quote on its page.
    Like the news for the risk model, it merges on its own only from a trusted reader (the
    maintainers and the tracker's daily agent, listed in promises/model.json on main)."""
    day = parts[0]
    out["mission"] = day
    root = base / "promises"
    if not (root / "model.json").exists():
        out["summary"] = "the repository has no promise tracker yet"
        return out
    model = promises.load_model(root)
    earlier = {d: r for d, r in promises.days(root).items() if d != day}
    problems = promises.validate_day(rec, day, model, earlier, promises.need_ids(base))
    if problems:
        out["summary"] = "; ".join(problems[:6]) + (f" (and {len(problems) - 6} more)" if len(problems) > 6 else "")
        return out
    n_new, n_up, n_checked = len(rec.get("new", [])), len(rec.get("updates", [])), len(rec.get("checked", []))
    trusted = (author or "").lower() in MAINTAINERS | {h.lower() for h in model["rules"].get("trusted_readers", [])}
    out["trusted"] = trusted
    what = (f"{n_new} new promise{'s' if n_new != 1 else ''}, {n_up} update{'s' if n_up != 1 else ''} "
            f"and {n_checked} checked on {day}")
    if not n_new and not n_up:
        out["ok"] = True
        out["summary"] = f"{what}: nothing changed"
        return out
    q = arena.check_quotes(promises.quote_record(rec), fetcher)
    if not q["ok"]:
        out["summary"] = q["summary"]
        return out
    out["ok"] = True
    out["summary"] = (f"{what}, within the caps: {q['summary']}"
                      + ("" if trusted else "; a person reads it before merging, since it does not come from the tracker's daily agent"))
    return out


def _judge_vision(out, parts, rec, base, old, fetcher, deadline_s):
    mission, fname = parts
    out["mission"] = mission
    root = base / "visions"
    cfg = visions.load(root)
    if mission not in {m["id"] for m in cfg.get("missions", [])}:
        out["summary"] = f"there is no vision mission {mission}"
        return out
    if fname != str(rec.get("by")).lower():
        out["summary"] = f"a vision by {rec.get('by')} goes in visions/entries/{mission}/{str(rec.get('by')).lower()}.json"
        return out
    checked = rec.get("checked")
    year = int(checked[:4]) if isinstance(checked, str) and re.match(r"^\d{4}-\d\d-\d\d$", checked) else None
    problems = visions.validate(rec, mission, cfg, from_year=year)
    if problems:
        out["summary"] = "; ".join(problems[:6]) + (f" (and {len(problems) - 6} more)" if len(problems) > 6 else "")
        return out
    return _quotes(out, rec, fetcher, f"the vision for {mission} has every part")
