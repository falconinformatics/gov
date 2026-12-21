import math
import statistics
from collections import Counter
from typing import Dict, Hashable, Iterable, Optional

from ._validation import collect_numbers, require_number, require_non_zero
from .cleaning import is_missing

Number = float


def describe(values: Iterable[object]) -> Dict[str, Optional[float]]:
    """Descriptive statistics for numbers; missing values are counted, not used.

    Returns count, missing, sum, mean, median, min, max and stdev (sample
    standard deviation, None with fewer than two values).
    """
    found, missing = collect_numbers(values, "describe()")
    if not found:
        return {"count": 0, "missing": missing, "sum": None, "mean": None,
                "median": None, "min": None, "max": None, "stdev": None}
    return {
        "count": len(found),
        "missing": missing,
        "sum": math.fsum(found),
        "mean": statistics.fmean(found),
        "median": statistics.median(found),
        "min": min(found),
        "max": max(found),
        "stdev": statistics.stdev(found) if len(found) > 1 else None,
    }


def frequency(values: Iterable[Hashable]) -> Dict[Hashable, int]:
    """Count each distinct non-missing value, most common first."""
    if isinstance(values, (str, bytes)):
        raise TypeError("frequency() expects a sequence of values, not a string.")
    return dict(Counter(value for value in values if not is_missing(value)).most_common())


def distribution(values: Iterable[Hashable]) -> Dict[Hashable, float]:
    """Share of each distinct non-missing value as a percentage, most common first."""
    counts = frequency(values)
    total = sum(counts.values())
    return {value: count * 100 / total for value, count in counts.items()}


def percentage(part: Number, whole: Number) -> float:
    """`part` as a percentage of `whole`."""
    return require_number(part, "part") * 100 / require_non_zero(whole, "whole")


def ratio(numerator: Number, denominator: Number) -> float:
    """`numerator` divided by `denominator`."""
    return require_number(numerator, "numerator") / require_non_zero(denominator, "denominator")


def percent_change(old: Number, new: Number) -> float:
    """Change from `old` to `new` as a percentage of `old`."""
    old_value = require_non_zero(old, "old")
    # abs() keeps the sign meaningful when the starting value is negative,
    # e.g. a deficit shrinking from -200 to -100 is a +50% change.
    return (require_number(new, "new") - old_value) * 100 / abs(old_value)
