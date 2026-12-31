"""What every data source has in common."""

import re
from html import unescape
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple

from ..categories import classify, search_words
from ..errors import DataFormatError, SourceError
from ..net import get
from ..places import Country
from ..tables import READABLE, Table, normal_format, read_table


class File(NamedTuple):
    """One downloadable file of a dataset."""

    title: str
    format: str
    url: str

    @property
    def readable(self) -> bool:
        return self.format in READABLE


class DatasetInfo(NamedTuple):
    """Everything known about a dataset before opening it."""

    id: str
    title: str
    source: str
    description: str = ""
    publisher: str = ""
    country: Optional[str] = None
    place: str = ""
    category: str = "other"
    licence: str = ""
    updated: str = ""
    url: str = ""
    files: Tuple[File, ...] = ()
    #: False when gov can list the dataset but not open it as a table.
    opens: bool = True
    #: True when the data covers many countries, so countries can be compared.
    worldwide: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {**self._asdict(), "files": [{**f._asdict(), "readable": f.readable} for f in self.files]}


class Scope(NamedTuple):
    """What the user is looking for, and where."""

    query: str = ""
    category: Optional[str] = None
    continent: Optional[str] = None
    country: Optional[Country] = None
    state: Optional[str] = None
    city: Optional[str] = None

    @property
    def local(self) -> bool:
        return bool(self.state or self.city)

    @property
    def place_name(self) -> str:
        return self.city or self.state or (self.country.name if self.country else "")


class Page(NamedTuple):
    total: int
    items: List[DatasetInfo]


class Source:
    """A place datasets come from. Subclasses say what they cover and how to search and open them."""

    key: str
    name: str
    about: str = ""
    url: str = ""
    licence: str = ""
    #: ISO3 code of the country it belongs to; None for international sources.
    country: Optional[str] = None
    place: str = ""

    def covers(self, scope: Scope) -> bool:
        raise NotImplementedError

    def search(self, scope: Scope, limit: int, offset: int) -> Page:
        raise NotImplementedError

    def info(self, code: str) -> DatasetInfo:
        raise NotImplementedError

    def table(self, code: str, countries: Sequence[Country], file: Optional[int]) -> Table:
        """Default for portals: download the chosen file, or the first one that opens."""
        info = self.info(code)
        if file is not None:
            if not 0 <= file < len(info.files):
                raise DataFormatError(f"{info.title!r} has {len(info.files)} files, numbered from 0.")
            return self.read(info.files[file])
        readable = sorted((f for f in info.files if f.readable), key=lambda f: READABLE.index(f.format))
        if not readable:
            found = ", ".join(sorted({f.format for f in info.files if f.format})) or "no files"
            raise DataFormatError(f"{info.title!r} cannot be opened as a table ({found}). See it on the portal: {info.url}")
        problem: Optional[Exception] = None
        for candidate in readable[:3]:
            try:
                return self.read(candidate)
            except (DataFormatError, SourceError) as error:
                problem = problem or error
        assert problem is not None
        raise problem

    def read(self, file: File) -> Table:
        return read_table(get(file.url, timeout=45, cache=86400), file.title or "The file")

    def make_id(self, code: str) -> str:
        return f"{self.key}:{code}"


def plain_text(html: Any, limit: int = 1200) -> str:
    """Portal descriptions arrive as HTML; keep the words only."""
    if isinstance(html, dict):
        html = html.get("en") or next(iter(html.values()), "")
    if isinstance(html, (list, tuple)):
        html = ", ".join(str(item) for item in html if item)
    text = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]*>", " ", str(html or "")))).strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def make_files(items: Sequence[Tuple[Any, Any, Any]]) -> Tuple[File, ...]:
    """Build files from (title, format, url), dropping entries without a web link."""
    out = []
    for title, kind, url in items:
        url = str(url or "").strip()
        if re.match(r"https?://", url):
            out.append(File(plain_text(title, 160) or url.rsplit("/", 1)[-1][:160], normal_format(str(kind or ""), url), url))
    return tuple(out)


def date_only(value: Any) -> str:
    match = re.match(r"\d{4}(-\d{2}-\d{2})?", str(value or ""))
    return match.group(0) if match else ""


def guess_category(title: str, extra: str, wanted: Optional[str]) -> str:
    """When the portal already filtered by subject, trust that; otherwise judge from the words."""
    return wanted or classify(title, extra)


def category_words(scope: Scope, language: str) -> List[str]:
    return search_words(scope.category, language) if scope.category else []
