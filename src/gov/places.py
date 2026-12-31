"""Continents, countries, states and cities, worldwide."""

import difflib
import gzip
import json
import unicodedata
from functools import lru_cache
from importlib import resources
from typing import Any, Dict, List, NamedTuple, Optional, Union

from .errors import PlaceNotFoundError

CONTINENTS = ("Africa", "Antarctica", "Asia", "Europe", "North America", "Oceania", "South America")

# Everyday names that differ from the ones in the reference data.
_ALIASES = {
    "usa": "USA", "us": "USA", "united states of america": "USA", "america": "USA", "uk": "GBR", "great britain": "GBR",
    "britain": "GBR", "england": "GBR", "uae": "ARE", "emirates": "ARE", "south korea": "KOR", "korea": "KOR",
    "north korea": "PRK", "ivory coast": "CIV", "cote d'ivoire": "CIV", "czech republic": "CZE", "turkey": "TUR",
    "turkiye": "TUR", "burma": "MMR", "holland": "NLD", "netherlands": "NLD", "the netherlands": "NLD", "drc": "COD",
    "congo": "COG", "swaziland": "SWZ", "macedonia": "MKD", "cape verde": "CPV", "east timor": "TLS", "palestine": "PSE",
    "viet nam": "VNM", "russian federation": "RUS", "bharat": "IND", "hindustan": "IND",
}


class Country(NamedTuple):
    iso3: str
    iso2: str
    m49: int
    name: str
    continent: str
    capital: str
    population: int


class City(NamedTuple):
    name: str
    state: Optional[str]
    latitude: float
    longitude: float


def read_data(name: str) -> Any:
    """Load one of the reference files shipped with the package."""
    raw = resources.files("gov.data").joinpath(name).read_bytes()
    return json.loads(gzip.decompress(raw) if name.endswith(".gz") else raw)


def fold(text: str) -> str:
    """Lower-case and accent-free, for comparing names."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold().strip()


@lru_cache(maxsize=None)
def _all_countries() -> Dict[str, Country]:
    return {c["iso3"]: Country(c["iso3"], c["iso2"], c["m49"], c["name"], c["continent"], c["capital"], c["population"])
            for c in read_data("countries.json")}


@lru_cache(maxsize=None)
def _regions() -> Dict[str, Any]:
    return read_data("regions.json.gz")


@lru_cache(maxsize=None)
def _lookup() -> Dict[str, str]:
    table = dict(_ALIASES)
    for country in _all_countries().values():
        for name in (country.name, country.iso3, country.iso2):
            table.setdefault(fold(name), country.iso3)
    return table


def countries(continent: Optional[str] = None) -> List[Country]:
    """Every country and territory, or those of one continent, by name."""
    if continent is None:
        return list(_all_countries().values())
    wanted = get_continent(continent)
    return [c for c in _all_countries().values() if c.continent == wanted]


def get_continent(name: str) -> str:
    for continent in CONTINENTS:
        if fold(continent) == fold(name):
            return continent
    raise PlaceNotFoundError("continent", name, difflib.get_close_matches(name.title(), CONTINENTS, n=3))


def get_country(name: Union[str, Country]) -> Country:
    """Find a country by name or ISO code: "India", "IND" and "in" all work."""
    if isinstance(name, Country):
        return name
    code = _lookup().get(fold(name))
    if code is None:
        close = difflib.get_close_matches(fold(name), _lookup(), n=3)
        raise PlaceNotFoundError("country", name, [_all_countries()[_lookup()[c]].name for c in close])
    return _all_countries()[code]


def states(country: Union[str, Country]) -> List[str]:
    """States, provinces or regions of a country, by name."""
    return sorted(_regions().get(get_country(country).iso2, {}).get("states", {}).values(), key=fold)


def cities(country: Union[str, Country], state: Optional[str] = None) -> List[City]:
    """Cities of 15,000 people or more, largest first, optionally in one state."""
    region = _regions().get(get_country(country).iso2, {"states": {}, "cities": []})
    names = region["states"]
    wanted = get_state(country, state) if state else None
    found = (City(name, names.get(admin), lat, lon) for name, admin, lat, lon in region["cities"])
    return [city for city in found if wanted is None or city.state == wanted]


def get_state(country: Union[str, Country], name: str) -> str:
    known = states(country)
    for state in known:
        if fold(state) == fold(name):
            return state
    raise PlaceNotFoundError("state", name, difflib.get_close_matches(name, known, n=3))


def get_city(country: Union[str, Country], name: str, state: Optional[str] = None) -> City:
    known = cities(country, state)
    for city in known:
        if fold(city.name) == fold(name):
            return city
    raise PlaceNotFoundError("city", name, difflib.get_close_matches(name, [c.name for c in known], n=3))
