"""National, state and city open data portals, by the software they run."""

import json
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .. import settings
from ..categories import get_category
from ..errors import DataFormatError, SourceError
from ..net import DAY, HOUR, get, get_json
from ..places import Country, fold, get_country
from ..tables import Table, read_table, records_table
from .base import DatasetInfo, File, Page, Scope, Source, category_words, date_only, guess_category, make_files, plain_text

#: Socrata and Opendatasoft can send part of a table; the rest only makes opening it slow.
PAGE_ROWS = 50_000

_EUROPA_CODES = {"GRC": "gr", "GBR": "gb"}


class Portal(Source):
    """A portal of one country, or of one state or city in it."""

    def __init__(self, key: str, name: str, url: str, country: Optional[str] = None, state: Optional[str] = None,
                 city: Optional[str] = None, language: str = "en", about: str = "", licence: str = "") -> None:
        self.key, self.name, self.url, self.about, self.licence = key, name, url.rstrip("/"), about, licence
        self.country, self.state, self.city, self.language = country, state, city, language
        self.place = ", ".join(p for p in (city, state) if p)

    def covers(self, scope: Scope) -> bool:
        if scope.country is None:
            home = get_country(self.country).continent if self.country else None
            return scope.continent is not None and home == scope.continent and not self.state and not self.city
        if self.country != scope.country.iso3:
            return False
        if self.state and scope.state and self.state != scope.state:
            return False
        return not (self.city and scope.city and fold(self.city) != fold(scope.city)) and not (
            self.state and scope.city and not scope.state and self.city != scope.city)

    def place_words(self, scope: Scope) -> str:
        """The state or city to search for, unless this portal already belongs to it."""
        if scope.city and fold(scope.city) != fold(self.city or ""):
            return scope.city
        return scope.state if scope.state and not scope.city and not self.state else ""

    def _describe(self, code: str, title: Any, wanted: Optional[str] = None, extra: str = "", files: Tuple[File, ...] = (), **rest: Any) -> DatasetInfo:
        title = plain_text(title, 300) or code
        description = plain_text(rest.pop("description", ""))
        rest.setdefault("country", self.country)
        rest.setdefault("place", self.place)
        rest.setdefault("opens", any(f.readable for f in files))
        rest["licence"] = plain_text(rest.get("licence"), 120) or self.licence
        return DatasetInfo(id=self.make_id(code), title=title, source=self.key, description=description,
                           category=guess_category(title, f"{extra} {description}", wanted), files=files, **rest)


class Ckan(Portal):
    """CKAN, which most national portals run."""

    def __init__(self, *args: Any, formats: str = "CSV OR csv OR XLSX OR xlsx OR JSON OR json OR GeoJSON OR geojson OR TSV", **options: Any) -> None:
        super().__init__(*args, **options)
        self.formats = formats

    def search(self, scope: Scope, limit: int, offset: int) -> Page:
        # Everything goes in q: many portals run a plug-in that breaks fq filters containing spaces.
        parts = [f"res_format:({self.formats})"]
        parts += [f'(title:"{w}"^6 OR text:"{w}")' for w in _solr_words(scope.query)]
        place, words = self.place_words(scope), category_words(scope, self.language)
        if place:
            parts.append(f'text:"{_quoted(place)}"')
        if words:
            parts.append("(" + " OR ".join(f'title:"{w}"^3 OR text:"{w}"' for w in words) + ")")
        parts += self._more_filters(scope)
        params = {"q": " AND ".join(parts), "rows": limit, "start": offset}
        if not scope.query:
            params["sort"] = "metadata_modified desc"
        result = self._call("package_search", params, HOUR)
        return Page(result["count"], [self._package(p, scope.category) for p in result["results"]])

    def _more_filters(self, scope: Scope) -> List[str]:
        return []

    def info(self, code: str) -> DatasetInfo:
        return self._package(self._call("package_show", {"id": code}, HOUR), None)

    def _call(self, action: str, params: Dict[str, Any], cache: float) -> Any:
        answer = get_json(f"{self.url}/api/3/action/{action}", params, cache=cache)
        if not isinstance(answer, dict) or not answer.get("success"):
            raise SourceError(f"{self.name} could not answer this search.")
        return answer["result"]

    def _package(self, p: Dict[str, Any], wanted: Optional[str]) -> DatasetInfo:
        title = p.get("title_translated") or p.get("title") or p["name"]
        files = make_files([(r.get("name_translated") or r.get("name"), r.get("format"), r.get("url")) for r in p.get("resources") or []])
        tags = " ".join(str(t.get("display_name") or t.get("name") or "") for t in p.get("tags") or [])
        return self._describe(p["name"], title, wanted, tags, files, description=p.get("notes_translated") or p.get("notes"),
                              publisher=plain_text((p.get("organization") or {}).get("title"), 160), licence=p.get("license_title"),
                              updated=date_only(p.get("metadata_modified")), url=f"{self.url}/dataset/{p['name']}")


