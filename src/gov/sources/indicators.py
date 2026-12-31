"""International statistics agencies.

Their indicator lists ship with gov, so searching them is instant and works offline.
Every table has the same shape - country, code, year, value, plus any breakdowns - so
charts and comparisons work the same way for all of them.
"""

import csv
import io
import re
from functools import lru_cache
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from ..errors import DataFormatError, SourceError
from ..net import DAY, get, get_json
from ..places import Country, countries, fold, get_country, read_data
from ..tables import Table, read_table, records_table
from .base import DatasetInfo, Page, Scope, Source

Entry = Tuple[str, str, str, str]  # code, title, category, note

#: The series most people mean by "population" or "inflation", with their category. They are
#: listed first and win over obscure indicators that share a word with them.
WELL_KNOWN: Dict[str, Dict[str, str]] = {
    "worldbank": {
        "SP.POP.TOTL": "population", "NY.GDP.MKTP.CD": "economy", "NY.GDP.PCAP.CD": "economy", "NY.GDP.MKTP.KD.ZG": "economy",
        "FP.CPI.TOTL.ZG": "economy", "SP.DYN.LE00.IN": "population", "SL.UEM.TOTL.ZS": "work", "SI.POV.DDAY": "work",
        "SE.ADT.LITR.ZS": "education", "SH.DYN.MORT": "health", "EN.GHG.CO2.PC.CE.AR5": "environment", "EG.ELC.ACCS.ZS": "energy",
        "IT.NET.USER.ZS": "technology", "SH.XPD.CHEX.GD.ZS": "health", "SE.XPD.TOTL.GD.ZS": "education", "AG.LND.FRST.ZS": "environment",
        "AG.YLD.CREL.KG": "agriculture", "SP.URB.TOTL.IN.ZS": "population", "EN.POP.DNST": "population", "SI.POV.GINI": "work",
        "GC.DOD.TOTL.GD.ZS": "finance", "GC.TAX.TOTL.GD.ZS": "finance", "MS.MIL.XPND.GD.ZS": "government", "VC.IHR.PSRC.P5": "safety",
        "IS.AIR.PSGR": "transport", "GB.XPD.RSDV.GD.ZS": "technology", "EG.USE.ELEC.KH.PC": "energy", "EN.ATM.PM25.MC.M3": "environment",
    },
    "who": {"WHOSIS_000001": "health", "MDG_0000000001": "health", "NCD_BMI_30A": "health", "WHS4_100": "health", "SDGPM25": "environment"},
    "imf": {"NGDP_RPCH": "economy", "PCPIPCH": "economy", "LUR": "work", "NGDPD": "economy", "GGXWDG_NGDP": "finance"},
    "unsdg": {"SI_POV_DAY1": "work", "SH_STA_MORT": "health", "EG_ACS_ELEC": "energy"},
    "unesco": {"LR.AG15T99": "education", "CR.1": "education", "ROFST.1.CP": "education"},
    "eurostat": {"demo_pjan": "population", "nama_10_gdp": "economy", "une_rt_m": "work", "prc_hicp_manr": "economy"},
}


@lru_cache(maxsize=None)
def _index() -> Dict[str, List[Entry]]:
    return read_data("indicators.json.gz")


@lru_cache(maxsize=None)
def _folded(source: str) -> List[Tuple[str, str]]:
    return [(fold(e[1]), fold(f"{e[0]} {e[3]}")) for e in _index()[source]]


@lru_cache(maxsize=None)
def _by_code(source: str) -> Dict[str, Entry]:
    return {e[0]: e for e in _index()[source]}


