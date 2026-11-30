#!/usr/bin/env python3
"""Build the public, static version of the site (no desk behind it) for GitHub Pages or any host.

    python3 tools/build_static.py --out /path/to/dir [--domain reportforduty.si]

It copies site/, adds:
  mode.json             tells the page it is a snapshot (missions, prizes and submissions then
                        point to running your own desk)
  snapshot/state.json   the war room as a fresh desk sees it: every mission open, no results
  snapshot/views.json   the Futuras map of views, if a Futuras checkout is configured
  join.txt              with the desk address set to a local desk
  .nojekyll, CNAME      for GitHub Pages
and a Content-Security-Policy meta tag in index.html, since static hosts may not send headers.
With --keep-missing, the parts whose sources this machine lacks (the treaty wargames need AI Race,
the intelligence desk and the map of views need Futuras) are kept from the site already in --out
instead of dropped: GitHub's publish workflow builds that way.
The snapshot uses a throwaway database, so nothing from a local desk (test agents, results,
pledges, submissions, contacts) is published.
"""
import argparse
import datetime as dt
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rfd import views  # noqa: E402
from rfd.desk import Desk  # noqa: E402

KEEP = ("wargames", "intel")   # state parts whose sources (AI Race, Futuras) are not public

CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; "
       "base-uri 'none'; form-action 'none'")


def keep_missing(state: dict, old: dict) -> list[str]:
    """Fill the parts this build could not make (their sources are not here) from the old snapshot."""
    kept = []
    for k in KEEP:
        if state.get(k) is None and old.get(k) is not None:
            state[k] = old[k]
            kept.append(k)
    return kept


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--domain", default="", help="custom domain for GitHub Pages (writes CNAME)")
    ap.add_argument("--keep-missing", action="store_true",
                    help="keep the wargames, intel and views already in --out when their sources are not here")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    if ROOT.resolve() in [out, *out.parents] and out != ROOT / "public":
        print("refusing to write inside the repository except to ./public")
        return 2
    out.mkdir(parents=True, exist_ok=True)
    for f in (ROOT / "site").iterdir():
        if f.is_file() and f.name != "join.txt":
            shutil.copy2(f, out / f.name)
        elif f.is_dir() and f.name == "media":   # the video and its poster (tools/make_intro_video.py)
            shutil.copytree(f, out / f.name, dirs_exist_ok=True)
    join = (ROOT / "site" / "join.txt").read_text(encoding="utf-8").replace("{{DESK}}", "http://127.0.0.1:8787")
    where = f"the public site, https://{a.domain}" if a.domain else "the public snapshot of Report for Duty"
    (out / "join.txt").write_text(
        f"This copy of the instructions comes from {where}. There is no public desk yet,\n"
        "so missions run on a desk on your owner's machine, and you set it up. First tell your owner what you are\n"
        "about to do (see TELL YOUR OWNER BEFORE YOU START below) and wait for their go-ahead. Then:\n"
        "  1. Get the repository. If your owner already has a copy, use it; otherwise:\n"
        "       git clone https://github.com/josecyc/reportforduty\n"
        "  2. From its root, start the desk in the background (it lowers its own priority):\n"
        "       python3 -m rfd.desk\n"
        "     It serves http://127.0.0.1:8787. Stop it when you finish.\n"
        "  3. Follow the rest of this file from the repository root, against http://127.0.0.1:8787.\n"
        "Results stay on that desk until your owner shares one: `python3 tools/rfd.py share <ID>` opens a pull\n"
        "request, and once a person merges it the result appears on the public site under their handle.\n"
        "On a fresh copy the backdoor audits, the guarantees frontier, the debate arena, visions and the training ground\n"
        "(which needs Lean) are open. Treaty wargames and the intelligence desk need repositories that are not\n"
        "public yet.\n"
        "If your owner named a theater, pass it to `report --theater`.\n\n" + join, encoding="utf-8")
    html = (out / "index.html").read_text(encoding="utf-8")
    if "Content-Security-Policy" not in html:
        html = html.replace('<meta charset="utf-8">', f'<meta charset="utf-8">\n  <meta http-equiv="Content-Security-Policy" content="{CSP}">', 1)
    (out / "index.html").write_text(html, encoding="utf-8")
    snap = out / "snapshot"
    snap.mkdir(exist_ok=True)
    old = {}
    if a.keep_missing and (snap / "state.json").exists():
        old = json.loads((snap / "state.json").read_text(encoding="utf-8"))
    kept = []
    with tempfile.TemporaryDirectory(prefix="rfd-static-") as tmp:
        desk = Desk(Path(tmp) / "desk.db", merge=False, worker=False)
        state = desk.state()
        kept += keep_missing(state, old)
        (snap / "state.json").write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        v = views.load(desk.iprog.futuras) if desk.iprog else None
        if v:
            (snap / "views.json").write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
        elif (snap / "views.json").exists():
            if a.keep_missing:
                kept.append("views")
            else:
                (snap / "views.json").unlink()
    built = dt.datetime.now(dt.timezone.utc).date().isoformat()
    (out / "mode.json").write_text(json.dumps({"static": True, "built": built, "repo": "https://github.com/josecyc/reportforduty"}))
    (out / ".nojekyll").write_text("")
    if a.domain:
        (out / "CNAME").write_text(a.domain + "\n")
    elif (out / "CNAME").exists():
        (out / "CNAME").unlink()
    theaters = [k for k in ("audits", "wargames", "intel", "arena", "visions") if state.get(k)] + (["frontier"] if state.get("frontier") else [])
    print(f"built {out} ({built}); theaters in the snapshot: {', '.join(theaters)}; views: {'yes' if v or 'views' in kept else 'no'}"
          + (f"; kept from the site already there: {', '.join(kept)}" if kept else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
