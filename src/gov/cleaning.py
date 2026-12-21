import math
import numbers
from typing import List, Optional

from .dataset import Dataset, Value
from .errors import DataFormatError

# Placeholders that open data portals use instead of a number:
# ".." (World Bank, ABS), ":" (Eurostat), "x" (suppressed, e.g. Statistics
# Canada), "-" and "--" (nil or not available in many national tables).
MISSING_MARKERS = frozenset({"", "na", "n/a", "nan", "null", "none", "-", "--", "..", "...", ":", "x"})

_DECIMAL_MARKS = (".", ",")
_ERROR_MODES = ("raise", "missing")


def is_missing(value: object) -> bool:
    """True for None, NaN, and text that portals use to mean "no value"."""
    if value is None:
        return True
    if isinstance(value, float):
        return math.isnan(value)
    if isinstance(value, str):
        return value.strip().lower() in MISSING_MARKERS
    return False


def parse_number(value: Value, *, decimal: str = ".") -> Optional[float]:
    """Read one value as a number, or None if it is missing.

    Understands thousands separators ("1,204,500"), a trailing percent sign
    ("12.5%" gives 12.5), and accounting negatives ("(300)" gives -300.0).
    Pass decimal="," for files that write 1.234,5.
    """
    if decimal not in _DECIMAL_MARKS:
        raise ValueError('decimal must be "." or ",".')
    if is_missing(value):
        return None
    if isinstance(value, bool):
        raise TypeError("A boolean is not a number.")
    if isinstance(value, numbers.Real):
        return _finite(float(value), repr(value))
    if not isinstance(value, str):
        raise TypeError(f"Cannot read a {type(value).__name__} as a number.")
    return _parse_text(value.strip(), decimal)


def to_numeric(
    dataset: Dataset,
    *columns: str,
    decimal: str = ".",
    errors: str = "raise",
) -> Dataset:
    """Return a Dataset with the named columns converted to numbers.

    Missing markers become None. With errors="missing", values that cannot be
    read become None instead of raising DataFormatError.
    """
    if not isinstance(dataset, Dataset):
        raise TypeError(f"dataset must be a Dataset, not {type(dataset).__name__}.")
    if not columns:
        raise ValueError("to_numeric() needs at least one column name.")
    if errors not in _ERROR_MODES:
        raise ValueError('errors must be "raise" or "missing".')
    for column in columns:
        values = _convert_column(dataset.column(column), column, decimal, errors)
        dataset = dataset.with_column(column, values)
    return dataset


def drop_missing(dataset: Dataset, *columns: str) -> Dataset:
    """Return the rows with no missing value in the named columns (all columns if none given)."""
    if not isinstance(dataset, Dataset):
        raise TypeError(f"dataset must be a Dataset, not {type(dataset).__name__}.")
    checked = list(columns) if columns else dataset.columns
    for column in checked:
        dataset.column(column)
    return dataset.filter(lambda row: not any(is_missing(row[column]) for column in checked))


def _convert_column(values: List[Value], column: str, decimal: str, errors: str) -> List[Optional[float]]:
    converted: List[Optional[float]] = []
    for row_number, value in enumerate(values, start=1):
        try:
            converted.append(parse_number(value, decimal=decimal))
        except DataFormatError as error:
            if errors == "missing":
                converted.append(None)
                continue
            raise DataFormatError(f"Column {column!r}, row {row_number}: {error}") from None
    return converted


def _parse_text(text: str, decimal: str) -> float:
    original = text
    negative = text.startswith("(") and text.endswith(")")
    if negative:
        text = text[1:-1].strip()
    # The percent sign is dropped, not divided out: "12.5%" stays 12.5 so it
    # matches the figure printed in the source table.
    if text.endswith("%"):
        text = text[:-1].strip()
    thousands = "," if decimal == "." else "."
    for separator in (thousands, " ", "\u00a0"):
        text = text.replace(separator, "")
    if decimal == ",":
        text = text.replace(",", ".")
    try:
        number = float(text)
    except ValueError:
        raise DataFormatError(f"Cannot read {original!r} as a number.") from None
    number = _finite(number, repr(original))
    return -number if negative else number


def _finite(number: float, shown: str) -> float:
    if math.isinf(number) or math.isnan(number):
        raise DataFormatError(f"{shown} is not a finite number.")
    return number