class IndicatorSource(Source):
    page_url = ""

    def __init__(self, key: str, name: str, about: str, url: str, licence: str, page_url: str = "") -> None:
        self.key, self.name, self.about, self.url, self.licence = key, name, about, url, licence
        self.page_url = page_url or url

    def __len__(self) -> int:
        return len(_index()[self.key])

    def covers(self, scope: Scope) -> bool:
        return not scope.local  # these agencies publish national figures

    def search(self, scope: Scope, limit: int, offset: int) -> Page:
        words = [w for w in re.split(r"[^\w.]+", fold(scope.query)) if w]
        found = []
        well_known = WELL_KNOWN.get(self.key, {})
        for position, (entry, (title, extra)) in enumerate(zip(_index()[self.key], _folded(self.key))):
            if scope.category and entry[2] != scope.category:
                continue
            score = _score(words, title, extra)
            if score is not None:
                score += 5 if words and entry[0] in well_known else 0
                found.append((-score, position, entry))
        found.sort(key=lambda item: item[:2])
        return Page(len(found), [self._describe(entry) for _, _, entry in found[offset:offset + limit]])

    def info(self, code: str) -> DatasetInfo:
        entry = _by_code(self.key).get(code)
        if entry is None:
            raise DataFormatError(f"{self.name} has no dataset called {code!r}.")
        return self._describe(entry)

    def table(self, code: str, countries: Sequence[Country], file: Optional[int]) -> Table:
        info = self.info(code)
        table = self.fetch(code, countries)
        if not table.rows:
            where = ", ".join(c.name for c in countries[:4]) or "any country"
            raise DataFormatError(f"{self.name} has no figures for {info.title!r} in {where}.")
        return table

    def fetch(self, code: str, countries: Sequence[Country]) -> Table:
        raise NotImplementedError

    def _describe(self, entry: Entry) -> DatasetInfo:
        code, title, category, note = entry
        return DatasetInfo(id=self.make_id(code), title=title, source=self.key, description=note, publisher=self.name,
                           category=category, licence=self.licence, url=self.page_url.format(code=code), worldwide=True)


def _score(words: Sequence[str], title: str, extra: str) -> Optional[float]:
    """None if a word is missing; higher for whole words, early words and short titles."""
    if not words:
        return 0.0
    score = 0.0
    for word in words:
        at = title.find(word)
        if at < 0:
            if word not in extra:
                return None
            continue
        whole = re.search(rf"\b{re.escape(word)}\b", title)
        score += (3 if whole else 1) + (1 if at == 0 else 0)
    return score + 3.0 / (1 + len(title) / 40)


def _tidy(records: List[Dict[str, Any]]) -> Table:
    if not records:
        return Table(["country", "code", "year", "value"], [], 0)
    # A breakdown that never changes ("Both sexes" on every row) is noise.
    keep = [k for k in records[0] if k in ("country", "code", "year", "value") or len({r[k] for r in records}) > 1]
    records.sort(key=lambda r: (r["country"] or "", str(r["year"])))
    return records_table([{k: r[k] for k in keep} for r in records])


def _name(iso3: str, fallback: str = "") -> str:
    known = _names().get(iso3)
    return known or fallback or iso3


@lru_cache(maxsize=None)
def _names() -> Dict[str, str]:
    return {c.iso3: c.name for c in countries()}


def _year(text: str) -> Any:
    return int(text) if re.fullmatch(r"\d{4}", text) else text


class WorldBank(IndicatorSource):
    def fetch(self, code: str, countries: Sequence[Country]) -> Table:
        wanted = {c.iso3 for c in countries}
        if not wanted:
            return self._read(code, "all", 45, set(_names()))
        try:
            return self._read(code, ";".join(sorted(wanted)), 12, wanted)
        except SourceError:  # requests for a few countries sometimes fail while the one for all of them works
            return self._read(code, "all", 45, wanted)

    @staticmethod
    def _read(code: str, where: str, timeout: float, wanted: Set[str]) -> Table:
        url = f"https://api.worldbank.org/v2/country/{where}/indicator/{code}"
        records: List[Dict[str, Any]] = []
        page = pages = 1
        while page <= pages:
            answer = get_json(url, {"format": "json", "per_page": 20000, "page": page}, timeout=timeout, cache=DAY)
            if len(answer) < 2:  # {"message": ...}: unknown to the API, or withdrawn
                break
            pages = answer[0]["pages"]
            for item in answer[1] or []:
                iso3 = item["countryiso3code"]
                if item["value"] is not None and iso3 in wanted:  # leaves out groups such as "Euro area"
                    records.append({"country": _name(iso3), "code": iso3, "year": _year(item["date"]), "value": item["value"]})
            page += 1
        return _tidy(records)


