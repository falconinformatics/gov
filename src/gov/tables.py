"""Turn whatever a portal publishes (CSV, Excel, JSON, GeoJSON, zipped files) into a table."""

import csv
import io
import json
import math
import re
import zipfile
from datetime import datetime, timedelta
from statistics import median
from typing import Any, Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple
from xml.etree import ElementTree

from .cleaning import MISSING_MARKERS
from .dataset import Value
from .errors import DataFormatError

#: Formats gov can open, best first.
READABLE = ("CSV", "TSV", "XLSX", "JSON", "GEOJSON", "ZIP", "TXT")
MAX_ROWS = 300_000
_MAX_UNZIPPED = 400 * 1024 * 1024

_NUMBER = re.compile(r"[-+]?(?:\d{1,3}(?:,\d{2,3})*,\d{3}|\d+)?(?:\.\d+)?(?:[eE][-+]?\d+)?")
_CODE = re.compile(r"[-+]?0\d")  # 007 and 0123 are codes, not numbers


class Table(NamedTuple):
    columns: List[str]
    rows: List[List[Value]]
    #: Rows in the file; larger than len(rows) when the file was cut at MAX_ROWS.
    total: int


def normal_format(name: Optional[str], url: str = "") -> str:
    """Portals write "csv", ".CSV", "text/csv"... Give all of them one name."""
    text = (name or "").upper().strip(" .")
    if "GEOJSON" in text or "GEO+JSON" in text:
        return "GEOJSON"
    if "SPREADSHEETML" in text or "XLSX" in text:
        return "XLSX"
    if "MS-EXCEL" in text:
        text = "XLS"
    for known in ("CSV", "TSV", "XLS", "JSON", "ZIP", "PDF", "HTML", "XML", "KML", "SHP"):
        if known in re.split(r"[^A-Z]+", text):
            return known
    if not text:
        ending = re.search(r"\.(csv|tsv|xlsx|xls|json|geojson|zip|pdf|xml|kml)(?:$|\?)", url, re.IGNORECASE)
        text = ending.group(1).upper() if ending else ""
    return text[:12]


def read_table(body: bytes, name: str = "the file") -> Table:
    """Read a downloaded file. The content decides the format, because portal labels are often wrong."""
    start = body[:512].lstrip(b"\xef\xbb\xbf \r\n\t")
    if not start:
        raise DataFormatError(f"{name} is empty.")
    if body[:2] == b"PK":
        return _read_archive(body, name)
    if body[:4] == b"\xd0\xcf\x11\xe0":
        return _read_old_excel(body, name)
    if body[:4] == b"%PDF":
        raise DataFormatError(f"{name} is a PDF, which has no table to open. Open it on the portal instead.")
    if re.match(rb"<(!doctype html|html|head)", start, re.IGNORECASE):
        raise DataFormatError(f"{name} is a web page, not a data file. Open it on the portal instead.")
    if start[:1] == b"<":
        raise DataFormatError(f"{name} is an XML file, which gov cannot open as a table yet.")
    if start[:1] in (b"{", b"["):
        return _read_json(body, name)
    return _from_grid(_csv_grid(_decode(body)), name)


# --------------------------------------------------------------------- text

