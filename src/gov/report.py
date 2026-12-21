import numbers
from typing import Dict, List, Mapping, Optional, Sequence

from .cleaning import is_missing
from .dataset import Dataset
from .stats import describe

Summary = Dict[str, Dict[str, Optional[float]]]

_FIELDS = ("count", "missing", "mean", "median", "min", "max", "stdev")
_HEADINGS = ("Column", "Count", "Missing", "Mean", "Median", "Min", "Max", "Std dev")


def summarize(dataset: Dataset, columns: Optional[Sequence[str]] = None) -> Summary:
    """describe() for each named column, or for every numeric column if none are named."""
    if not isinstance(dataset, Dataset):
        raise TypeError(f"dataset must be a Dataset, not {type(dataset).__name__}.")
    if isinstance(columns, str):
        raise TypeError("columns must be a sequence of names, not a single string.")
    chosen = list(columns) if columns is not None else _numeric_columns(dataset)
    summary: Summary = {}
    for column in chosen:
        try:
            summary[column] = describe(dataset.column(column))
        except TypeError as error:
            raise TypeError(f"Column {column!r}: {error}") from None
    return summary


def format_summary(summary: Mapping[str, Mapping[str, Optional[float]]]) -> str:
    """Render a summarize() result as a plain-text table."""
    if not summary:
        return "No numeric columns to summarise."
    table = [list(_HEADINGS)]
    table.extend([name] + [_format_cell(stats.get(field)) for field in _FIELDS] for name, stats in summary.items())
    widths = [max(len(row[i]) for row in table) for i in range(len(_HEADINGS))]
    lines = [_format_row(row, widths) for row in table]
    lines.insert(1, "  ".join("-" * width for width in widths))
    return "\n".join(lines)


def report(dataset: Dataset, columns: Optional[Sequence[str]] = None) -> str:
    """A short text report: the dataset's size followed by the summary table."""
    summary = summarize(dataset, columns)
    size = f"{len(dataset):,} rows x {len(dataset.columns)} columns"
    return f"{size}\n\n{format_summary(summary)}"


def _numeric_columns(dataset: Dataset) -> List[str]:
    return [column for column in dataset.columns if _is_numeric(dataset.column(column))]


def _is_numeric(values: Sequence[object]) -> bool:
    present = [value for value in values if not is_missing(value)]
    return bool(present) and all(
        isinstance(value, numbers.Real) and not isinstance(value, bool) for value in present
    )


def _format_cell(value: Optional[float]) -> str:
    if value is None:
        return "-"
    if isinstance(value, int):
        return f"{value:,}"
    return f"{value:,.2f}"


def _format_row(cells: Sequence[str], widths: Sequence[int]) -> str:
    # Column names read best left-aligned; figures line up when right-aligned.
    first = cells[0].ljust(widths[0])
    rest = (cell.rjust(width) for cell, width in zip(cells[1:], widths[1:]))
    return "  ".join([first, *rest])
