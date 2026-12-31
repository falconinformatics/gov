"""Works out what each column of a dataset is: numbers, dates, country codes or labels."""

import re
from functools import lru_cache
from typing import Any, Dict, List, Optional

from ..cleaning import is_missing
from ..dataset import Dataset
from ..places import countries

_TIME_NAMES = re.compile(r"(^|[^a-z])(year|date|month|time|period|day|quarter|año|ano|année|jahr|fecha|data)($|[^a-z])", re.IGNORECASE)
_ID_NAMES = re.compile(r"(^|_|\b)(id|code|objectid|fid|zip|postcode|pincode|lat|latitude|lon|long|lng|longitude|x|y|sno|s\.? ?no\.?|sl\.? ?no\.?|number|index)(\b|_|$)", re.IGNORECASE)
_CAMEL_ID = re.compile(r"[a-z](Id|ID|Code|No)$")


@lru_cache(maxsize=None)
def _iso3() -> frozenset:
    return frozenset(c.iso3 for c in countries())


def _is_id(name: str) -> bool:
    return bool(_ID_NAMES.search(name) or _CAMEL_ID.search(name))


class Columns:
    def __init__(self, data: Dataset) -> None:
        self.names = data.columns
        self.length = len(data)
        self._data = data
        self._values: Dict[str, List[Any]] = {}
        self._numeric: Dict[str, bool] = {}

    def values(self, name: str) -> List[Any]:
        if name not in self._values:
            self._values[name] = [None if is_missing(v) else v for v in self._data.column(name)]
        return self._values[name]

    def distinct(self, name: str) -> int:
        return len({v for v in self.values(name) if v is not None})

    def is_numeric(self, name: str) -> bool:
        if name not in self._numeric:
            found = [v for v in self.values(name) if v is not None]
            self._numeric[name] = bool(found) and all(isinstance(v, (int, float)) for v in found)
        return self._numeric[name]

    def is_time(self, name: str) -> bool:
        found = [v for v in self.values(name)[:500] if v is not None]
        if not found:
            return False
        if self.is_numeric(name):
            return bool(_TIME_NAMES.search(name)) and all(float(v).is_integer() and 1000 <= v <= 2500 for v in found)
        return all(isinstance(v, str) and re.match(r"\d{4}([-/ ]?(\d{2}|Q\d|S\d|M\d{2}|W\d{2}))+($|[T ])|\d{4}$", v) for v in found)

    @property
    def time(self) -> Optional[str]:
        return next((n for n in self.names if self.is_time(n)), None)

    @property
    def code(self) -> Optional[str]:
        """Column of three-letter country codes."""
        for name in self.names:
            found = {v for v in self.values(name) if v is not None}
            if found and all(isinstance(v, str) for v in found) and len(found & _iso3()) > 0.6 * len(found):
                return name
        return None

    @property
    def measures(self) -> List[str]:
        """Number columns worth plotting; not years, ids or coordinates."""
        return [n for n in self.names if self.is_numeric(n) and not self.is_time(n) and not _is_id(n) and self.distinct(n) > 1]

    @property
    def main_value(self) -> Optional[str]:
        if "value" in self.names and self.is_numeric("value"):
            return "value"
        return next(iter(self.measures), None) or next((n for n in self.names if self.is_numeric(n) and not self.is_time(n) and not _is_id(n)), None)

    @property
    def main_label(self) -> Optional[str]:
        """A text column with repeats or few values, good for bars."""
        texts = [n for n in self.names if not self.is_numeric(n) and not self.is_time(n) and self.distinct(n) > 1]
        few = [n for n in texts if self.distinct(n) <= max(30, self.length * 0.5)]
        return next(iter(few or texts), None)
