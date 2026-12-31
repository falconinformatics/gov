import difflib
from typing import Callable, Dict, Iterable, Iterator, List, Mapping, Sequence, Tuple, Union

from .errors import ColumnNotFoundError, DataFormatError

Value = Union[str, int, float, None]
Row = Dict[str, Value]

_MAX_SUGGESTIONS = 3


class Dataset:
    """An immutable table of named columns. Every operation returns a new Dataset."""

    __slots__ = ("_columns", "_rows")

    def __init__(self, columns: Sequence[str], rows: Iterable[Sequence[Value]] = ()) -> None:
        self._columns: Tuple[str, ...] = _validate_columns(columns)
        self._rows: Tuple[Tuple[Value, ...], ...] = _validate_rows(rows, len(self._columns))

    @classmethod
    def from_records(cls, records: Iterable[Mapping[str, Value]]) -> "Dataset":
        """Build a Dataset from dicts; a key missing from a record becomes None."""
        materialised = list(records)
        columns: List[str] = []
        for position, record in enumerate(materialised, start=1):
            if not isinstance(record, Mapping):
                raise TypeError(f"Record {position} must be a mapping, not {type(record).__name__}.")
            columns.extend(key for key in record if key not in columns)
        rows = [[record.get(column) for column in columns] for record in materialised]
        return cls(columns, rows)

    @property
    def columns(self) -> List[str]:
        return list(self._columns)

    @property
    def rows(self) -> List[Row]:
        return list(self)

    def __len__(self) -> int:
        return len(self._rows)

    def __iter__(self) -> Iterator[Row]:
        for row in self._rows:
            yield dict(zip(self._columns, row))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Dataset):
            return NotImplemented
        return self._columns == other._columns and self._rows == other._rows

    def __repr__(self) -> str:
        return f"Dataset({len(self)} rows, columns={list(self._columns)})"

    def _repr_mimebundle_(self, include: object = None, exclude: object = None) -> Dict[str, object]:
        """Show as a table in gov and Jupyter notebooks."""
        from .display import PREVIEW_ROWS, table_bundle

        total = max(len(self), getattr(self, "total_rows", 0))
        return table_bundle(self._columns, self._rows[:PREVIEW_ROWS], total, repr(self))

    def column(self, name: str) -> List[Value]:
        """Return every value of one column, in row order."""
        index = self._index(name)
        return [row[index] for row in self._rows]

    def head(self, count: int = 5) -> "Dataset":
        """Return the first `count` rows."""
        if isinstance(count, bool) or not isinstance(count, int):
            raise TypeError(f"count must be an int, not {type(count).__name__}.")
        if count < 0:
            raise ValueError("count must not be negative.")
        return Dataset(self._columns, self._rows[:count])

    def select(self, *names: str) -> "Dataset":
        """Return a Dataset with only the named columns, in the order given."""
        if not names:
            raise ValueError("select() needs at least one column name.")
        indexes = [self._index(name) for name in names]
        return Dataset(names, ([row[i] for i in indexes] for row in self._rows))

    def filter(self, predicate: Callable[[Row], bool]) -> "Dataset":
        """Return the rows for which `predicate(row_dict)` is true."""
        if not callable(predicate):
            raise TypeError("predicate must be callable.")
        kept = (row for row in self._rows if predicate(dict(zip(self._columns, row))))
        return Dataset(self._columns, kept)

    def where(self, column: str, value: Value) -> "Dataset":
        """Return the rows whose `column` equals `value`."""
        index = self._index(column)
        return Dataset(self._columns, (row for row in self._rows if row[index] == value))

    def with_column(self, name: str, values: Sequence[Value]) -> "Dataset":
        """Return a Dataset with `name` replaced by `values`, or appended if it is new."""
        values = list(values)
        if len(values) != len(self._rows):
            raise ValueError(f"Got {len(values)} values for {len(self._rows)} rows.")
        if name in self._columns:
            index = self._columns.index(name)
            rows = (row[:index] + (new,) + row[index + 1 :] for row, new in zip(self._rows, values))
            return Dataset(self._columns, rows)
        return Dataset(self._columns + (name,), (row + (new,) for row, new in zip(self._rows, values)))

    def _index(self, name: str) -> int:
        if not isinstance(name, str):
            raise TypeError(f"Column name must be a string, not {type(name).__name__}.")
        try:
            return self._columns.index(name)
        except ValueError:
            suggestions = difflib.get_close_matches(name, self._columns, n=_MAX_SUGGESTIONS)
            raise ColumnNotFoundError(name, suggestions) from None


def _validate_columns(columns: Sequence[str]) -> Tuple[str, ...]:
    if isinstance(columns, str):
        raise TypeError("columns must be a sequence of names, not a single string.")
    names = tuple(columns)
    if not names:
        raise ValueError("A dataset needs at least one column.")
    for position, name in enumerate(names, start=1):
        if not isinstance(name, str):
            raise TypeError(f"Column {position} name must be a string, not {type(name).__name__}.")
        if not name.strip():
            raise DataFormatError(f"Column {position} has an empty name.")
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        raise DataFormatError("Duplicate column names: " + ", ".join(duplicates) + ".")
    return names


def _validate_rows(rows: Iterable[Sequence[Value]], width: int) -> Tuple[Tuple[Value, ...], ...]:
    validated = []
    for position, row in enumerate(rows, start=1):
        if isinstance(row, (str, bytes)):
            raise TypeError(f"Row {position} must be a sequence of values, not a string.")
        values = tuple(row)
        if len(values) != width:
            raise DataFormatError(f"Row {position} has {len(values)} values; expected {width}.")
        validated.append(values)
    return tuple(validated)