class RegionalCkan(Ckan):
    """A CKAN portal that covers many countries, such as openAFRICA."""

    def __init__(self, *args: Any, continents: Sequence[str] = (), **options: Any) -> None:
        super().__init__(*args, **options)
        self.continents = continents

    def covers(self, scope: Scope) -> bool:
        where = scope.country.continent if scope.country else scope.continent
        return where is None or where in self.continents

    def place_words(self, scope: Scope) -> str:
        return scope.place_name


class Humdata(Ckan):
    """The UN's Humanitarian Data Exchange tags every dataset with the countries it covers."""

    def covers(self, scope: Scope) -> bool:
        return True

    def _more_filters(self, scope: Scope) -> List[str]:
        return [f"groups:{scope.country.iso3.lower()}"] if scope.country else []

    def _package(self, p: Dict[str, Any], wanted: Optional[str]) -> DatasetInfo:
        info = super()._package(p, wanted)
        groups = p.get("groups") or []
        single = groups[0]["name"].upper() if len(groups) == 1 and len(groups[0]["name"]) == 3 else None
        return info._replace(country=single)


class Socrata(Source):
    """Socrata hosts hundreds of city and state portals; one search covers all of a country's."""

    _CATALOG = "https://api.us.socrata.com/api/catalog/v1"

    def __init__(self, key: str, name: str, country: str, domains: Dict[str, Tuple[Optional[str], Optional[str]]], url: str,
                 about: str = "", language: str = "en") -> None:
        self.key, self.name, self.country, self.domains = key, name, country, domains
        self.url, self.about, self.language = url, about, language

    def _domains(self, scope: Scope) -> List[str]:
        out = []
        for domain, (state, city) in self.domains.items():
            if scope.state and state != scope.state and state is not None:
                continue
            if scope.city and city and fold(city) != fold(scope.city):
                continue
            out.append(domain)
        return out

    def covers(self, scope: Scope) -> bool:
        return bool(scope.country and scope.country.iso3 == self.country and self._domains(scope))

    def search(self, scope: Scope, limit: int, offset: int) -> Page:
        words = [scope.query] + category_words(scope, self.language)[:1]
        domains = self._domains(scope)
        if scope.local and any(self.domains[d] == (None, None) for d in domains):
            words.append(scope.place_name)
        elif scope.city and all(self.domains[d][1] is None for d in domains):
            words.append(scope.city)
        params = {"domains": ",".join(domains), "only": "datasets",
                  "q": " ".join(w for w in words if w) or None, "limit": limit, "offset": offset}
        answer = get_json(self._CATALOG, params)
        return Page(answer["resultSetSize"], [self._dataset(r, scope.category) for r in answer["results"]])

    def info(self, code: str) -> DatasetInfo:
        domain, _, number = code.partition("/")
        if domain not in self.domains or not re.fullmatch(r"\w{4}-\w{4}", number):
            raise DataFormatError(f"{self.name} has no dataset called {code!r}.")
        answer = get_json(self._CATALOG, {"domains": domain, "ids": number})
        if not answer["results"]:
            raise DataFormatError(f"{self.name} has no dataset called {code!r}.")
        return self._dataset(answer["results"][0], None)

    def _dataset(self, r: Dict[str, Any], wanted: Optional[str]) -> DatasetInfo:
        item, domain = r["resource"], r["metadata"]["domain"]
        state, city = self.domains.get(domain, (None, None))
        about, tags = plain_text(item.get("description")), r["classification"]
        url = f"https://{domain}/resource/{item['id']}.csv?$limit={PAGE_ROWS}"
        return DatasetInfo(id=self.make_id(f"{domain}/{item['id']}"), title=item["name"], source=self.key, description=about,
                           publisher=plain_text(item.get("attribution"), 160) or domain, country=self.country,
                           place=", ".join(p for p in (city, state) if p), licence=r["metadata"].get("license") or "",
                           category=guess_category(item["name"], f"{tags.get('domain_category') or ''} {about}", wanted),
                           updated=date_only(item.get("data_updated_at") or item.get("updatedAt")), url=r["permalink"],
                           files=(File(item["name"], "CSV", url),))

    def read(self, file: File) -> Table:
        return _mark_cut(super().read(file))


