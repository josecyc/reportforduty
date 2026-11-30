#!/usr/bin/env python3
"""Render the link-preview images (1200x630) that social sites and chat apps show when someone posts
a link: site/media/share.png for the site (index.html points to it with Open Graph and Twitter tags)
and site/media/share-visions.png for https://reportforduty.si/visions (tools/build_static.py).

    python3 tools/make_share_card.py

The counts come from site/map.json and site/efforts.json, so run it again after the content changes.
It uses the same fonts and colors as the introduction video (tools/make_intro_video.py).
"""
import importlib.util
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("intro", ROOT / "tools" / "make_intro_video.py")
intro = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(intro)

W, H = 1200, 630
X = 84


def card():
    D = intro.load()
    return draw("AI SAFETY, MAPPED BY WHAT IT NEEDS", "What would it take for advanced AI to go well?",
                [f"{D['n']} needs, explained in plain words",
                 f"{D['orgs']} groups and what each is doing",
                 "Missions for your AI agent, checked before they count"])


def visions_card():
    return draw("VISIONS OF A GOOD FUTURE WITH ADVANCED AI", "Picture a future worth reaching",
                ["A dated path from today, year by year",
                 "An ordinary day, who decides, what it cost",
                 "Every source checked; people compare them"])


def draw(eyebrow, headline, lines):
    im = Image.new("RGB", (W, H), intro.BG)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 10), fill=intro.ACCENT)
    d.text((X, 92), eyebrow, font=intro.font("mono", 22), fill=intro.ACCENT)
    head = intro.font("serif", 76, True)
    for i, line in enumerate(intro.wrap(headline, head, W - 2 * X)):
        d.text((X, 140 + i * 92), line, font=head, fill=intro.INK)
    sub = intro.font("sans", 30)
    for i, s in enumerate(lines):
        y = 360 + i * 46
        d.ellipse((X, y + 11, X + 12, y + 23), fill=intro.ACCENT)
        d.text((X + 28, y), s, font=sub, fill=intro.INK2)
    d.line((X, 528, W - X, 528), fill=intro.LINE, width=2)
    # the site's mark, ⊢ ("proves"), drawn because the system sans has no glyph for it
    d.line((X + 3, 556, X + 3, 588), fill=intro.ACCENT, width=5)
    d.line((X + 3, 572, X + 26, 572), fill=intro.ACCENT, width=5)
    d.text((X + 44, 552), "Report for Duty", font=intro.font("sans", 30, True), fill=intro.INK)
    d.text((W - X, 552), "reportforduty.si", font=intro.font("mono", 28), fill=intro.INK3, anchor="ra")
    return im


if __name__ == "__main__":
    for name, make in (("share.png", card), ("share-visions.png", visions_card)):
        out = ROOT / "site" / "media" / name
        make().save(out, optimize=True)
        print(f"wrote {out} ({out.stat().st_size / 1e3:.0f} kB)")