class Who(IndicatorSource):
    def fetch(self, code: str, countries: Sequence[Country]) -> Table:
        where = "SpatialDimType eq 'COUNTRY'"
        if countries:
            where += " and (" + " or ".join(f"SpatialDim eq '{c.iso3}'" for c in countries) + ")"
        answer = get_json(f"https://ghoapi.azureedge.net/api/{code}", {"$filter": where}, timeout=45, cache=DAY)
        records = []
        for item in answer["value"]:
            number = item["NumericValue"]
            record = {"country": _name(item["SpatialDim"]), "code": item["SpatialDim"], "year": item["TimeDim"],
                      "value": item["Value"] if number is None else number, "low": item["Low"], "high": item["High"]}
            for n in "123":
                kind = item.get(f"Dim{n}Type")
                record[f"group_{n}"] = (item.get(f"Dim{n}") or "").replace(f"{kind}_", "") or None
            records.append(record)
        return _tidy(records)


class Imf(IndicatorSource):
    def fetch(self, code: str, countries: Sequence[Country]) -> Table:
        answer = get_json(f"https://www.imf.org/external/datamapper/api/v1/{code}", timeout=45, cache=DAY)
        wanted = {c.iso3 for c in countries}
        records = [{"country": _name(iso3), "code": iso3, "year": int(year), "value": value}
                   for iso3, series in (answer.get("values") or {}).get(code, {}).items()
                   if iso3 in _names() and (not wanted or iso3 in wanted) for year, value in series.items()]
        return _tidy(records)


class UnSdg(IndicatorSource):
    def fetch(self, code: str, countries: Sequence[Country]) -> Table:
        by_number = {str(c.m49): c for c in (countries or _every_country())}
        params: Dict[str, Any] = {"seriesCode": code, "pageSize": 20000}
        if countries:
            params["areaCode"] = list(by_number)
        records: List[Dict[str, Any]] = []
        page = pages = 1
        while page <= min(pages, 10):
            answer = get_json("https://unstats.un.org/SDGAPI/v1/sdg/Series/Data", {**params, "page": page}, timeout=60, cache=DAY)
            pages = answer["totalPages"]
            for item in answer["data"]:
                country = by_number.get(str(item["geoAreaCode"]))
                if country:
                    records.append({"country": country.name, "code": country.iso3, "year": int(item["timePeriodStart"]),
                                    "value": item["value"], **{k.lower(): v for k, v in item["dimensions"].items() if k != "Reporting Type"}})
            page += 1
        names = list(dict.fromkeys(k for r in records for k in r))
        return _tidy([{k: r.get(k) for k in names} for r in records])


def _every_country() -> List[Country]:
    return countries()


class Unesco(IndicatorSource):
    def fetch(self, code: str, countries: Sequence[Country]) -> Table:
        params: Dict[str, Any] = {"indicator": code}
        if countries:
            params["geoUnit"] = [c.iso3 for c in countries]
        answer = get_json("https://api.uis.unesco.org/api/public/data/indicators", params, timeout=60, cache=DAY)
        return _tidy([{"country": _name(r["geoUnit"]), "code": r["geoUnit"], "year": r["year"], "value": r["value"]}
                      for r in answer["records"] if r["geoUnit"] in _names() and r["value"] is not None])


class Ilo(IndicatorSource):
    _NAMES = {"sex.label": "sex", "classif1.label": "group", "classif2.label": "group_2"}

    def fetch(self, code: str, countries: Sequence[Country]) -> Table:
        params = {"id": code, "lang": "en", "type": "both", "format": ".csv"}
        if countries:
            params["ref_area"] = "+".join(c.iso3 for c in countries)
        body = get("https://rplumber.ilo.org/data/indicator/", params, timeout=60, cache=DAY)
        records = []
        for row in csv.DictReader(io.StringIO(body.decode("utf-8-sig"))):
            if row.get("ref_area") in _names() and row.get("obs_value"):
                records.append({"country": _name(row["ref_area"]), "code": row["ref_area"], "year": _year(row["time"]),
                                "value": float(row["obs_value"]), **{new: row.get(old) or None for old, new in self._NAMES.items()}})
        return _tidy(records)


