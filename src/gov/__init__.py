"""GOV: tools for preparing and analysing government open data."""

from .cleaning import MISSING_MARKERS, drop_missing, is_missing, parse_number, to_numeric
from .compare import aggregate, change_between, rank
from .dataset import Dataset
from .errors import ColumnNotFoundError, DataFormatError, GovError
from .indicators import (
    average_household_size,
    cagr,
    dependency_ratio,
    per_capita,
    rate_per,
    sex_ratio,
    unemployment_rate,
)
from .readers import read_csv
from .report import format_summary, report, summarize
from .stats import describe, distribution, frequency, percent_change, percentage, ratio

__all__ = [
    "MISSING_MARKERS",
    "ColumnNotFoundError",
    "DataFormatError",
    "Dataset",
    "GovError",
    "aggregate",
    "average_household_size",
    "cagr",
    "change_between",
    "dependency_ratio",
    "describe",
    "distribution",
    "drop_missing",
    "format_summary",
    "frequency",
    "is_missing",
    "parse_number",
    "per_capita",
    "percent_change",
    "percentage",
    "rank",
    "rate_per",
    "ratio",
    "read_csv",
    "report",
    "sex_ratio",
    "summarize",
    "to_numeric",
    "unemployment_rate",
]

__version__ = "0.0.1"
