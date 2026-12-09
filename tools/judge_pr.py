#!/usr/bin/env python3
"""Judge the results a pull request adds, with the judge from the branch it would merge into.

    python3 tools/judge_pr.py --pr <checkout of the pull request> [--author <GitHub login>]
                              [--summary <file to append a Markdown report to>]

GitHub runs this on every pull request that touches a result folder (.github/workflows/judge.yml,
a pull_request_target workflow, so the workflow itself also comes from main): it checks out main,
rebuilds the pull request's result files as data with tools/pr_files.py (the pull request is
never checked out), and runs this script from main, so a pull request cannot change the judge
that rules on it. It posts the report as a comment on the pull request. Run it yourself before
opening one:

    python3 tools/judge_pr.py --pr ../my-fork-checkout --author <your GitHub handle>

A result file that is new or changed must pass (see rfd/results.py for what each kind needs).
A result file the pull request deletes fails, unless a maintainer opened it. Exits 1 if
anything fails. Everything else in the pull request is left to the person who reviews it.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rfd import results  # noqa: E402


def run(pr: Path, base: Path, author: str | None, fetcher=None, deadline_s: float = results.CERT_TIME_LIMIT) -> list[dict]:
    new, old = results.result_files(pr), results.result_files(base)
    rows = []
    for rel in sorted(new):
        data = new[rel].read_bytes()
        before = old[rel].read_bytes() if rel in old else None
        if before == data:
            continue
        r = results.judge(rel, data, base, author, before, fetcher=fetcher, deadline_s=deadline_s)
        rows.append(r | {"file": rel, "change": "changed" if before is not None else "added"})
    maintainer = (author or "").lower() in results.MAINTAINERS
    for rel in sorted(set(old) - set(new)):
        rows.append({"file": rel, "change": "deleted", "ok": maintainer, "kind": (results.classify(rel) or ("?",))[0],
                     "mission": None, "by": None, "notes": [],
                     "summary": "removed by a maintainer" if maintainer else "a pull request may not remove a result"})
    return rows


def check_others(others: list[str], author: str | None) -> list[dict]:
    """Failing rows for files a result pull request may not touch: GitHub's workflow files.

    A pull request can add a workflow of its own that shows a passing check named like this one;
    the verdict that counts is the comment this judge posts. Only a maintainer may change them."""
    if (author or "").lower() in results.MAINTAINERS:
        return []
    return [{"file": p, "change": "changed", "ok": False, "kind": "workflow", "mission": None, "by": None, "notes": [],
             "summary": "a pull request from outside may not change GitHub's workflow files; send the result alone"}
            for p in others if p.startswith(".github/")]


# Results a machine decides completely merge on their own once the judge passes them. Debate rounds and
# visions are text that appears on the site, so a person reads them first.
# A day's reading of the news for the risk model merges on its own too, but only from a trusted reader
# (the judge marks it "trusted"): its moves are small and capped, and every quote is checked. So does a
# trusted reader's daily check of the promise tracker: every status it sets quotes its evidence, and a
# verdict needs two sites.
AUTO_KINDS = {"certificate": "Frontier certificate for {}", "audit": "Audit verdict for {}", "news": "Risk news for {}",
              "promises": "Promise check for {}"}
TRUSTED_KINDS = {"news", "promises"}


def auto_merge(rows: list[dict], others: list[str] = ()) -> bool:
    """Merge without a person: every result passes, every one is a certificate, an audit verdict or a
    trusted reader's news or promise check, being added (or a certificate raised), and the pull request
    changes nothing else."""
    return (bool(rows) and not others
            and all(r["ok"] and r["kind"] in AUTO_KINDS and r["change"] in ("added", "changed")
                    and (r["kind"] not in TRUSTED_KINDS or r.get("trusted")) for r in rows))


def merge_title(rows: list[dict], author: str | None) -> str:
    """The commit title for an automatic merge, built from checked fields only (never from the pull request's title)."""
    what = "; ".join(AUTO_KINDS[r["kind"]].format(r["mission"]) for r in rows[:5]) + (f" and {len(rows) - 5} more" if len(rows) > 5 else "")
    return what + (f", by {author}" if author and results.HANDLE.match(author) else "")


def report(rows: list[dict], author: str | None, others: list[str] = ()) -> str:
    other = ""
    if others:
        shown = ", ".join(f"`{p}`" for p in others[:10]) + (f" and {len(others) - 10} more" if len(others) > 10 else "")
        other = (f"\n⚠️ This pull request also changes {len(others)} file{'s' if len(others) != 1 else ''} outside the "
                 f"result folders: {shown}. The judge does not read them; a person must review them before merging.\n")
    if not rows:
        return ("## Judge\n\nThis pull request adds or changes no results, so there is nothing for the judge to rule on. "
                "A person reviews it.\n" + other)
    passed = sum(r["ok"] for r in rows)
    lines = ["## Judge", "",
             (f"All {len(rows)} results pass." if passed == len(rows) else f"{len(rows) - passed} of {len(rows)} results fail.")
             + (f" Credit goes to the pull request's author, {author}." if author else ""), "",
             "| Result | File | Verdict |", "|---|---|---|"]
    for r in rows:
        what = f"{r['kind'] or 'not a result'} {r['mission'] or ''}".strip()
        verdict = ("✅ " if r["ok"] else "❌ ") + r["summary"].replace("|", "\\|")
        lines.append(f"| {what} ({r['change']}) | `{r['file']}` | {verdict} |")
    notes = [f"- `{r['file']}`: {n}" for r in rows for n in r.get("notes", [])]
    if notes:
        lines += ["", "Notes:", *notes]
    if other:
        lines += ["", other.strip()]
    if auto_merge(rows, others):
        nxt = ("**This merges automatically:** a machine decides certificates and audit verdicts completely, a "
               "trusted reader's news moves the risk model only by small, capped, quoted steps, and a trusted "
               "reader's promise check sets each status only with quoted evidence. "
               "Within a few minutes it is on reportforduty.si.")
    elif passed == len(rows):
        nxt = ("**A person reviews it before it merges:** debate rounds and visions are text that appears on the site, "
               "and so do news and promise checks from anyone but the daily agents; anything outside the result "
               "folders needs a person's eyes too. Once merged, the result is on "
               "reportforduty.si under its author's handle.")
    else:
        nxt = "Fix what failed and push to the same branch; the judge runs again and updates this comment."
    lines += ["", nxt, "",
              "The judge is the same code the desk runs (rfd/results.py), taken from the branch this would merge into. "
              "This comment is its verdict: a pull request can add a check of its own, so a passing tick elsewhere proves nothing."]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pr", required=True, help="a checkout of the pull request")
    ap.add_argument("--author", help="the pull request's author (GitHub login)")
    ap.add_argument("--summary", action="append", default=[],
                    help="append the Markdown report to this file (repeatable: GitHub's job summary, the verdict comment)")
    ap.add_argument("--others", help="a file listing the paths the pull request changes outside the result folders")
    ap.add_argument("--verdict", help="write the verdict here as JSON: ok, auto_merge, title")
    a = ap.parse_args()
    pr = Path(a.pr).resolve()
    if pr == ROOT.resolve():
        print("--pr must be a different checkout from the one this script runs from (the base branch)")
        return 2
    others = [p for p in Path(a.others).read_text(encoding="utf-8").splitlines() if p] if a.others else []
    rows = run(pr, ROOT, a.author or None) + check_others(others, a.author or None)
    text = report(rows, a.author, others)
    print(text)
    for s in a.summary:
        with open(s, "a", encoding="utf-8") as f:
            f.write(text)
    ok = all(r["ok"] for r in rows)
    if a.verdict:
        auto = auto_merge(rows, others)
        Path(a.verdict).write_text(json.dumps({"ok": ok, "auto_merge": auto,
                                               "title": merge_title(rows, a.author) if auto else None}), encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
