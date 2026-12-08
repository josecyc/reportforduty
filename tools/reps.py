#!/usr/bin/env python3
"""Who represents a place: the data behind "Find your representatives" on the political pressure
track (site/app.js, trackFinder). Writes site/reps/:

  us.json          members of the US Congress: name, office, party, contact form or website, phone
                   (congress-legislators, public domain: https://github.com/unitedstates/congress-legislators)
  us-shapes.json   congressional districts, simplified (US Census Bureau cartographic boundary files,
                   public domain), to find the district of a location inside the page
  us-zips.json     ZIP code (ZCTA) -> the districts it touches (Census relationship file)
  uk.json          MPs: name, constituency, party, parliamentary email and phone (UK Parliament
                   Members' Names Data Platform, Open Parliament Licence)
  uk-shapes.json   Westminster constituencies, July 2024, generalised (Office for National
                   Statistics, Open Government Licence v3; contains OS data, Crown copyright)

The page downloads these from its own site and matches a location there: a visitor's location never
leaves their browser. Run weekly by .github/workflows/reps.yml; members change after elections.

    python3 tools/reps.py                 fetch everything and write site/reps/
    python3 tools/reps.py --only uk       one country
"""
import argparse
import datetime as dt
import io
import json
import struct
import unicodedata
import sys
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site" / "reps"
UA = {"User-Agent": "reportforduty-reps/1.0 (+https://reportforduty.si)"}
TOLERANCE = 0.0012   # degrees (about 100 to 130 m): vertices closer than this to the simplified line go

LEGISLATORS = "https://unitedstates.github.io/congress-legislators/legislators-current.json"
CENSUS_CB = "https://www2.census.gov/geo/tiger/GENZ{year}/shp/cb_{year}_us_cd{congress}_500k.zip"
CENSUS_ZCTA = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/cd-sld/tab20_cd{congress}20_zcta520_natl.txt"
MNIS = "https://data.parliament.uk/membersdataplatform/services/mnis/members/query/House=Commons%7CIsEligible=true/Addresses/"
ONS = ("https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
       "Westminster_Parliamentary_Constituencies_July_2024_Boundaries_UK_BGC/FeatureServer/0/query")

FIPS = {"01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE", "11": "DC",
        "12": "FL", "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN", "19": "IA", "20": "KS", "21": "KY",
        "22": "LA", "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN", "28": "MS", "29": "MO", "30": "MT",
        "31": "NE", "32": "NV", "33": "NH", "34": "NJ", "35": "NM", "36": "NY", "37": "NC", "38": "ND", "39": "OH",
        "40": "OK", "41": "OR", "42": "PA", "44": "RI", "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT",
        "50": "VT", "51": "VA", "53": "WA", "54": "WV", "55": "WI", "56": "WY", "60": "AS", "66": "GU", "69": "MP",
        "72": "PR", "78": "VI"}
STATES = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
          "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
          "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
          "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
          "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
          "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
          "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
          "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
          "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
          "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "AS": "American Samoa", "GU": "Guam",
          "MP": "Northern Mariana Islands", "PR": "Puerto Rico", "VI": "US Virgin Islands"}


def web(u) -> str:
    """An address the page may open, or nothing (the sources have the odd typo, like hhttps://)."""
    u = (u or "").strip()
    return u if u.startswith(("https://", "http://")) and " " not in u else ""


def fetch(url: str, timeout: int = 120) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def exists(url: str) -> bool:
    try:
        req = urllib.request.Request(url, headers=UA, method="HEAD")
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status == 200
    except Exception:
        return False