class Opendatasoft(Portal):
    def search(self, scope: Scope, limit: int, offset: int) -> Page:
        where = ["has_records=true"]
        for text in (scope.query, self.place_words(scope)):
            if text:
                where.append(f'search("{_quoted(text)}")')
        words = category_words(scope, self.language)
        if words:
            where.append("(" + " or ".join(f'search("{w}")' for w in words) + ")")
        answer = get_json(f"{self.url}/api/explore/v2.1/catalog/datasets",
                          {"where": " and ".join(where), "limit": min(limit, 100), "offset": offset})
        return Page(answer["total_count"], [self._dataset(d, scope.category) for d in answer["results"]])

    def info(self, code: str) -> DatasetInfo:
        return self._dataset(get_json(f"{self.url}/api/explore/v2.1/catalog/datasets/{code}"), None)

    def _dataset(self, d: Dict[str, Any], wanted: Optional[str]) -> DatasetInfo:
        code, meta = d["dataset_id"], d["metas"]["default"]
        link = f"{self.url}/api/explore/v2.1/catalog/datasets/{code}/exports/csv?delimiter=%3B&limit={PAGE_ROWS}"
        title = meta.get("title_en") or meta.get("title")
        return self._describe(code, title, wanted, f"{plain_text(meta.get('theme'))} {plain_text(meta.get('keyword'))}",
                              (File(plain_text(title, 160), "CSV", link),), description=meta.get("description_en") or meta.get("description"),
                              publisher=plain_text(meta.get("publisher"), 160), licence=meta.get("license"),
                              updated=date_only(meta.get("modified")), url=f"{self.url}/explore/dataset/{code}/")

    def read(self, file: File) -> Table:
        return _mark_cut(super().read(file))


