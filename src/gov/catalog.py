"""Find and open datasets from anywhere in the world."""

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple, Union

from .categories import get_category
from .dataset import Dataset
from .errors import GovError
from .places import Country, get_city, get_continent, get_country, get_state
from .places import countries as list_countries
from .sources import DatasetInfo, Scope, Source, all_sources, get_source, sources_for

CountryLike = Union[str, Country]


class OpenDataset(Dataset):
    """A Dataset that remembers where it came from."""

    __slots__ = ("info", "total_rows")

    def __init__(self, columns: Sequence[str], rows: Any, info: DatasetInfo, total_rows: int) -> None:
        super().__init__(columns, rows)
        self.info = info
        #: Rows in the published file; larger than len() when it was too long to open whole.
        self.total_rows = total_rows


class SearchResults(Sequence[DatasetInfo]):
    """Datasets found, best sources first. `failed` names the sources that did not answer."""

    def __init__(self, items: List[DatasetInfo], total: int, failed: Dict[str, str]) -> None:
        self._items, self.total, self.failed = items, total, failed

    def __getitem__(self, index: Any) -> Any:
        return self._items[index]

    def __len__(self) -> int:
        return len(self._items)

    def __iter__(self) -> Iterator[DatasetInfo]:
        return iter(self._items)

    def __repr__(self) -> str:
        lines = [f"{self.total:,} datasets found, showing {len(self)}"]
        lines += [f"  {i:>3}  {d.title[:70]:<70}  {d.id}" for i, d in enumerate(self._items)]
        lines += [f"  no answer from {get_source(key).name}: {why}" for key, why in self.failed.items()]
        return "\n".join(lines)

    def _repr_mimebundle_(self, include: Any = None, exclude: Any = None) -> Dict[str, Any]:
        from .display import table_bundle
        rows = [[d.title, get_source(d.source).name, d.category, d.updated or None, d.id] for d in self._items]
        return table_bundle(["title", "source", "category", "updated", "id"], rows, self.total, repr(self))


def make_scope(query: str = "", *, continent: Optional[str] = None, country: Optional[CountryLike] = None,
               state: Optional[str] = None, city: Optional[str] = None, category: Optional[str] = None) -> Scope:
    """Check the place and category names and turn them into a Scope."""
    if (state or city) and country is None:
        raise ValueError("Choose a country before a state or city.")
    where = get_country(country) if country else None
    if where and state:
        state = get_state(where, state)
    if where and city:
        found = get_city(where, city, state)
        city, state = found.name, state or found.state
    return Scope(query=query.strip(), category=get_category(category).key if category else None,
                 continent=where.continent if where else get_continent(continent) if continent else None,
                 country=where, state=state, city=city)


def search(query: str = "", *, continent: Optional[str] = None, country: Optional[CountryLike] = None,
           state: Optional[str] = None, city: Optional[str] = None, category: Optional[str] = None,
           source: Optional[str] = None, limit: int = 50) -> SearchResults:
    """Search every source that covers the place, at the same time.

    >>> gov.search("rainfall", country="India", state="Telangana")
    >>> gov.search(continent="Africa", category="health")
    """
    if limit < 1:
        raise ValueError("limit must be at least 1.")
    scope = make_scope(query, continent=continent, country=country, state=state, city=city, category=category)
    chosen = [get_source(source)] if source else sources_for(scope)

    def ask(one: Source) -> Tuple[Source, Any]:
        try:
            return one, one.search(scope, min(limit, 100), 0)
        except (GovError, KeyError, TypeError, AttributeError) as error:
            return one, _reason(one, error)

    with ThreadPoolExecutor(min(16, max(1, len(chosen)))) as pool:
        answers = list(pool.map(ask, chosen))
    pages = [page for _, page in answers if not isinstance(page, str)]
    mixed = _take_turns([page.items for page in pages], vary=not scope.query and not scope.category)
    return SearchResults(mixed[:limit], sum(p.total for p in pages), {s.key: a for s, a in answers if isinstance(a, str)})


def _take_turns(lists: Sequence[Sequence[DatasetInfo]], vary: bool) -> List[DatasetInfo]:
    """One dataset from each source in turn, so a large portal does not bury the others.

    With `vary` (browsing, not searching) each source offers its next few, and the subject
    shown least so far is taken. Otherwise the order each source chose is kept.
    """
    waiting = [list(items) for items in lists]
    shown: Dict[str, int] = {}
    out: List[DatasetInfo] = []
    while any(waiting):
        for items in filter(None, waiting):
            at = min(range(min(len(items), 8)), key=lambda i: shown.get(items[i].category, 0)) if vary else 0
            chosen = items.pop(at)
            shown[chosen.category] = shown.get(chosen.category, 0) + 1
            out.append(chosen)
    return out


def _reason(source: Source, error: Exception) -> str:
    return str(error) if isinstance(error, GovError) else f"{source.name} sent an answer gov does not understand."


def info(dataset_id: str) -> DatasetInfo:
    """Describe a dataset without opening it."""
    source, code = _split(dataset_id)
    try:
        return source.info(code)
    except (KeyError, TypeError, AttributeError) as error:
        raise GovError(_reason(source, error)) from error


def load(dataset_id: str, country: Union[CountryLike, Sequence[CountryLike], None] = None, *,
         continent: Optional[str] = None, file: Optional[int] = None) -> OpenDataset:
    """Open a dataset as a table.

    For worldwide datasets choose one country, a list of countries, a continent, or
    nothing for the whole world. For datasets with several files, `file` picks one.

    >>> gov.load("worldbank:SP.POP.TOTL", country=["India", "Malaysia"])
    """
    source, code = _split(dataset_id)
    if country is not None:
        chosen = [get_country(country)] if isinstance(country, (str, Country)) else [get_country(c) for c in country]
    else:
        chosen = list_countries(continent) if continent else []
    try:
        details = source.info(code)
        table = source.table(code, chosen if details.worldwide else [], file)
    except (KeyError, TypeError, AttributeError) as error:
        if isinstance(error, GovError):
            raise
        raise GovError(_reason(source, error)) from error
    return OpenDataset(table.columns, table.rows, details, table.total)


def sources(country: Optional[CountryLike] = None) -> List[Source]:
    """Every data source, or those that cover one country."""
    return sources_for(make_scope(country=country)) if country else list(all_sources())


def _split(dataset_id: str) -> Tuple[Source, str]:
    key, colon, code = dataset_id.partition(":")
    if not colon or not code:
        raise ValueError(f"{dataset_id!r} is not a dataset id. Ids look like 'worldbank:SP.POP.TOTL'; gov.search() lists them.")
    return get_source(key), code
