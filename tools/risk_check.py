#!/usr/bin/env python3
"""Check one day's reading of the news for the risk model, as the judge on GitHub will.

    python3 tools/risk_check.py risk/news/2026-12-03.json [--author <GitHub handle>]

Runs every check in rfd/risk.py (shape, caps, no story counted twice) and fetches every source to
find its quote. Exits 1 if anything fails.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rfd import results  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--author", help="who will open the pull request (default: the file's \"by\")")
    a = ap.parse_args()
    path = Path(a.file).resolve()
    try:
        rel = path.relative_to(ROOT).as_posix()
    except ValueError:
        print(f"{a.file} must be inside the repository, under risk/news/")
        return 2
    data = path.read_bytes()
    try:
        author = a.author or json.loads(data).get("by")
    except ValueError:
        author = a.author
    r = results.judge(rel, data, ROOT, author, old=None)
    print(("PASS: " if r["ok"] else "FAIL: ") + r["summary"])
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
