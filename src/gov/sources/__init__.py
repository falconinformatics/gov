"""Every place gov gets data from, in the order results are shown."""

from typing import Dict, List, Optional, Tuple

from ..places import read_data
from .base import DatasetInfo, File, Page, Scope, Source
from .indicators import INDICATOR_SOURCES, IndicatorSource, OurWorldInData
from .portals import (ArcGisHub, Ckan, DataGovIn, DataGovUs, DataJson, EuropeanData, Humdata, KeyNeeded, Opendatasoft,
                      RegionalCkan, Socrata, Udata)

__all__ = ["DatasetInfo", "File", "IndicatorSource", "KeyNeeded", "Page", "Scope", "Source", "all_sources", "get_source", "sources_for"]

_KINDS = {"ckan": Ckan, "opendatasoft": Opendatasoft, "udata": Udata, "datajson": DataJson, "datagovus": DataGovUs, "datagovin": DataGovIn}


def _build() -> Dict[str, Source]:
    worldbank, *agencies = INDICATOR_SOURCES
    found: List[Source] = [worldbank, OurWorldInData()]
    portals, socrata = [], {}
    for entry in read_data("portals.json"):
        entry = dict(entry)
        kind = entry.pop("kind")
        if kind == "socrata":
            socrata.setdefault(entry["country"], {})[entry["url"]] = (entry.get("state"), entry.get("city"))
        else:
            portals.append(_KINDS[kind](**entry))
    found += portals
    for key, name, country, url, language in (
            ("us-cities", "US states and cities", "USA", "https://data.ny.gov", "en"),
            ("canada-cities", "Canadian cities and provinces", "CAN", "https://data.edmonton.ca", "en"),
            ("canberra", "Canberra Open Data", "AUS", "https://www.data.act.gov.au", "en"),
            ("colombia", "Datos Abiertos Colombia", "COL", "https://www.datos.gov.co", "es")):
        domains = socrata[country]
        about = f"{len(domains)} state, province and city portals" if len(domains) > 1 else "Official portal"
        found.append(Socrata(key, name, country, domains, url, about, language))
    found += agencies
    found += [
        EuropeanData(),
        Humdata("hdx", "Humanitarian Data Exchange", "https://data.humdata.org", about="United Nations data on people, places and crises, often down to district level"),
        RegionalCkan("openafrica", "openAFRICA", "https://open.africa", about="Datasets from across the African continent", continents=("Africa",)),
        RegionalCkan("iadb", "Inter-American Development Bank", "https://data.iadb.org", about="Latin America and the Caribbean", continents=("South America", "North America")),
        ArcGisHub(),
    ]
    return {source.key: source for source in found}


_sources: Optional[Dict[str, Source]] = None


def all_sources() -> Tuple[Source, ...]:
    global _sources
    if _sources is None:
        _sources = _build()
    return tuple(_sources.values())


def get_source(key: str) -> Source:
    all_sources()
    assert _sources is not None
    if key not in _sources:
        raise ValueError(f"Unknown source {key!r}. See gov.sources() for the list.")
    return _sources[key]


def sources_for(scope: Scope) -> List[Source]:
    """Sources worth asking for this place: its own portals first when a state or city is chosen."""
    chosen = [s for s in all_sources() if s.covers(scope)]
    if scope.local:
        chosen.sort(key=lambda s: not s.place)
    return chosen
