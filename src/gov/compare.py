import math
import statistics
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Set, Tuple, TypeVar

from ._validation import collect_numbers, number_or_none
from .dataset import Dataset, Value
from .errors import DataFormatError

K = TypeVar("K")

_AGGREGATIONS: Dict[str, Callable[[Sequence[float]], float]] = {
    "sum": math.fsum,
    "mean": statistics.fmean,
    "median": statistics.median,
    "min": min,
    "max": max,
    "count": len,
}


def aggregate(dataset: Dataset, by: str, value: str, how: str = "sum") -> Dict[Value, Optional[float]]:
    """Combine `value` for each distinct `by` (region, year, category...).

    `how` is one of sum, mean, median, min, max, count. Missing values are
    skipped; a group with none left gives None (0 for count).
    """
    _require_dataset(dataset)
    if how not in _AGGREGATIONS:
        raise ValueError("how must be one of: " + ", ".join(_AGGREGATIONS) + ".")
    groups: Dict[Value, List[Value]] = {}
    for key, cell in zip(dataset.column(by), dataset.column(value)):
        groups.setdefault(key, []).append(cell)
    return {key: _combine(cells, how, f"{value!r} for {key!r}") for key, cells in groups.items()}


def change_between(
    dataset: Dataset,
    *,
    key: str,
    period: str,
    value: str,
    start: Value,
    end: Value,
) -> Dict[Value, Dict[str, Optional[float]]]:
    """Compare `value` between two periods for each `key` (for example each region).

    Each entry has start, end, change and percent_change; any figure that
    cannot be worked out (a missing value, or a zero start) is None.
    """
    _require_dataset(dataset)
    found: Dict[Value, Dict[str, Optional[float]]] = {}
    seen: Set[Tuple[Value, str]] = set()
    rows = zip(dataset.column(key), dataset.column(period), dataset.column(value))
    for row_number, (group, when, cell) in enumerate(rows, start=1):
        slot = "start" if _same_period(when, start) else "end" if _same_period(when, end) else None
        if slot is None:
            continue
        # Summing duplicates would silently double-count, which happens when a
        # published table also carries subtotal rows; make the caller decide.
        if (group, slot) in seen:
            raise DataFormatError(f"More than one row for {group!r} in period {when!r} (row {row_number}).")
        seen.add((group, slot))
        entry = found.setdefault(group, {"start": None, "end": None})
        entry[slot] = number_or_none(cell, f"Column {value!r}, row {row_number}")
    return {group: _with_change(entry) for group, entry in found.items()}


def rank(values: Mapping[K, Optional[float]], *, descending: bool = True) -> List[Tuple[K, float]]:
    """Sort (key, value) pairs by value, largest first by default; None values are left out."""
    if not isinstance(values, Mapping):
        raise TypeError(f"values must be a mapping, not {type(values).__name__}.")
    present = [(key, number) for key, number in values.items() if number is not None]
    return sorted(present, key=lambda pair: pair[1], reverse=descending)


def _combine(cells: Sequence[Value], how: str, context: str) -> Optional[float]:
    found, _ = collect_numbers(cells, context)
    if how == "count":
        return len(found)
    return _AGGREGATIONS[how](found) if found else None


def _with_change(entry: Dict[str, Optional[float]]) -> Dict[str, Optional[float]]:
    first, last = entry["start"], entry["end"]
    change = None if first is None or last is None else last - first
    percent = None if change is None or first == 0 else change * 100 / abs(first)
    return {"start": first, "end": last, "change": change, "percent_change": percent}


def _same_period(cell: Value, wanted: Value) -> bool:
    # CSV files give "2020", callers write 2020, and to_numeric() makes it
    # 2020.0; all three must refer to the same period.
    return cell == wanted or _period_text(cell) == _period_text(wanted)


def _period_text(period: Value) -> str:
    if isinstance(period, float) and period.is_integer():
        return str(int(period))
    return str(period).strip()


def _require_dataset(dataset: object) -> None:
    if not isinstance(dataset, Dataset):
        raise TypeError(f"dataset must be a Dataset, not {type(dataset).__name__}.")
