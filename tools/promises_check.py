#!/usr/bin/env python3
"""Check one day's check of the promise tracker, as the judge on GitHub will.

    python3 tools/promises_check.py promises/log/2026-12-09.json [--author <GitHub handle>]

Runs every check in rfd/promises.py (shape, caps, ids, verdicts backed by two sites, no story used
twice for a promise) and fetches every source to find its quote. Exits 1 if anything fails.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rfd import arena, promises, results  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--author", help="who will open the pull request (default: the file's \"by\")")
    a = ap.parse_args()
    path = Path(a.file).resolve()
    try:
        rel = path.relative_to(ROOT).as_posix()
    except ValueError:
        print(f"{a.file} must be inside the repository, under promises/log/")
        return 2
    data = path.read_bytes()
    try:
        rec = json.loads(data)
        author = a.author or rec.get("by")
    except ValueError:
        rec, author = None, a.author
    r = results.judge(rel, data, ROOT, author, old=None)
    print(("PASS: " if r["ok"] else "FAIL: ") + r["summary"])
    if not r["ok"] and isinstance(rec, dict) and "quote" in r["summary"]:
        # say which quote failed, by promise, so the agent knows what to fix
        for where, srcs in [(f"new {p.get('id')}", p.get("sources", [])) for p in rec.get("new", []) if isinstance(p, dict)] + \
                            [(f"update {u.get('promise')}", u.get("sources", [])) for u in rec.get("updates", []) if isinstance(u, dict)]:
            q = arena.check_quotes({"sources": [s for s in srcs if isinstance(s, dict) and "url" in s and "quote" in s]})
            if not q["ok"]:
                print(f"  {where}: {q['summary']}")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
