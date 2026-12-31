"""What the page can ask for. Each function takes a Request and returns JSON-ready data."""

import csv
import io
import re
import threading
from collections import OrderedDict
from typing import TYPE_CHECKING, Any, Callable, Dict, List, NamedTuple, Optional, Tuple

from .. import __version__, catalog, charts, places, settings
from ..categories import CATEGORIES
from ..errors import GovError
from ..sources import IndicatorSource, Scope, Source, all_sources, get_source, sources_for
from ..store import GUEST

if TYPE_CHECKING:
    from .app import GovServer


class Request(NamedTuple):
    server: "GovServer"
    query: Dict[str, str]
    data: Dict[str, Any]
    session: Optional[str]
    user: Optional[str]


class Download(NamedTuple):
    name: str
    kind: str
    body: bytes


class SetSession(NamedTuple):
    token: Optional[str]
    data: Dict[str, Any]


Handler = Callable[[Request], Any]
ROUTES: Dict[Tuple[str, str], Handler] = {}


def route(method: str, name: str) -> Callable[[Handler], Handler]:
    def register(handler: Handler) -> Handler:
        ROUTES[method, name] = handler
        return handler
    return register


# ------------------------------------------------------------ start and places

@route("GET", "start")
def start(r: Request) -> Any:
    return {
        "version": __version__, "user": r.user, "folder": str(r.server.folder.folder),
        "continents": [c for c in places.CONTINENTS],
        "countries": [{"iso3": c.iso3, "name": c.name, "continent": c.continent, "capital": c.capital, "population": c.population} for c in places.countries()],
        "categories": [{"key": c.key, "name": c.name} for c in CATEGORIES],
        "sources": [_source(s) for s in all_sources()],
        "charts": charts.KINDS, "keys": {name: bool(settings.get(name)) for name in settings.KEYS},
        "saved": r.server.store.saved(r.user or GUEST),
    }


def _source(s: Source) -> Dict[str, Any]:
    return {"key": s.key, "name": s.name, "about": s.about, "url": s.url, "country": s.country, "place": s.place,
            "size": len(s) if isinstance(s, IndicatorSource) else None}


@route("GET", "regions")
def regions(r: Request) -> Any:
    country, state = r.query["country"], r.query.get("state")
    return {"states": places.states(country) if not state else [], "cities": [c.name for c in places.cities(country, state)[:400]]}


@route("GET", "directory")
def directory(r: Request) -> Any:
    return places.read_data("directory.json.gz")


# ------------------------------------------------------------------- datasets

def _scope(q: Dict[str, str]) -> Scope:
    return catalog.make_scope(q.get("q", ""), **{k: q.get(k) or None for k in ("continent", "country", "state", "city", "category")})


@route("GET", "sources")
def scope_sources(r: Request) -> Any:
    return [s.key for s in sources_for(_scope(r.query))]


@route("GET", "search")
def search(r: Request) -> Any:
    """One source at a time; the page asks for all of them at once and shows each as it arrives."""
    source = get_source(r.query["source"])
    limit = min(int(r.query.get("limit", 20)), 100)
    offset = max(int(r.query.get("offset", 0)), 0) // limit * limit
    try:
        page = source.search(_scope(r.query), limit, offset)
    except (KeyError, TypeError, AttributeError):
        raise GovError(f"{source.name} sent an answer gov does not understand.") from None
    return {"total": page.total, "items": [_brief(d.to_dict()) for d in page.items]}


def _brief(d: Dict[str, Any]) -> Dict[str, Any]:
    formats = sorted({f["format"] for f in d.pop("files") if f["format"]})
    return {**d, "description": d["description"][:320], "formats": formats}


class _Tables:
    """The last few opened tables, so sorting and charting do not read them again."""

    def __init__(self, size: int = 6) -> None:
        self._items: "OrderedDict[Any, catalog.OpenDataset]" = OrderedDict()
        self._size, self._lock = size, threading.Lock()
        self._loading: Dict[Any, threading.Lock] = {}

    def get(self, q: Dict[str, Any]) -> "catalog.OpenDataset":
        where = q.get("countries") or ""
        key = (q["id"], where, q.get("continent") or "", str(q.get("file") or ""))
        with self._lock:
            gate = self._loading.setdefault(key, threading.Lock())
        with gate:  # two requests for the same table load it once
            with self._lock:
                if key in self._items:
                    self._items.move_to_end(key)
                    return self._items[key]
            table = catalog.load(q["id"], where.split(",") if where else None, continent=q.get("continent") or None,
                                 file=int(q["file"]) if q.get("file") not in (None, "") else None)
            with self._lock:
                self._items[key] = table
                while len(self._items) > self._size:
                    self._items.popitem(last=False)
                self._loading.pop(key, None)
            return table


_tables = _Tables()
_views: "OrderedDict[Any, List[int]]" = OrderedDict()


@route("GET", "dataset")
def dataset(r: Request) -> Any:
    return catalog.info(r.query["id"]).to_dict()


def _select(q: Dict[str, Any], data: "catalog.OpenDataset") -> List[Tuple[Any, ...]]:
    """Rows after the page's filter and sort."""
    rows = data._rows
    find, sort = (q.get("find") or "").casefold(), q.get("sort")
    if not find and not sort:
        return list(rows)
    key = (id(data), find, sort, q.get("descending"))
    if key not in _views:
        order = [i for i, row in enumerate(rows) if not find or any(find in str(v).casefold() for v in row if v is not None)]
        if sort:
            at = data._index(sort)
            present = [i for i in order if rows[i][at] is not None]
            present.sort(key=lambda i: (isinstance(rows[i][at], str), rows[i][at].casefold() if isinstance(rows[i][at], str) else rows[i][at]),
                         reverse=q.get("descending") == "1")
            order = present + [i for i in order if rows[i][at] is None]  # blanks always last
        _views[key] = order
        while len(_views) > 8:
            _views.popitem(last=False)
    return [rows[i] for i in _views[key]]


