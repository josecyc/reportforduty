#!/usr/bin/env python3
"""Rebuild a pull request's result files for the judge, without checking the pull request out.

    python3 tools/pr_files.py --repo OWNER/NAME --pr NUMBER --out DIR [--others FILE] [--report FILE]

GitHub's judge (.github/workflows/judge.yml) runs this from the main branch, never from the pull
request. It copies main's result folders into DIR, then applies the pull request's own changes to
them, one file at a time, using the bytes GitHub stores for the pull request's latest commit.
Nothing from the pull request is checked out, built or run: the judge reads these files as data.
Paths outside the result folders go in --others, for the person who reviews the pull request.
If the pull request cannot be read (too many or too large result files), the reason goes in
--report and the exit code is 1.

Reads GitHub's API with the token in GH_TOKEN (a read-only token is enough).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import urllib.parse
import urllib.request
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rfd import results  # noqa: E402

MAX_BYTES = 2_000_000      # a certificate is about 80 KB; nothing a result needs comes near this
MAX_RESULTS = 50           # result files in one pull request


def is_result_path(rel: str) -> bool:
    """Is rel a file the judge rules on (anything results.result_files would pick up)?"""
    p = PurePosixPath(rel)
    for d, pattern in results.RESULT_DIRS.items():
        top = PurePosixPath(d)
        if p.parts[:len(top.parts)] == top.parts:
            rest = PurePosixPath(*p.parts[len(top.parts):]) if len(p.parts) > len(top.parts) else None
            if rest and len(rest.parts) == len(PurePosixPath(pattern).parts) and rest.match(pattern):
                return True
    return False


def _safe(out: Path, rel: str) -> Path:
    p = PurePosixPath(rel)
    if p.is_absolute() or ".." in p.parts or not p.parts:
        raise ValueError(f"refused path {rel!r}")
    return out.joinpath(*p.parts)


def apply(base: Path, out: Path, files: list[dict], download) -> list[str]:
    """Make out = base's result folders with the pull request's changes. Returns the other paths it changes.

    files: GitHub's list of the pull request's changed files ({filename, status, previous_filename}).
    download(rel) -> bytes: the file as of the pull request's latest commit."""
    for d in results.RESULT_DIRS:
        if (base / d).is_dir():
            shutil.copytree(base / d, out / d, dirs_exist_ok=True)
    others: list[str] = []
    n = sum(is_result_path(f["filename"]) for f in files)
    if n > MAX_RESULTS:
        raise ValueError(f"this pull request changes {n} result files; send at most {MAX_RESULTS} in one")
    for f in files:
        rel, status = f["filename"], f["status"]
        prev = f.get("previous_filename") if status == "renamed" else None
        if prev:
            if is_result_path(prev):
                _safe(out, prev).unlink(missing_ok=True)
            else:
                others.append(prev)
        if not is_result_path(rel):
            others.append(rel)
            continue
        target = _safe(out, rel)
        if status == "removed":
            target.unlink(missing_ok=True)
            continue
        data = download(rel)
        if len(data) > MAX_BYTES:
            raise ValueError(f"{rel} is {len(data):,} bytes; a result file may be at most {MAX_BYTES:,}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return sorted(set(others))


def _get(url: str, token: str | None, raw: bool = False) -> bytes:
    headers = {"Accept": "application/vnd.github.raw" if raw else "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "reportforduty-judge"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
        return r.read(MAX_BYTES + 1)


def from_github(repo: str, pr: int, token: str | None):
    api = "https://api.github.com"
    info = json.loads(_get(f"{api}/repos/{repo}/pulls/{pr}", token))
    head_repo = (info.get("head") or {}).get("repo")
    if not head_repo:
        raise ValueError("the pull request's branch is gone (its fork was deleted)")
    sha, src = info["head"]["sha"], head_repo["full_name"]
    files: list[dict] = []
    for page in range(1, 31):   # GitHub lists at most 3,000 files
        batch = json.loads(_get(f"{api}/repos/{repo}/pulls/{pr}/files?per_page=100&page={page}", token))
        files += batch
        if len(batch) < 100:
            break

    def download(rel: str) -> bytes:
        return _get(f"{api}/repos/{src}/contents/{urllib.parse.quote(rel)}?ref={sha}", token, raw=True)
    return files, download, sha


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--pr", required=True, type=int)
    ap.add_argument("--out", required=True)
    ap.add_argument("--others", help="write the paths outside the result folders here, one per line")
    ap.add_argument("--report", help="if the pull request cannot be read, write why here (Markdown)")
    ap.add_argument("--head-sha", help="write the commit that was read here: an automatic merge merges exactly that one")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    try:
        files, download, sha = from_github(a.repo, a.pr, os.environ.get("GH_TOKEN"))
        others = apply(ROOT, out, files, download)
    except Exception as exc:   # the judge reports any failure to read as a failed check
        msg = f"## Judge\n\n❌ The judge could not read this pull request: {exc}\n"
        print(msg)
        if a.report:
            Path(a.report).write_text(msg, encoding="utf-8")
        return 1
    if a.others:
        Path(a.others).write_text("".join(p + "\n" for p in others), encoding="utf-8")
    if a.head_sha:
        Path(a.head_sha).write_text(sha + "\n", encoding="utf-8")
    print(f"{len(files)} changed files; {len(others)} outside the result folders")
    return 0


if __name__ == "__main__":
    sys.exit(main())
