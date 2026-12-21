import math
import numbers
from typing import Iterable, List, Optional, Tuple

from .cleaning import is_missing


def require_number(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{label} must be a number, not {type(value).__name__}.")
    number = float(value)
    if math.isnan(number) or math.isinf(number):
        raise ValueError(f"{label} must be a finite number.")
    return number


def require_positive(value: object, label: str) -> float:
    number = require_number(value, label)
    if number <= 0:
        raise ValueError(f"{label} must be greater than zero.")
    return number


def require_non_negative(value: object, label: str) -> float:
    number = require_number(value, label)
    if number < 0:
        raise ValueError(f"{label} must not be negative.")
    return number


def require_non_zero(value: object, label: str) -> float:
    number = require_number(value, label)
    if number == 0:
        raise ZeroDivisionError(f"{label} must not be zero.")
    return number


def number_or_none(value: object, label: str) -> Optional[float]:
    if is_missing(value):
        return None
    if isinstance(value, str):
        raise TypeError(f"{label} is text ({value!r}); convert the column with to_numeric() first.")
    return require_number(value, label)


def collect_numbers(values: Iterable[object], context: str) -> Tuple[List[float], int]:
    if isinstance(values, (str, bytes)):
        raise TypeError(f"{context}: expected a sequence of numbers, not a string.")
    found: List[float] = []
    missing = 0
    for position, value in enumerate(values, start=1):
        number = number_or_none(value, f"{context}, value {position}")
        if number is None:
            missing += 1
        else:
            found.append(number)
    return found, missing
