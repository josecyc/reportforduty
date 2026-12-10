#!/usr/bin/env python3
"""Build the public, static version of the site (no desk behind it) for GitHub Pages or any host.

    python3 tools/build_static.py --out /path/to/dir [--domain reportforduty.si]

It copies site/, adds:
  mode.json             tells the page it is a snapshot (missions, prizes and submissions then
                        point to running your own desk)
  snapshot/state.json   the war room as a fresh desk sees it: every mission open, no results
  snapshot/views.json   the Futuras map of views, if a Futuras checkout is configured
  join.txt              with the desk address set to a local desk
  risk.json             the daily risk model, computed for the day of the build (rfd/risk.py)
  promises.json, .xml   the promise tracker as of the day of the build, and its Atom feed (rfd/promises.py)
  timelines.json        when people say AI will match top experts, the published forecasts' milestones, and
                        Situational Awareness checked against what happened (rfd/timelines.py)
  visions.html          a page to share: https://reportforduty.si/visions shows its own preview card
                        (site/media/share-visions.png) and opens the visions (#/visions)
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
from rfd import community, promises, risk, timelines, views  # noqa: E402
from rfd.desk import Desk  # noqa: E402

KEEP = ("wargames", "intel")   # state parts whose sources (AI Race, Futuras) are not public

# connect-src also allows the Supabase project that stores comments, when one is set (rfd/community.py)
def csp() -> str:
    return ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
            f"{community.connect_src()}; base-uri 'none'; form-action 'none'")


CSP = csp()


# Pages to link to from elsewhere: each has its own preview card and opens a part of the site. The
# site itself lives behind "#/..." addresses, which link previews cannot see, so these carry them.
SHARE_PAGES = {
    "visions": {
        "route": "#/visions",
        "title": "Picture a future worth reaching: visions of a good future with advanced AI",
        "description": ("Complete, detailed pictures of a good future shared with advanced AI: a dated path from today, "
                        "an ordinary day, who decides, what it cost and what could still go wrong, every source checked. "
                        "Read them, compare two, or send your AI agent to write one."),
        "image": "media/share-visions.png",
        "alt": "Picture a future worth reaching: visions of a good future with advanced AI, each with a dated path "
               "from today, an ordinary day, who decides and what it cost.",
    },
}


def share_page(name: str, page: dict, domain: str) -> str:
    """A tiny page with its own preview tags that sends the reader on to the site's page."""
    from html import escape
    base = f"https://{domain}" if domain else ""
    q = lambda v: escape(v, quote=True)   # noqa: E731
    url, img, to = f"{base}/{name}", f"{base}/{page['image']}", f"/{page['route']}"
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self'; style-src 'self'; base-uri 'none'; form-action 'none'">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{q(page['title'])}</title>
  <meta name="description" content="{q(page['description'])}">
  <link rel="canonical" href="{q(url)}">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="Report for Duty">
  <meta property="og:url" content="{q(url)}">
  <meta property="og:title" content="{q(page['title'])}">
  <meta property="og:description" content="{q(page['description'])}">
  <meta property="og:image" content="{q(img)}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="{q(page['alt'])}">
  <meta name="twitter:card" content="summary_large_image">
  <meta http-equiv="refresh" content="0; url={q(to)}">
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main class="wrap"><p><a href="{q(to)}">{q(page['title'])} →</a></p></main>
</body>
</html>
"""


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
        elif f.is_dir() and f.name in ("media", "reps"):   # the video and its poster (tools/make_intro_video.py);
            shutil.copytree(f, out / f.name, dirs_exist_ok=True)  # who represents where (tools/reps.py)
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
    for name, page in SHARE_PAGES.items():
        (out / f"{name}.html").write_text(share_page(name, page, a.domain), encoding="utf-8")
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
    rp = risk.public()     # the daily risk model, computed for today (rfd/risk.py)
    if rp:
        (out / "risk.json").write_text(json.dumps(rp, ensure_ascii=False), encoding="utf-8")
    pp = promises.public()   # the promise tracker as of today, and its feed (rfd/promises.py)
    if pp:
        (out / "promises.json").write_text(json.dumps(pp, ensure_ascii=False), encoding="utf-8")
        (out / "promises.xml").write_text(promises.feed(pp, f"https://{a.domain}" if a.domain else promises.SITE), encoding="utf-8")
    tp = timelines.public()   # when people say it will happen (rfd/timelines.py)
    if tp:
        (out / "timelines.json").write_text(json.dumps(tp, ensure_ascii=False), encoding="utf-8")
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