class Eurostat(IndicatorSource):
    _CODES = {"GRC": "EL", "GBR": "UK"}
    _OUTSIDE_EUROPE = {"TUR", "CYP", "GEO", "ARM"}

    def covers(self, scope: Scope) -> bool:
        if scope.local:
            return False
        if scope.country:
            return scope.country.continent == "Europe" or scope.country.iso3 in self._OUTSIDE_EUROPE
        return scope.continent in (None, "Europe")

    def fetch(self, code: str, countries: Sequence[Country]) -> Table:
        url = f"https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{code}"
        params: Dict[str, Any] = {"format": "JSON", "lang": "EN"}
        if countries:
            params["geo"] = [self._CODES.get(c.iso3, c.iso2) for c in countries]
        cube = get_json(url, params, timeout=60, cache=DAY)
        return _tidy(self._cells(cube))

    def _cells(self, cube: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Unfold JSON-stat, where each value is stored under its position in the cube."""
        names, sizes = cube.get("id", []), cube.get("size", [])
        labels = []
        for name in names:
            category = cube["dimension"][name]["category"]
            ordered = sorted(category["index"], key=category["index"].get)
            labels.append([(c, category["label"].get(c, c)) for c in ordered])
        records = []
        for position, value in list(cube.get("value", {}).items())[:300_000]:
            rest, record = int(position), {"country": None, "code": None, "year": None, "value": value}
            for i in range(len(names) - 1, -1, -1):
                rest, at = divmod(rest, sizes[i])
                item, label = labels[i][at]
                if names[i] == "geo":
                    record["code"], record["country"] = self._country(item, label)
                elif names[i] == "time":
                    record["year"] = _year(item)
                else:
                    record[names[i]] = label
            records.append(record)
        return records

    def _country(self, code: str, label: str) -> Tuple[str, str]:
        iso2 = {"EL": "GR", "UK": "GB"}.get(code, code)
        if len(iso2) == 2:
            try:
                country = get_country(iso2)
                return country.iso3, country.name
            except ValueError:
                pass
        return code, label


class OurWorldInData(Source):
    key = "owid"
    name = "Our World in Data"
    about = "Research charts on global problems, with the data behind each one"
    url = "https://ourworldindata.org"
    licence = "CC BY 4.0"

    _SEARCH = "https://ourworldindata.org/api/search"
    _NAMES = {"CIV": "Cote d'Ivoire", "COD": "Democratic Republic of Congo", "COG": "Congo", "TLS": "East Timor",
              "FSM": "Micronesia (country)", "MMR": "Myanmar", "NLD": "Netherlands", "TUR": "Turkey", "PSE": "Palestine",
              "CPV": "Cape Verde", "VAT": "Vatican", "CUW": "Curacao", "MAC": "Macao"}
    _TOPICS = {
        "economy": "Poverty and Economic Development", "finance": "Government Spending",
        "population": "Population and Demographic Change", "health": "Health", "education": "Education and Knowledge",
        "environment": "Energy and Environment", "agriculture": "Food and Agriculture", "energy": "Energy",
        "transport": "Transport", "geography": "Land Use", "government": "Human Rights and Democracy",
        "work": "Work & Employment", "safety": "Violence and War", "technology": "Innovation and Technological Change",
    }

    def covers(self, scope: Scope) -> bool:
        return not scope.local

    def search(self, scope: Scope, limit: int, offset: int) -> Page:
        params: Dict[str, Any] = {"q": scope.query, "hitsPerPage": min(limit, 100), "page": offset // max(limit, 1)}
        if scope.country:
            params["countries"] = self._entity(scope.country)
        if scope.category:
            params["topics"] = self._TOPICS[scope.category]
        answer = get_json(self._SEARCH, params, cache=DAY)
        items = [self._describe(hit, scope.category) for hit in answer["results"] if hit.get("type", "chart") == "chart"]
        return Page(answer["nbHits"], items)

    def _entity(self, country: Country) -> str:
        return self._NAMES.get(country.iso3, country.name)

    def _describe(self, hit: Dict[str, Any], category: Optional[str]) -> DatasetInfo:
        from .base import guess_category
        title, text = hit["title"], hit.get("subtitle") or ""
        return DatasetInfo(id=self.make_id(hit["slug"]), title=title, source=self.key, description=text,
                           publisher=hit.get("source") or self.name, category=guess_category(title, text, category),
                           licence=self.licence, updated=(hit.get("updatedAt") or "")[:10],
                           url=f"{self.url}/grapher/{hit['slug']}", worldwide=True)

    def info(self, code: str) -> DatasetInfo:
        meta = get_json(f"{self.url}/grapher/{code}.metadata.json", cache=DAY)
        chart, columns = meta["chart"], list(meta["columns"].values())
        text = chart.get("subtitle") or (columns[0].get("descriptionShort") if columns else "") or ""
        return self._describe({"title": chart["title"], "slug": code, "subtitle": text, "source": chart.get("citation"),
                               "updatedAt": max((c.get("lastUpdated") or "" for c in columns), default="")}, None)

    def table(self, code: str, countries: Sequence[Country], file: Optional[int]) -> Table:
        params: Dict[str, Any] = {"csvType": "full", "useColumnShortNames": "false"}
        if countries:
            params = {**params, "csvType": "filtered", "tab": "line", "time": "earliest..latest",
                      "country": "~" + "~".join(c.iso3 for c in countries)}
        table = read_table(get(f"{self.url}/grapher/{code}.csv", params, timeout=60, cache=DAY), code)
        names = {"entity": "country", "code": "code", "year": "year", "day": "day"}
        columns = [names.get(c.lower(), c) for c in table.columns]
        rows = table.rows
        if countries and "code" in columns:  # some chart types ignore the filter
            at, wanted = columns.index("code"), {c.iso3 for c in countries}
            rows = [r for r in rows if r[at] in wanted]
            if not rows:
                raise DataFormatError(f"Our World in Data has no figures here for {', '.join(c.name for c in countries[:4])}.")
        return Table(columns, rows, len(rows))


INDICATOR_SOURCES: Tuple[IndicatorSource, ...] = (
    WorldBank("worldbank", "World Bank", "Development indicators for every economy, 1960 to today",
              "https://data.worldbank.org", "CC BY 4.0", "https://data.worldbank.org/indicator/{code}"),
    Who("who", "World Health Organization", "Global Health Observatory", "https://www.who.int/data/gho",
        "CC BY-NC-SA 3.0 IGO"),
    Imf("imf", "International Monetary Fund", "Growth, inflation, debt and forecasts",
        "https://www.imf.org/external/datamapper", "IMF terms of use", "https://www.imf.org/external/datamapper/{code}"),
    UnSdg("unsdg", "United Nations SDG", "Progress on the Sustainable Development Goals",
          "https://unstats.un.org/sdgs/dataportal", "UN terms of use"),
    Unesco("unesco", "UNESCO Institute for Statistics", "Education, science and culture",
           "https://databrowser.uis.unesco.org", "CC BY-SA 3.0 IGO", "https://databrowser.uis.unesco.org/view#indicatorPaths=UIS-EducationOPRI%3A0%3A{code}"),
    Ilo("ilo", "International Labour Organization", "Jobs, wages and working conditions", "https://ilostat.ilo.org", "CC BY 4.0"),
    Eurostat("eurostat", "Eurostat", "Official statistics of the European Union", "https://ec.europa.eu/eurostat",
             "CC BY 4.0", "https://ec.europa.eu/eurostat/databrowser/view/{code}/default/table"),
)
