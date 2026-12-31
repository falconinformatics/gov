"""Rebuild the reference data shipped in src/gov/data.

    python tools/build_data.py            # everything
    python tools/build_data.py places map # only some parts

Sources: GeoNames (places, CC BY 4.0), Natural Earth (map, public domain),
dataportals.org (portal directory) and each statistics agency's own indicator list.
"""

import csv
import gzip
import io
import json
import math
import re
import sys
import unicodedata
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "src" / "gov" / "data"
sys.path.insert(0, str(ROOT / "src"))

from gov.categories import classify  # noqa: E402
from gov.sources.indicators import WELL_KNOWN  # noqa: E402

CONTINENTS = {"AF": "Africa", "AN": "Antarctica", "AS": "Asia", "EU": "Europe",
              "NA": "North America", "OC": "Oceania", "SA": "South America"}


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "gov-python", "Accept": "*/*"})
    with urllib.request.urlopen(request, timeout=50) as response:
        return response.read()


def save(name, value):
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    path = DATA / name
    path.write_bytes(gzip.compress(raw, 9, mtime=0) if name.endswith(".gz") else raw)
    print(f"{name}: {path.stat().st_size // 1024} KB", flush=True)


# ------------------------------------------------------------------ places

SOUTH_ASIA = {"IN", "PK", "BD", "NP", "LK", "BT", "AF", "IR"}


def everyday(name, iso2):
    """GeoNames writes "Nizāmābād"; portals and people write "Nizamabad"."""
    marks = "\u0304\u0323\u0331" if iso2 in SOUTH_ASIA else "\u0304" if iso2 not in ("LV", "NZ", "LT") else ""
    decomposed = "".join(ch for ch in unicodedata.normalize("NFD", name) if ch not in marks)
    return unicodedata.normalize("NFC", decomposed).replace("\u2018", "").replace("\u2019", "'")


def places():
    countries = []
    for line in get("https://download.geonames.org/export/dump/countryInfo.txt").decode("utf-8").splitlines():
        cells = line.split("\t")
        if line.startswith("#") or len(cells) < 17 or cells[0] in ("AN", "CS"):  # dissolved countries
            continue
        countries.append({"iso2": cells[0], "iso3": cells[1], "m49": int(cells[2]), "name": cells[4],
                          "capital": cells[5], "population": int(cells[7] or 0), "continent": CONTINENTS[cells[8]]})
    states = {}
    for line in get("https://download.geonames.org/export/dump/admin1CodesASCII.txt").decode("utf-8").splitlines():
        code, name = line.split("\t")[:2]
        iso2, admin = code.split(".", 1)
        states.setdefault(iso2, {})[admin] = everyday(name, iso2)
    archive = zipfile.ZipFile(io.BytesIO(get("https://download.geonames.org/export/dump/cities15000.zip")))
    cities = {}
    for line in archive.read("cities15000.txt").decode("utf-8").splitlines():
        c = line.split("\t")
        if c[7] == "PPLX":  # a district of a city, not a city
            continue
        cities.setdefault(c[8], []).append((int(c[14] or 0), everyday(c[1], c[8]), c[10], round(float(c[4]), 2), round(float(c[5]), 2)))
        if c[7] == "PPLC":
            for country in countries:
                if country["iso2"] == c[8]:
                    country["lat"], country["lon"] = round(float(c[4]), 2), round(float(c[5]), 2)
    regions = {}
    for country in countries:
        iso2 = country["iso2"]
        found = sorted(cities.get(iso2, []), reverse=True)
        regions[iso2] = {"states": states.get(iso2, {}), "cities": [[name, admin, lat, lon] for _, name, admin, lat, lon in found]}
    save("countries.json", sorted(countries, key=lambda c: c["name"]))
    save("regions.json.gz", regions)


# --------------------------------------------------------------------- map

