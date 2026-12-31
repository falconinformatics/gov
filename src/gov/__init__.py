"""GOV: find, open, chart and analyse government open data from anywhere in the world."""

from .catalog import OpenDataset, SearchResults, info, load, search, sources
from .charts import Chart, chart
from .cleaning import MISSING_MARKERS, drop_missing, is_missing, parse_number, to_numeric
from .compare import aggregate, change_between, rank
from .dataset import Dataset
from .errors import ColumnNotFoundError, DataFormatError, GovError, PlaceNotFoundError, SourceError
from .indicators import (
    average_household_size,
    cagr,
    dependency_ratio,
    per_capita,
    rate_per,
    sex_ratio,
    unemployment_rate,
)
from .places import cities, countries, states
from .readers import read_csv
from .report import format_summary, report, summarize
from .settings import set_key
from .sources import DatasetInfo
from .stats import describe, distribution, frequency, percent_change, percentage, ratio

__all__ = [
    "Chart",
    "ColumnNotFoundError",
    "DataFormatError",
    "Dataset",
    "DatasetInfo",
    "GovError",
    "MISSING_MARKERS",
    "OpenDataset",
    "PlaceNotFoundError",
    "SearchResults",
    "SourceError",
    "aggregate",
    "average_household_size",
    "cagr",
    "change_between",
    "chart",
    "cities",
    "countries",
    "dependency_ratio",
    "describe",
    "distribution",
    "drop_missing",
    "format_summary",
    "frequency",
    "info",
    "is_missing",
    "load",
    "parse_number",
    "per_capita",
    "percent_change",
    "percentage",
    "rank",
    "rate_per",
    "ratio",
    "read_csv",
    "report",
    "search",
    "set_key",
    "sex_ratio",
    "sources",
    "states",
    "summarize",
    "to_numeric",
    "unemployment_rate",
]

__version__ = "0.0.2"