@route("GET", "table")
def table(r: Request) -> Any:
    data = _tables.get(r.query)
    rows = _select(r.query, data)
    offset, limit = max(int(r.query.get("offset", 0)), 0), min(int(r.query.get("limit", 200)), 1000)
    answer: Dict[str, Any] = {"rows": rows[offset:offset + limit], "matching": len(rows)}
    if r.query.get("first"):
        c = charts.Columns(data)
        kinds = ["number" if c.is_numeric(n) and not c.is_time(n) else "time" if c.is_time(n) else "text" for n in data.columns]
        answer.update(columns=[{"name": n, "kind": k} for n, k in zip(data.columns, kinds)], count=len(data), total=data.total_rows,
                      info=data.info.to_dict(), suggested=charts.suggest(data) if len(data) else [])
    return answer


@route("GET", "chart")
def chart(r: Request) -> Any:
    q = r.query
    made = charts.chart(_tables.get(q), q.get("kind") or None, x=q.get("x") or None, y=q.get("y") or None, by=q.get("by") or None, how=q.get("how") or None,
                        size=(int(q["width"]), int(q["height"])) if q.get("width") and q.get("height") else None)
    return {"svg": made.svg, "kind": made.kind, "title": made.title}


@route("GET", "export")
def export(r: Request) -> Any:
    data = _tables.get(r.query)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(data.columns)
    writer.writerows([_safe_cell(v) for v in row] for row in _select(r.query, data))
    name = re.sub(r"[^\w -]+", " ", data.info.title)[:80].strip() or "dataset"
    return Download(f"{name}.csv", "text/csv; charset=utf-8", out.getvalue().encode("utf-8-sig"))


def _safe_cell(value: Any) -> Any:
    """Text starting with = or @ would run as a formula in Excel."""
    return "'" + value if isinstance(value, str) and value[:1] in "=@\t\r" and value else value


# ------------------------------------------------------------------ notebooks

@route("GET", "notebooks")
def notebooks(r: Request) -> Any:
    running = set(r.server.kernels.running())
    return [{**n, "running": n["name"] in running} for n in r.server.folder.list()]


@route("POST", "notebooks/create")
def create(r: Request) -> Any:
    return {"name": r.server.folder.create(r.data.get("name") or "Untitled")}


@route("GET", "notebook")
def notebook(r: Request) -> Any:
    return r.server.folder.read(r.query["name"])


@route("POST", "notebook/save")
def save_notebook(r: Request) -> Any:
    return {"modified": r.server.folder.save(r.data["name"], r.data["cells"], r.data.get("metadata") or {})}


@route("POST", "notebook/rename")
def rename(r: Request) -> Any:
    name = r.server.folder.rename(r.data["name"], r.data["to"])
    r.server.kernels.rename(r.data["name"], name)
    return {"name": name}


@route("POST", "notebook/delete")
def delete(r: Request) -> Any:
    r.server.folder.delete(r.data["name"])
    r.server.kernels.stop(r.data["name"])
    return {}


@route("POST", "kernel/run")
def run(r: Request) -> Any:
    return iter(r.server.kernels.get(r.data["name"]).execute(r.data["code"]))


@route("POST", "kernel/interrupt")
def interrupt(r: Request) -> Any:
    r.server.kernels.get(r.data["name"]).interrupt()
    return {}


@route("POST", "kernel/restart")
def restart(r: Request) -> Any:
    r.server.kernels.get(r.data["name"]).restart()
    return {}


@route("POST", "kernel/stop")
def stop(r: Request) -> Any:
    r.server.kernels.stop(r.data["name"])
    return {}


# --------------------------------------------------------- accounts, saved, keys

def _account(r: Request, token: str) -> SetSession:
    user = r.server.store.user_of(token)
    return SetSession(token, {"user": user, "saved": r.server.store.saved(user or GUEST)})


@route("POST", "account/create")
def sign_up(r: Request) -> Any:
    return _account(r, r.server.store.sign_up(str(r.data["name"]), str(r.data["password"])))


@route("POST", "account/enter")
def sign_in(r: Request) -> Any:
    return _account(r, r.server.store.sign_in(str(r.data["name"]), str(r.data["password"])))


@route("POST", "account/leave")
def sign_out(r: Request) -> Any:
    if r.session:
        r.server.store.sign_out(r.session)
    return SetSession(None, {"user": None, "saved": r.server.store.saved(GUEST)})


@route("POST", "saved/add")
def save(r: Request) -> Any:
    r.server.store.save(r.user or GUEST, _brief(catalog.info(r.data["id"]).to_dict()))
    return r.server.store.saved(r.user or GUEST)


@route("POST", "saved/remove")
def unsave(r: Request) -> Any:
    r.server.store.unsave(r.user or GUEST, r.data["id"])
    return r.server.store.saved(r.user or GUEST)


@route("POST", "key")
def set_key(r: Request) -> Any:
    settings.set_key(r.data["name"], r.data.get("value"))
    return {name: bool(settings.get(name)) for name in settings.KEYS}