def _decode(body: bytes) -> str:
    if body[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return body.decode("utf-16", "replace")
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return body.decode(encoding)
        except UnicodeDecodeError:
            continue
    return body.decode("latin-1")


def _csv_grid(text: str) -> Iterable[List[str]]:
    csv.field_size_limit(10_000_000)
    sample = [line for line in text[:20000].splitlines() if line.strip()][:30]
    # The right delimiter splits most lines, and splits them into the same number of cells.
    best, best_score = ",", 0.0
    for delimiter in ",;\t|":
        widths = [len(row) for row in csv.reader(sample, delimiter=delimiter)]
        common = max(set(widths), key=widths.count) if widths else 1
        score = (common - 1) * widths.count(common) if common > 1 else 0
        if score > best_score:
            best, best_score = delimiter, score
    return csv.reader(io.StringIO(text, newline=""), delimiter=best)


# --------------------------------------------------------------------- json

def _read_json(body: bytes, name: str) -> Table:
    text = _decode(body)
    try:
        value = json.loads(text)
    except ValueError:
        try:  # one JSON object per line
            value = [json.loads(line) for line in text.splitlines() if line.strip()]
        except ValueError:
            raise DataFormatError(f"{name} is not valid JSON.") from None
    records = _find_records(value)
    if not records:
        raise DataFormatError(f"{name} is JSON, but it does not hold a table.")
    return records_table([_flatten(r) for r in records[:MAX_ROWS]], len(records))


def _find_records(value: Any, depth: int = 0) -> List[Dict[str, Any]]:
    if isinstance(value, dict) and value.get("type") == "FeatureCollection":
        return [_feature(f) for f in value.get("features") or []]
    if isinstance(value, list):
        if value and all(isinstance(item, dict) for item in value[:50]):
            return [item for item in value if isinstance(item, dict)]
        if len(value) > 1 and all(isinstance(item, list) for item in value) and all(isinstance(c, str) for c in value[0]):
            return [dict(zip(value[0], item)) for item in value[1:]]
        candidates: Iterable[Any] = value
    elif isinstance(value, dict):
        candidates = value.values()
    else:
        return []
    if depth > 3:
        return []
    return max((_find_records(c, depth + 1) for c in candidates if isinstance(c, (dict, list))), key=len, default=[])


def _feature(feature: Dict[str, Any]) -> Dict[str, Any]:
    record = dict(feature.get("properties") or {})
    geometry = feature.get("geometry") or {}
    if geometry.get("type") == "Point" and len(geometry.get("coordinates") or []) >= 2:
        record.setdefault("longitude", geometry["coordinates"][0])
        record.setdefault("latitude", geometry["coordinates"][1])
    return record


def _flatten(record: Dict[str, Any], prefix: str = "") -> Dict[str, Any]:
    flat: Dict[str, Any] = {}
    for key, value in record.items():
        if isinstance(value, dict) and len(prefix) < 60:
            flat.update(_flatten(value, f"{prefix}{key}."))
        else:
            flat[prefix + str(key)] = json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value
    return flat


def records_table(records: Sequence[Dict[str, Any]], total: Optional[int] = None) -> Table:
    columns = list(dict.fromkeys(key for record in records for key in record))
    if not columns:
        raise DataFormatError("The table has no columns.")
    rows = [[_plain(record.get(c)) for c in columns] for record in records]
    return Table(_unique(columns), _typed(rows, len(columns)), len(records) if total is None else total)


def _plain(value: Any) -> Value:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None or isinstance(value, (str, int, float)) and not isinstance(value, bool):
        return value
    return "yes" if value is True else "no" if value is False else str(value)


# ------------------------------------------------------------- zip and Excel

def _read_archive(body: bytes, name: str) -> Table:
    try:
        archive = zipfile.ZipFile(io.BytesIO(body))
        members = [m for m in archive.infolist() if not m.is_dir()]
        names = {m.filename for m in members}
        if "xl/workbook.xml" in names:
            if sum(m.file_size for m in members) > _MAX_UNZIPPED:
                raise DataFormatError(f"{name} is too large to open.")
            return _from_grid(_Workbook(archive).grid(), name)
        inside = [m for m in members if re.search(r"\.(csv|tsv|txt|json|geojson|xlsx)$", m.filename, re.IGNORECASE)
                  and not re.search(r"metadata|readme|__MACOSX", m.filename, re.IGNORECASE)]
        if not inside:
            raise DataFormatError(f"{name} is a zip file with no table inside.")
        largest = max(inside, key=lambda m: m.file_size)
        if largest.file_size > _MAX_UNZIPPED:
            raise DataFormatError(f"{largest.filename} is too large to open.")
        return read_table(archive.read(largest), largest.filename)
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, RuntimeError, NotImplementedError):
        raise DataFormatError(f"{name} is damaged or protected, so it cannot be opened.") from None


def _read_old_excel(body: bytes, name: str) -> Table:
    try:
        import xlrd  # type: ignore[import-not-found]
    except ImportError:
        raise DataFormatError(f"{name} is an old Excel file (.xls). Install support with: pip install gov[xls]") from None
    try:
        book = xlrd.open_workbook(file_contents=body)
    except Exception as error:
        raise DataFormatError(f"{name} could not be read: {error}") from None
    sheet = max(book.sheets(), key=lambda s: s.nrows * s.ncols)
    return _from_grid((sheet.row_values(i) for i in range(sheet.nrows)), name)