class Udata(Portal):
    """udata, the software behind data.gouv.fr."""

    def search(self, scope: Scope, limit: int, offset: int) -> Page:
        words = [scope.query, self.place_words(scope)] + category_words(scope, self.language)[:1]
        params = {"q": " ".join(w for w in words if w) or None, "page_size": limit, "page": offset // max(limit, 1) + 1}
        answer = get_json(f"{self.url}/api/1/datasets/", params, timeout=30)
        return Page(answer["total"], [self._dataset(d, scope.category) for d in answer["data"]])

    def info(self, code: str) -> DatasetInfo:
        return self._dataset(get_json(f"{self.url}/api/1/datasets/{code}/"), None)

    def _dataset(self, d: Dict[str, Any], wanted: Optional[str]) -> DatasetInfo:
        listed = d.get("resources")
        files = make_files([(r.get("title"), r.get("format"), r.get("url")) for r in listed if isinstance(r, dict)] if isinstance(listed, list) else [])
        return self._describe(d["id"], d["title"], wanted, plain_text(d.get("tags")), files, description=d.get("description"),
                              publisher=(d.get("organization") or {}).get("name") or "", licence=d.get("license"),
                              updated=date_only(d.get("last_modified")), url=d.get("page") or f"{self.url}/datasets/{d['id']}")


class EuropeanData(Source):
    """data.europa.eu gathers the portals of 35+ European countries."""

    key, name = "europa", "European Data Portal"
    about = "Datasets from the national, regional and city portals of 35 European countries"
    url = "https://data.europa.eu"
    _COUNTRIES = frozenset("DEU FRA ESP ITA AUT GBR UKR CZE NLD BEL SWE POL GRC SVK IRL PRT CHE BGR SVN EST ROU HRV LUX DNK SRB "
                           "NOR FIN LTU HUN LVA CYP MDA MNE MLT ISL LIE ALB".split())
    _FIELDS = "id,title,description,distributions,publisher,modified,country,keywords,catalog"

    def covers(self, scope: Scope) -> bool:
        return scope.country.iso3 in self._COUNTRIES if scope.country else scope.continent in (None, "Europe")

    def search(self, scope: Scope, limit: int, offset: int) -> Page:
        facets: Dict[str, List[str]] = {"format": ["CSV", "XLSX", "JSON", "GEOJSON", "TSV"]}
        if scope.country:
            facets["country"] = [_EUROPA_CODES.get(scope.country.iso3, scope.country.iso2.lower())]
        theme = get_category(scope.category).eu_theme if scope.category else None
        if theme:
            facets["categories"] = [theme]
        words = [scope.query, scope.place_name if scope.local else ""]
        params = {"q": " ".join(w for w in words if w), "filter": "dataset", "limit": limit, "page": offset // max(limit, 1),
                  "facets": json.dumps(facets, separators=(",", ":")), "includes": self._FIELDS}
        result = get_json(f"{self.url}/api/hub/search/search", params, timeout=30)["result"]
        return Page(result["count"], [self._dataset(d, scope.category) for d in result["results"]])

    def info(self, code: str) -> DatasetInfo:
        return self._dataset(get_json(f"{self.url}/api/hub/search/datasets/{code}")["result"], None)

    def _dataset(self, d: Dict[str, Any], wanted: Optional[str]) -> DatasetInfo:
        files, licences = [], []
        for item in d.get("distributions") or []:
            links = item.get("download_url") or item.get("access_url") or []
            kind = item.get("format") or {}
            files.append((item.get("title"), kind.get("label") or kind.get("id"), links[0] if isinstance(links, list) and links else links))
            licences.append((item.get("license") or {}).get("label") or "")
        made = make_files(files)
        title, about = plain_text(d.get("title"), 300), plain_text(d.get("description"))
        country = (d.get("country") or {}).get("id") or ""
        try:
            iso3: Optional[str] = get_country(country).iso3 if len(country) == 2 else None
        except ValueError:
            iso3 = None
        words = " ".join(plain_text(k.get("label")) for k in d.get("keywords") or [] if isinstance(k, dict))
        return DatasetInfo(id=self.make_id(d["id"]), title=title or d["id"], source=self.key, description=about,
                           publisher=plain_text((d.get("publisher") or {}).get("name"), 160), country=iso3,
                           category=guess_category(title, f"{words} {about}", wanted), licence=next(filter(None, licences), ""),
                           updated=date_only(d.get("modified")), url=f"{self.url}/data/datasets/{d['id']}?locale=en",
                           files=made, opens=any(f.readable for f in made))


class DataGovUs(Portal):
    """The US catalogue has its own search service, which pages with a cursor instead of a number."""

    def search(self, scope: Scope, limit: int, offset: int) -> Page:
        words = [scope.query, self.place_words(scope)] + category_words(scope, "en")[:1]
        params: Dict[str, Any] = {"q": " ".join(w for w in words if w) or "data", "per_page": limit}
        answer: Dict[str, Any] = {"results": []}
        for _ in range(offset // max(limit, 1) + 1):
            answer = get_json(f"{self.url}/search", params, timeout=30)
            params["after"] = answer.get("after")
            if not params["after"]:
                break
        items = [self._dataset(r, scope.category) for r in answer["results"]]
        return Page(offset + len(items) + (1 if answer.get("after") else 0), items)

    def info(self, code: str) -> DatasetInfo:
        # There is no "show one" service: search for the words of the address and pick the exact match.
        answer = get_json(f"{self.url}/search", {"q": code.replace("-", " "), "per_page": 50}, timeout=30, cache=DAY)
        for result in answer["results"]:
            if result["slug"] == code:
                return self._dataset(result, None)
        raise DataFormatError(f"{self.name} has no dataset called {code!r}.")

    def _dataset(self, r: Dict[str, Any], wanted: Optional[str]) -> DatasetInfo:
        d = r["dcat"]
        files = make_files([(f.get("title"), f.get("format") or f.get("mediaType"), f.get("downloadURL") or f.get("accessURL"))
                            for f in d.get("distribution") or [] if isinstance(f, dict)])
        return self._describe(r["slug"], r["title"], wanted, plain_text(r.get("keyword")), files, description=r.get("description"),
                              publisher=r.get("publisher") or "", licence=d.get("license") or "US public domain unless stated",
                              updated=date_only(d.get("modified")), url=f"{self.url}/dataset/{r['slug']}")


class DataGovIn(Portal):
    """India's national portal. Listings are open; opening a file needs a free API key."""

    KEY_NAME = "data_gov_in"
    _LIST = "https://www.data.gov.in/backend/dmspublic/v1/resources"
    _SECTORS = {"economy": "Economy", "finance": "Finance", "population": "Census and Surveys", "health": "Health",
                "education": "Education", "environment": "Environment and Forest", "agriculture": "Agriculture",
                "energy": "Power and Energy", "transport": "Transport", "government": "Governance and Administration",
                "work": "Labour and Employment", "safety": "Home Affairs and Enforcement",
                "technology": "Information and Communications", "geography": "Rural"}

    def search(self, scope: Scope, limit: int, offset: int) -> Page:
        words = " ".join(w for w in (scope.query, self.place_words(scope)) if w)
        params: Dict[str, Any] = {"offset": offset, "limit": limit}
        if words:
            params["filters[title]"] = words
        if scope.category:
            params["filters[sector]"] = self._SECTORS[scope.category]
        several = fold(words).split()
        if len(several) < 2:
            answer = get_json(self._LIST, params, timeout=30)
            return Page(answer["total"], [self._resource(r, scope.category) for r in answer["data"]["rows"]])
        # The portal matches any of the words. Keep the titles that have all of them.
        answer = get_json(self._LIST, {**params, "offset": 0, "limit": 500}, timeout=40)
        rows = [r for r in answer["data"]["rows"] if all(w in fold(r["title"][0]) for w in several)]
        return Page(len(rows), [self._resource(r, scope.category) for r in rows[offset:offset + limit]])

    def info(self, code: str) -> DatasetInfo:
        answer = get_json(self._LIST, {"offset": 0, "limit": 1, "filters[uuid]": code}, timeout=30)
        rows = [r for r in answer["data"]["rows"] if r["uuid"][0] == code]
        if not rows:
            raise DataFormatError(f"{self.name} has no dataset called {code!r}.")
        return self._resource(rows[0], None)

    def _resource(self, r: Dict[str, Any], wanted: Optional[str]) -> DatasetInfo:
        def first(name: str) -> Any:
            return (r.get(name) or [""])[0]
        return self._describe(first("uuid"), first("title"), wanted, f"{plain_text(r.get('sector_resource'))} {plain_text(r.get('sector'))}",
                              make_files([(first("title"), first("file_format"), first("datafile"))]),
                              description=first("note"), publisher=plain_text(r.get("ministry_department"), 160),
                              updated=_from_timestamp(first("changed")), url="https://www.data.gov.in" + str(first("node_alias")),
                              opens=str(first("is_api_available")) == "1")

    def table(self, code: str, countries: Sequence[Country], file: Optional[int]) -> Table:
        key = settings.get(self.KEY_NAME)
        if not key:
            raise KeyNeeded(self.KEY_NAME, "data.gov.in needs a free API key to open its files. Get one at "
                            "https://www.data.gov.in (sign in, then My Account), and add it here or in Python with "
                            "gov.set_key('data_gov_in', '...').")
        url, records, size = f"https://api.data.gov.in/resource/{code}", [], 1000
        while True:
            answer = get_json(url, {"format": "json", "limit": size, "offset": len(records)}, secret={"api-key": key}, timeout=60, cache=DAY)
            if not isinstance(answer, dict) or "records" not in answer:
                raise SourceError(f"data.gov.in did not return this dataset: {plain_text((answer or {}).get('message') or 'no reason given')}")
            records += answer["records"]
            total = int(answer.get("total") or 0)
            if not answer["records"] or len(records) >= min(total, 100_000):
                break
        if not records:
            raise DataFormatError("This dataset is empty.")
        labels = {f["id"]: f["name"] for f in answer.get("field") or []}
        return records_table([{labels.get(k, k): v for k, v in r.items()} for r in records], max(total, len(records)))


def _mark_cut(table: Table) -> Table:
    """A full page means there are more rows than were asked for."""
    return table._replace(total=len(table.rows) + 1) if len(table.rows) == PAGE_ROWS else table


class KeyNeeded(SourceError):
    """Raised when a portal needs a free API key that has not been set."""

    def __init__(self, name: str, message: str) -> None:
        super().__init__(message)
        self.name = name


class DataJson(Portal):
    """Portals that publish their whole catalogue as one data.json file (DKAN and others)."""

    def _catalogue(self) -> List[Dict[str, Any]]:
        return get_json(f"{self.url}/data.json", timeout=50, cache=DAY)["dataset"]

    def search(self, scope: Scope, limit: int, offset: int) -> Page:
        words = fold(f"{scope.query} {self.place_words(scope)}").split()
        found = []
        for d in self._catalogue():
            info = self._dataset(d)
            title, everything = fold(info.title), fold(f"{info.title} {info.description} {plain_text(d.get('keyword'))}")
            if scope.category and scope.category != info.category or not all(w in everything for w in words):
                continue
            found.append((sum(w in title for w in words), info.updated, info))
        found.sort(key=lambda item: item[:2], reverse=True)
        return Page(len(found), [info for _, _, info in found[offset:offset + limit]])

    def info(self, code: str) -> DatasetInfo:
        for d in self._catalogue():
            if d["identifier"] == code:
                return self._dataset(d)
        raise DataFormatError(f"{self.name} has no dataset called {code!r}.")

    def _dataset(self, d: Dict[str, Any]) -> DatasetInfo:
        files = make_files([(f.get("title"), f.get("format") or f.get("mediaType"), f.get("downloadURL") or f.get("accessURL"))
                            for f in d.get("distribution") or []])
        themes = f"{plain_text(d.get('theme'))} {plain_text(d.get('keyword'))}"
        return self._describe(d["identifier"], d["title"], None, themes, files, description=d.get("description"),
                              publisher=(d.get("publisher") or {}).get("name") or "", licence=d.get("license"),
                              updated=date_only(d.get("modified")), url=d.get("landingPage") or f"{self.url}/dataset/{d['identifier']}")


class ArcGisHub(Source):
    """Map layers shared by councils, agencies and researchers everywhere. Good for local places; quality varies."""

    key, name = "arcgis", "ArcGIS Hub"
    about = "Map layers from city councils, agencies and researchers worldwide"
    url = "https://hub.arcgis.com"
    _ITEMS = "https://hub.arcgis.com/api/search/v1/collections/dataset/items"

    def covers(self, scope: Scope) -> bool:
        return True

    def search(self, scope: Scope, limit: int, offset: int) -> Page:
        words = [scope.query, scope.place_name] + category_words(scope, "en")[:1]
        params = {"q": " ".join(w for w in words if w) or "open data", "limit": min(limit, 100), "startindex": offset + 1,
                  "type": "Feature Service"}
        answer = get_json(self._ITEMS, params, timeout=30)
        country = scope.country.iso3 if scope.country else None
        return Page(answer["numberMatched"], [self._item(f, scope.category)._replace(country=country) for f in answer["features"]])

    def info(self, code: str) -> DatasetInfo:
        return self._item(get_json(f"{self._ITEMS}/{code}", timeout=30), None)

    def _item(self, feature: Dict[str, Any], wanted: Optional[str]) -> DatasetInfo:
        p = feature["properties"]
        title, about = plain_text(p["title"], 300).replace("_", " "), plain_text(p.get("snippet") or p.get("description"))
        link = f"https://hub.arcgis.com/api/download/v1/items/{p['id']}/csv?layers=0"
        return DatasetInfo(id=self.make_id(p["id"]), title=title, source=self.key, description=about,
                           publisher=plain_text(p.get("source") or p.get("owner"), 160), licence=plain_text(p.get("licenseInfo"), 120),
                           category=guess_category(title, f"{plain_text(p.get('tags'))} {about}", wanted),
                           updated=_from_timestamp((p.get("modified") or 0) / 1000), url=f"{self.url}/datasets/{p['id']}",
                           files=(File(title, "CSV", link),))

    def read(self, file: File) -> Table:
        body = get(file.url, timeout=60, cache=DAY)
        if body[:1] == b"{" and b'"resultUrl"' not in body[:3000]:
            raise SourceError("ArcGIS Hub is still preparing this file. Try again in a minute.")
        if body[:1] == b"{":
            body = get(json.loads(body)["resultUrl"], timeout=60, cache=0)
        return read_table(body, file.title)


def _from_timestamp(seconds: Any) -> str:
    from datetime import datetime, timezone
    try:
        return datetime.fromtimestamp(float(seconds), timezone.utc).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def _quoted(text: str) -> str:
    return re.sub(r'["\\]', " ", text).strip()


def _solr_words(text: str) -> List[str]:
    """The words of a search, without the characters that mean something to the search engine."""
    return re.sub(r'[+\-!(){}\[\]^"~*?:\\/&|]', " ", text).split()
