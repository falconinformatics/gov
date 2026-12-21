import csv
import os
from typing import List, Optional, Union

from .dataset import Dataset
from .errors import DataFormatError

PathLike = Union[str, "os.PathLike[str]"]

_CANDIDATE_DELIMITERS = ",;\t|"


def read_csv(
    path: PathLike,
    *,
    delimiter: Optional[str] = None,
    encoding: str = "utf-8-sig",
) -> Dataset:
    """Load a CSV file into a Dataset. Every value is kept as stripped text.

    The delimiter is detected when not given. Use to_numeric() to turn
    number columns into numbers.
    """
    if not isinstance(path, (str, os.PathLike)):
        raise TypeError(f"path must be a string or path, not {type(path).__name__}.")
    if delimiter is not None and (not isinstance(delimiter, str) or len(delimiter) != 1):
        raise ValueError("delimiter must be a single character.")
    # utf-8-sig is the default because many portals export from Excel, which
    # prefixes a byte-order mark that would otherwise end up in the first header.
    with open(path, newline="", encoding=encoding) as handle:
        text = handle.read()
    return _parse(text, delimiter or _detect_delimiter(text))


def _detect_delimiter(text: str) -> str:
    header = next((line for line in text.splitlines() if line.strip()), "")
    if not header:
        raise DataFormatError("The file is empty.")
    try:
        return csv.Sniffer().sniff(header, delimiters=_CANDIDATE_DELIMITERS).delimiter
    except csv.Error:
        # A one-column file has no delimiter to find; comma is then harmless.
        return ","


def _parse(text: str, delimiter: str) -> Dataset:
    reader = csv.reader(text.splitlines(), delimiter=delimiter)
    header: Optional[List[str]] = None
    rows: List[List[str]] = []
    for cells in reader:
        # Portals often pad files with blank lines; they carry no data.
        if not any(cell.strip() for cell in cells):
            continue
        cleaned = [cell.strip() for cell in cells]
        if header is None:
            header = cleaned
            continue
        if len(cleaned) != len(header):
            raise DataFormatError(
                f"Line {reader.line_num} has {len(cleaned)} values; the header has {len(header)}."
            )
        rows.append(cleaned)
    if header is None:
        raise DataFormatError("The file is empty.")
    return Dataset(header, rows)