class _Workbook:
    """Just enough of the .xlsx format to read the values of one sheet."""

    _MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    _STRICT = "{http://purl.oclc.org/ooxml/spreadsheetml/main}"
    _EPOCH = datetime(1899, 12, 30)

    def __init__(self, archive: zipfile.ZipFile) -> None:
        self.archive = archive
        self.names = set(archive.namelist())
        self.strings = self._shared_strings()
        self.date_styles = self._date_styles()

    def grid(self) -> Iterable[List[Value]]:
        sheets = [m for m in self.archive.infolist() if re.fullmatch(r"xl/worksheets/[^/]+\.xml", m.filename)]
        if not sheets:
            raise DataFormatError("This Excel file has no sheets.")
        # Cover sheets are small; the data is in the largest one.
        yield from self._sheet(max(sheets, key=lambda m: m.file_size).filename)

    def _parse(self, name: str) -> Iterable[ElementTree.Element]:
        with self.archive.open(name) as handle:
            for _, element in ElementTree.iterparse(handle):
                element.tag = element.tag.replace(self._STRICT, self._MAIN)
                yield element

    def _shared_strings(self) -> List[str]:
        if "xl/sharedStrings.xml" not in self.names:
            return []
        out = []
        for element in self._parse("xl/sharedStrings.xml"):
            if element.tag == self._MAIN + "si":
                # Skip rPh: phonetic guides in Japanese files repeat the text.
                parts = [t.text or "" for child in element if not child.tag.endswith("}rPh") for t in child.iter() if t.tag.endswith("}t")]
                out.append("".join(parts))
                element.clear()
        return out

    def _date_styles(self) -> Dict[int, bool]:
        if "xl/styles.xml" not in self.names:
            return {}
        custom, styles = {}, {}
        for element in self._parse("xl/styles.xml"):
            if element.tag == self._MAIN + "numFmt":
                code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", element.get("formatCode", "")).lower()
                custom[int(element.get("numFmtId", 0))] = bool(re.search(r"[yd]", code))
            elif element.tag == self._MAIN + "cellXfs":
                for i, xf in enumerate(element):
                    number = int(xf.get("numFmtId", 0))
                    styles[i] = custom.get(number, 14 <= number <= 17 or number == 22)
        return styles

    def _sheet(self, name: str) -> Iterable[List[Value]]:
        for element in self._parse(name):
            if element.tag != self._MAIN + "row":
                continue
            cells: List[Value] = []
            for cell in element:
                column = self._column(cell.get("r"), len(cells))
                if column > 5000:
                    break
                cells.extend([None] * (column - len(cells)))
                cells.append(self._value(cell))
            element.clear()
            yield cells

    @staticmethod
    def _column(reference: Optional[str], fallback: int) -> int:
        number = 0
        for ch in reference or "":
            if not ch.isalpha():
                break
            number = number * 26 + ord(ch.upper()) - 64
        return number - 1 if number else fallback

    def _value(self, cell: ElementTree.Element) -> Value:
        kind = cell.get("t")
        if kind == "inlineStr":
            return "".join(t.text or "" for t in cell.iter() if t.tag.endswith("}t"))
        text = next((c.text for c in cell if c.tag.endswith("}v")), None)
        if text is None or kind == "e":
            return None
        if kind == "s":
            return self.strings[int(text)] if int(text) < len(self.strings) else None
        if kind == "b":
            return "yes" if text == "1" else "no"
        if kind in ("str", "d"):
            return text
        number = float(text)
        if self.date_styles.get(int(cell.get("s", 0))) and 0 < number < 2958466:
            moment = self._EPOCH + timedelta(days=number)
            return moment.strftime("%Y-%m-%d") if number == int(number) else moment.strftime("%Y-%m-%d %H:%M")
        return int(number) if number.is_integer() and abs(number) < 1e15 else number


# -------------------------------------------------------- from cells to table

def _from_grid(grid: Iterable[Sequence[Any]], name: str) -> Table:
    rows: List[List[Any]] = []
    total = 0
    for cells in grid:
        cleaned = [c.strip() if isinstance(c, str) else c for c in cells]
        if not any(c not in (None, "") for c in cleaned):
            continue
        total += 1
        if len(rows) <= MAX_ROWS:
            rows.append(cleaned)
    if not rows:
        raise DataFormatError(f"{name} has no data in it.")
    header_at = _header_row(rows)
    header, body = rows[header_at], rows[header_at + 1:]
    width = max([len(header)] + [len(r) for r in body])
    # Columns that are blank from top to bottom are spreadsheet padding.
    used = [i for i in range(width) if (i < len(header) and header[i] not in (None, "")) or any(i < len(r) and r[i] not in (None, "") for r in body)]
    columns = _unique([str(header[i]) if i < len(header) and header[i] not in (None, "") else f"column_{n}" for n, i in enumerate(used, 1)])
    aligned = [[r[i] if i < len(r) else None for i in used] for r in body[:MAX_ROWS]]
    return Table(columns, _typed(aligned, len(used)), total - header_at - 1)


def _header_row(rows: List[List[Any]]) -> int:
    """Index of the header. Titles and notes above it fill only a cell or two."""
    filled = [sum(c not in (None, "") for c in row) for row in rows[:60]]
    enough = max(1, 0.6 * median(filled))
    return next((i for i, count in enumerate(filled[:25]) if count >= enough), 0)


def _unique(names: Sequence[str]) -> List[str]:
    out: List[str] = []
    seen = set()
    for name in names:
        name = re.sub(r"\s+", " ", str(name)).strip() or "column"
        candidate, n = name, 2
        while candidate in seen:
            candidate, n = f"{name}_{n}", n + 1
        seen.add(candidate)
        out.append(candidate)
    return out


def _typed(rows: List[List[Value]], width: int) -> List[List[Value]]:
    """Make a column numeric when every value in it is a number; otherwise leave it exactly as published."""
    for i in range(width):
        converted: List[Tuple[int, Value]] = []
        numbers = 0
        for position, row in enumerate(rows):
            value = row[i]
            if isinstance(value, str):
                text = value.strip()
                if text.lower() in MISSING_MARKERS:
                    converted.append((position, None))
                    continue
                if not text[-1:].isdigit() and not text.endswith(".") or _CODE.match(text) or not _NUMBER.fullmatch(text):
                    break
                number = float(text.replace(",", ""))
                numbers += 1
                converted.append((position, int(number) if number.is_integer() and "." not in text and abs(number) < 1e15 else number))
            elif value is not None:
                numbers += 1
        else:
            if numbers:
                for position, value in converted:
                    rows[position][i] = value
                continue
        for row in rows:
            if row[i] == "":
                row[i] = None
    return rows
