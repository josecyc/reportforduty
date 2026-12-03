"""Where the comments under each page live (site/community.json), for the pages' security policy.

The site talks to one outside service: the Supabase project that stores comments. Its origin is
added to the Content-Security-Policy's connect-src (tools/build_static.py, rfd/desk.py), and nothing
else is.
"""
from __future__ import annotations

import json
import re
from urllib.parse import urlparse

from .registry import ROOT

SITE = ROOT / "site"
SUPABASE = re.compile(r"^https://[a-z0-9-]+\.supabase\.co$")


def comments_origin(site=None) -> str | None:
    """The Supabase origin comments are stored at, or None when comments are off."""
    try:
        cfg = json.loads(((site or SITE) / "community.json").read_text(encoding="utf-8")).get("comments") or {}
    except (OSError, ValueError):
        return None
    url = (cfg.get("url") or "").rstrip("/")
    if not url or not cfg.get("anon_key"):
        return None
    origin = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    if not SUPABASE.match(origin):
        raise ValueError(f"comments.url must be a Supabase project address (https://<project>.supabase.co), not {url}")
    return origin


def connect_src(site=None) -> str:
    origin = comments_origin(site)
    return "connect-src 'self'" + (f" {origin}" if origin else "")