def equal_earth(lon, lat, width=1000.0):
    a1, a2, a3, a4 = 1.340264, -0.081106, 0.000893, 0.003796
    theta = math.asin(math.sqrt(3) / 2 * math.sin(math.radians(lat)))
    t2, t6 = theta ** 2, theta ** 6
    x = 2 * math.sqrt(3) * math.radians(lon) * math.cos(theta) / (3 * (9 * a4 * t6 * t2 + 7 * a3 * t6 + 3 * a2 * t2 + a1))
    y = theta * (a4 * t6 * t2 + a3 * t6 + a2 * t2 + a1)
    scale = width / (2 * 2.7066)
    return (x + 2.7066) * scale, (1.3173 - y) * scale


def world_map():
    url = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_0_countries.geojson"
    shapes = {}
    for feature in json.loads(get(url))["features"]:
        props = feature["properties"]
        code = props.get("ISO_A3_EH")
        if code in (None, "-99"):
            code = {"Kosovo": "XKX"}.get(props["NAME"])
        if not code or code == "ATA":
            continue
        geometry = feature["geometry"]
        polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
        rings = [r for polygon in polygons for r in map(simplify, polygon) if r]
        xs = [x for r in rings for x, _ in r] or [0]
        ys = [y for r in rings for _, y in r] or [0]
        path = "".join("M" + "L".join(f"{x:g} {y:g}" for x, y in r) + "Z" for r in rings)
        old = shapes.get(code)
        size = max(max(xs) - min(xs), max(ys) - min(ys))
        shapes[code] = [path + (old[0] if old else ""), round(max(size, old[1] if old else 0), 1)]
    dots = {}
    for country in json.loads((DATA / "countries.json").read_text("utf-8")):
        if shapes.get(country["iso3"], ["", 0])[1] < 4 and "lat" in country:
            dots[country["iso3"]] = [round(v, 1) for v in equal_earth(country["lon"], country["lat"])]
    save("world.json", {"width": 1000, "height": 487, "paths": {k: v[0] for k, v in sorted(shapes.items()) if v[0]}, "dots": dots})


def simplify(ring, tolerance=0.75):
    points = [equal_earth(lon, lat) for lon, lat in ring]
    kept = [points[0]]
    for point in points[1:]:
        if math.dist(point, kept[-1]) >= tolerance:
            kept.append(point)
    out = []
    for x, y in ((round(x, 1), round(y, 1)) for x, y in kept):
        if not out or out[-1] != (x, y):
            out.append((x, y))
    area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(out, out[1:] + out[:1]))) / 2
    return out if len(out) > 3 and area > 0.3 else None


# ---------------------------------------------------------------- indicators
# Every entry is [code, title, category, note]; the most useful come first.

WB_TOPICS = {1: "agriculture", 2: "work", 3: "economy", 4: "education", 5: "energy", 6: "environment", 7: "finance",
             8: "health", 9: "transport", 10: "work", 11: "work", 12: "economy", 13: "government", 14: "technology",
             15: "population", 16: "population", 17: "population", 19: "environment", 20: "finance", 21: "economy"}
WB_SKIP = {"57", "73", "11", "19"}  # archives, internal and superseded databases
WB_FIRST = ["2", "16", "12", "14", "3", "40", "75", "28", "27", "15"]