# ---------- geometry ----------
def simplify(ring: list, tol: float = TOLERANCE) -> list:
    """Douglas-Peucker on a closed ring of (x, y); keeps at least a triangle when the ring had one."""
    if len(ring) < 5:
        return ring
    keep = [False] * len(ring)
    keep[0] = keep[-1] = True
    stack = [(0, len(ring) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = ring[a], ring[b]
        dx, dy = x2 - x1, y2 - y1
        norm = (dx * dx + dy * dy) ** 0.5
        best, at = 0.0, -1
        for i in range(a + 1, b):
            x, y = ring[i]
            d = abs(dy * (x - x1) - dx * (y - y1)) / norm if norm else ((x - x1) ** 2 + (y - y1) ** 2) ** 0.5
            if d > best:
                best, at = d, i
        if at >= 0 and best > tol:
            keep[at] = True
            stack += [(a, at), (at, b)]
    out = [p for p, k in zip(ring, keep) if k]
    if len(out) < 4:   # a closed ring needs three distinct points: keep the farthest ones
        n = len(ring)
        out = [ring[0], ring[n // 3], ring[2 * n // 3], ring[0]]
    return out


SCALE = 10000   # coordinates are stored as integers of 1/10000 degree (about 10 m)


def pack(key: str, rings: list) -> dict:
    """A shape as the page reads it (site/app.js, decodeRing): its key, its bounding box in degrees, and
    each ring as integers [x0, y0, dx1, dy1, dx2, dy2, ...]: the first point in 1/10000 degree, then the
    step to each next point, which keeps the files small."""
    out, xs, ys = [], [], []
    for ring in rings:
        r = simplify(ring)
        q = [(round(x * SCALE), round(y * SCALE)) for x, y in r]
        q = [p for k, p in enumerate(q) if k == 0 or p != q[k - 1]]
        if len(q) < 4:
            continue
        flat = [q[0][0], q[0][1]]
        for (a, b), (c, d) in zip(q, q[1:]):
            flat += [c - a, d - b]
        out.append(flat)
        xs += [p[0] for p in q]
        ys += [p[1] for p in q]
    return {"id": key, "b": [min(xs) / SCALE, min(ys) / SCALE, max(xs) / SCALE, max(ys) / SCALE], "r": out}


def decode_ring(r: list) -> list:
    x, y, pts = r[0], r[1], [r[0] / SCALE, r[1] / SCALE]
    for i in range(2, len(r), 2):
        x += r[i]
        y += r[i + 1]
        pts += [x / SCALE, y / SCALE]
    return pts


def contains(shape: dict, x: float, y: float) -> bool:
    """Even-odd rule over every ring of the shape (outer rings, holes and islands alike)."""
    b = shape["b"]
    if not (b[0] <= x <= b[2] and b[1] <= y <= b[3]):
        return False
    inside = False
    for r in map(decode_ring, shape["r"]):
        n = len(r) // 2
        j = n - 1
        for i in range(n):
            xi, yi, xj, yj = r[2 * i], r[2 * i + 1], r[2 * j], r[2 * j + 1]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                inside = not inside
            j = i
    return inside


def locate(shapes: list, lon: float, lat: float) -> list:
    return [s["id"] for s in shapes if contains(s, lon, lat)]


# ---------- shapefiles (polygons and their attributes, read without libraries) ----------
def read_dbf(data: bytes) -> list:
    n, header_len, rec_len = struct.unpack("<IHH", data[4:12])
    fields, pos = [], 32
    while data[pos] != 0x0D:
        name = data[pos:pos + 11].split(b"\0", 1)[0].decode("ascii")
        fields.append((name, data[pos + 16]))
        pos += 32
    rows = []
    for k in range(n):
        start = header_len + k * rec_len + 1
        row, off = {}, 0
        for name, size in fields:
            row[name] = data[start + off:start + off + size].decode("utf-8", "replace").strip()
            off += size
        rows.append(row)
    return rows


def read_shp(data: bytes) -> list:
    shapes, pos = [], 100
    while pos < len(data):
        _, length = struct.unpack(">ii", data[pos:pos + 8])
        content = data[pos + 8:pos + 8 + 2 * length]
        pos += 8 + 2 * length
        kind = struct.unpack("<i", content[:4])[0]
        if kind == 0:
            shapes.append([])
            continue
        if kind not in (5, 15, 25):
            raise ValueError(f"not a polygon shapefile (type {kind})")
        nparts, npoints = struct.unpack("<ii", content[36:44])
        parts = list(struct.unpack(f"<{nparts}i", content[44:44 + 4 * nparts])) + [npoints]
        base = 44 + 4 * nparts
        pts = struct.unpack(f"<{2 * npoints}d", content[base:base + 16 * npoints])
        shapes.append([[(pts[2 * i], pts[2 * i + 1]) for i in range(parts[p], parts[p + 1])] for p in range(nparts)])
    return shapes


# ---------- United States ----------
def district_key(state: str, district) -> str:
    return f"{state}-{int(district):02d}"


def us_boundaries() -> tuple:
    year = dt.date.today().year
    for congress in (121, 120, 119):
        for y in range(year, 2023, -1):
            url = CENSUS_CB.format(year=y, congress=congress)
            if exists(url):
                return url, congress
    raise SystemExit("no Census congressional district file found")


def build_us() -> dict:
    today = dt.date.today().isoformat()
    members = []
    for p in json.loads(fetch(LEGISLATORS)):
        t = p["terms"][-1]
        if t.get("end", "9999") < today:
            continue
        name = p["name"].get("official_full") or f"{p['name']['first']} {p['name']['last']}"
        senate = t["type"] == "sen"
        state = t["state"]
        if senate:
            office = f"US Senate, {STATES.get(state, state)}"
        elif int(t.get("district") or 0) == 0:
            office = f"US House, {STATES.get(state, state)} (at large)"
        else:
            office = f"US House, {STATES.get(state, state)} district {int(t['district'])}"
        members.append({"name": name, "title": "Senator" if senate else "Representative", "office": office,
                        "chamber": "senate" if senate else "house", "state": state,
                        "district": None if senate else district_key(state, t.get("district") or 0),
                        "party": t.get("party", ""), "form": web(t.get("contact_form")), "url": web(t.get("url")),
                        "phone": t.get("phone", "")})
    members.sort(key=lambda m: (m["state"], m["chamber"] != "senate", m["district"] or "", m["name"]))

    url, congress = us_boundaries()
    z = zipfile.ZipFile(io.BytesIO(fetch(url, 300)))
    stem = url.rsplit("/", 1)[1][:-4]
    rows = read_dbf(z.read(f"{stem}.dbf"))
    polys = read_shp(z.read(f"{stem}.shp"))
    fp = f"CD{congress}FP"
    shapes = []
    for row, rings in zip(rows, polys):
        st = FIPS.get(row["STATEFP"])
        if not st or not rings or row[fp] == "ZZ":
            continue
        d = int(row[fp]) if row[fp].isdigit() and row[fp] not in ("98", "99") else 0
        shapes.append(pack(district_key(st, d), rings))
    shapes.sort(key=lambda s: s["id"])

    zips = {}
    try:
        text = fetch(CENSUS_ZCTA.format(congress=congress), 300).decode("utf-8-sig")
        lines = text.splitlines()
        head = lines[0].split("|")
        cd, zc = head.index(f"GEOID_CD{congress}_20"), head.index("GEOID_ZCTA5_20")
        for line in lines[1:]:
            f = line.split("|")
            if len(f) <= max(cd, zc) or not f[zc]:
                continue
            st = FIPS.get(f[cd][:2])
            num = f[cd][2:]
            if not st or not num.isdigit():
                continue
            key = district_key(st, 0 if num in ("98", "99") else int(num))
            zips.setdefault(f[zc], [])
            if key not in zips[f[zc]]:
                zips[f[zc]].append(key)
    except Exception as e:   # the ZIP lookup is a convenience; locations and lists still work
        print(f"ZIP codes skipped: {e}", file=sys.stderr)

    return {
        "us.json": {"country": "us", "name": "United States", "updated": dt.date.today().isoformat(),
                    "congress": congress, "states": STATES, "members": members, "districts": [sh["id"] for sh in shapes],
                    "sources": [{"text": "congress-legislators (public domain)", "url": "https://github.com/unitedstates/congress-legislators"},
                                {"text": f"US Census Bureau, {congress}th Congress districts", "url": url}],
                    "check": "https://www.house.gov/representatives/find-your-representative"},
        "us-shapes.json": {"country": "us", "updated": dt.date.today().isoformat(), "shapes": shapes},
        "us-zips.json": {"country": "us", "congress": congress, "zips": dict(sorted(zips.items()))},
    }


# ---------- United Kingdom ----------
def build_uk() -> dict:
    root = ET.fromstring(fetch(MNIS))
    members = []
    for m in root:
        seat = (m.findtext("MemberFrom") or "").strip()
        email = phone = ""
        addresses = m.find("Addresses")
        for a in (list(addresses) if addresses is not None else []):
            e = (a.findtext("Email") or "").strip()
            if e and (not email or a.findtext("Type") == "Parliamentary office"):
                email = e.split(";")[0].strip()
            ph = (a.findtext("Phone") or "").strip()
            if ph and (not phone or a.findtext("Type") == "Parliamentary office"):
                phone = ph
        members.append({"name": (m.findtext("DisplayAs") or "").strip(), "title": "MP", "office": f"MP for {seat}",
                        "constituency": seat, "party": (m.findtext("Party") or "").strip(), "email": email, "phone": phone,
                        "url": f"https://members.parliament.uk/member/{m.get('Member_Id')}/contact"})
    members.sort(key=lambda m: m["constituency"])

    shapes, offset = [], 0
    while True:
        q = (f"{ONS}?where=1%3D1&outFields=PCON24CD,PCON24NM&outSR=4326&geometryPrecision=5"
             f"&resultOffset={offset}&resultRecordCount=100&f=geojson")
        page = json.loads(fetch(q, 300))
        feats = page.get("features", [])
        for f in feats:
            g = f["geometry"]
            polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
            rings = [[tuple(p) for p in ring] for poly in polys for ring in poly]
            shapes.append(pack(f["properties"]["PCON24NM"], rings))
        offset += len(feats)
        if not feats or (not page.get("properties", {}).get("exceededTransferLimit") and len(feats) < 100):
            break
    # the two sources spell a few names differently (Glyndŵr, Glyndwr): use the members' spelling
    fold = lambda n: unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode().lower()
    seats = {fold(m["constituency"]): m["constituency"] for m in members}
    for sh in shapes:
        sh["id"] = seats.get(fold(sh["id"]), sh["id"])
    shapes.sort(key=lambda s: s["id"])
    return {
        "uk.json": {"country": "uk", "name": "United Kingdom", "updated": dt.date.today().isoformat(), "members": members,
                    "constituencies": sorted({s["id"] for s in shapes}),
                    "sources": [{"text": "UK Parliament, Members' Names Data Platform (Open Parliament Licence)", "url": "https://data.parliament.uk/membersdataplatform/"},
                                {"text": "Office for National Statistics, Westminster constituencies July 2024 (Open Government Licence v3; contains OS data © Crown copyright and database right)",
                                 "url": "https://geoportal.statistics.gov.uk/"}],
                    "check": "https://members.parliament.uk/FindYourMP"},
        "uk-shapes.json": {"country": "uk", "updated": dt.date.today().isoformat(), "shapes": shapes},
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=["us", "uk"])
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for country, build in (("us", build_us), ("uk", build_uk)):
        if a.only and a.only != country:
            continue
        for name, data in build().items():
            path = OUT / name
            old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
            if old is not None and "updated" in data:   # keep the date when nothing else changed: the weekly job commits only changes
                if {k: v for k, v in old.items() if k != "updated"} == {k: v for k, v in data.items() if k != "updated"}:
                    data["updated"] = old.get("updated", data.get("updated"))
            path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
            print(f"{name}: {path.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