def clean(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()


def subject(title, topic):
    """What the title says, or the agency's own topic when the title does not say."""
    found = classify(title)
    return found if found != "other" else topic


def worldbank():
    url = "https://api.worldbank.org/v2/indicator?format=json&per_page=5000&page={}"
    with ThreadPoolExecutor(6) as pool:
        pages = list(pool.map(lambda n: json.loads(get(url.format(n)))[1], range(1, 7)))
    entries = []
    for item in (i for page in pages for i in page or []):
        source = item["source"]["id"]
        if source in WB_SKIP or not item["name"].strip():
            continue
        topics = [int(t["id"]) for t in item["topics"] if t.get("id")]
        category = subject(item["name"], next((WB_TOPICS[t] for t in topics if t in WB_TOPICS), "other"))
        order = WB_FIRST.index(source) if source in WB_FIRST else 99
        entries.append((order, [item["id"], clean(item["name"]), category, item["source"]["value"].strip()]))
    return [entry for _, entry in sorted(entries, key=lambda pair: pair[0])]


def who():
    items = json.loads(get("https://ghoapi.azureedge.net/api/Indicator"))["value"]
    return [[i["IndicatorCode"], clean(i["IndicatorName"]), "health", ""] for i in items if clean(i["IndicatorName"])]


def imf():
    items = json.loads(get("https://www.imf.org/external/datamapper/api/v1/indicators"))["indicators"]
    out = []
    for code, item in items.items():
        if code and item.get("label"):
            title = clean(item["label"])
            out.append([code, f"{title} ({clean(item['unit'])})" if item.get("unit") else title, subject(title, "economy"), clean(item.get("dataset"))])
    return out


SDG_GOALS = {1: "work", 2: "agriculture", 3: "health", 4: "education", 5: "population", 6: "environment", 7: "energy",
             8: "work", 9: "technology", 10: "work", 11: "population", 12: "environment", 13: "environment",
             14: "environment", 15: "environment", 16: "safety", 17: "finance"}


def unsdg():
    items = json.loads(get("https://unstats.un.org/SDGAPI/v1/sdg/Series/List?allreleases=false"))
    return [[i["code"], clean(i["description"]), subject(clean(i["description"]), SDG_GOALS.get(int(i["goal"][0]), "other")),
             f"SDG {', '.join(sorted(set(i['indicator'])))}"] for i in items]


def unesco():
    items = json.loads(get("https://api.uis.unesco.org/api/public/definitions/indicators"))
    themes = {"EDUCATION": "education", "SCIENCE_TECHNOLOGY_INNOVATION": "technology", "DEMOGRAPHIC_SOCIOECONOMIC": "population"}
    return [[i["indicatorCode"], clean(i["name"]), themes[i["theme"]] if i["theme"] == "EDUCATION" else subject(clean(i["name"]), themes.get(i["theme"], "other")), i["theme"].replace("_", " ").title()]
            for i in items]


def ilo():
    rows = csv.DictReader(io.StringIO(get("https://rplumber.ilo.org/metadata/toc/indicator/?lang=en&format=.csv").decode("utf-8")))
    out = []
    for row in rows:
        period = {"A": "yearly", "Q": "quarterly", "M": "monthly"}.get(row["freq"], "")
        out.append([row["id"], f"{clean(row['indicator.label'])}, {period}", "work", clean(row["subject.label"])])
    return sorted(out, key=lambda e: not e[0].endswith("_A"))


def eurostat():
    text = get("https://ec.europa.eu/eurostat/api/dissemination/catalogue/toc/txt?lang=en").decode("utf-8-sig")
    out, seen = [], set()
    for row in csv.reader(io.StringIO(text), delimiter="\t"):
        if len(row) > 2 and row[2] == "dataset" and row[1] not in seen:
            seen.add(row[1])
            title = clean(row[0])
            out.append([row[1], title, classify(title), ""])
    return out


INDEXES = {"worldbank": worldbank, "who": who, "imf": imf, "unsdg": unsdg, "unesco": unesco, "ilo": ilo, "eurostat": eurostat}


def indicators():
    with ThreadPoolExecutor(len(INDEXES)) as pool:
        jobs = {key: pool.submit(build) for key, build in INDEXES.items()}
    index = {key: job.result() for key, job in jobs.items()}
    for key, entries in index.items():
        known = WELL_KNOWN.get(key, {})
        rank = {code: i for i, code in enumerate(known)}
        entries.sort(key=lambda e: rank.get(e[0], len(rank)))
        for entry in entries:
            entry[2] = known.get(entry[0], entry[2])
        print(f"  {key}: {len(entries)}")
    save("indicators.json.gz", index)


# ------------------------------------------------------------------ portals

def directory():
    items = json.loads(get("https://dataportals.org/api/data.json")).values()
    out = [{"title": clean(i["title"]), "url": i["url"], "country": (i.get("country") or "").upper(), "place": clean(i.get("place"))}
           for i in items if i.get("status") == "active" and i.get("url", "").startswith("http")]
    save("directory.json.gz", sorted(out, key=lambda i: (i["country"], i["title"])))


PARTS = {"places": places, "map": world_map, "indicators": indicators, "directory": directory}

if __name__ == "__main__":
    for part in sys.argv[1:] or PARTS:
        PARTS[part]()
