"""gov's own charts: plain SVG, no other libraries needed.

    gov.chart(data, "line", x="year", y="value", by="country")
"""

import os
from typing import Any, Dict, List, Optional, Tuple, Union

from ..dataset import Dataset
from .columns import Columns
from .kinds import DRAW, KINDS, Request

__all__ = ["KINDS", "Chart", "chart", "suggest"]


class Chart:
    """A finished chart. It shows itself in notebooks; save() writes an SVG file."""

    def __init__(self, svg: str, kind: str, title: str) -> None:
        self.svg, self.kind, self.title = svg, kind, title

    def __repr__(self) -> str:
        return f"Chart({self.kind}: {self.title})"

    def _repr_mimebundle_(self, include: Any = None, exclude: Any = None) -> Dict[str, str]:
        return {"image/svg+xml": self.svg, "text/plain": repr(self)}

    def save(self, path: Union[str, "os.PathLike[str]"]) -> None:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(self.svg)


def chart(data: Dataset, kind: Optional[str] = None, *, x: Optional[str] = None, y: Optional[str] = None, by: Optional[str] = None,
          how: Optional[str] = None, bins: Optional[int] = None, top: int = 15, title: Optional[str] = None,
          size: Optional[Tuple[int, int]] = None) -> Chart:
    """Draw a chart. Leave out the kind or the columns and gov picks sensible ones.

    kind  line, bar, scatter, histogram, box, donut, heatmap, missing or map
    by    column that splits the data into coloured series or boxes
    how   combines rows that share an x: latest, mean, sum, median, min, max or count
    size  width and height, 760 by 420 if left out. Bars, boxes and correlations grow taller when they have many rows
    """
    if not isinstance(data, Dataset):
        raise TypeError(f"data must be a Dataset, not {type(data).__name__}. gov.load() returns one.")
    if not len(data):
        raise ValueError("There are no rows to draw.")
    columns = Columns(data)
    if kind is None:
        kind = suggest(data)[0]["kind"]
    if kind not in DRAW:
        raise ValueError(f"Unknown chart {kind!r}. Choose from: {', '.join(DRAW)}.")
    for name in (x, y, by):
        if name is not None:
            data.column(name)  # raises with suggestions when the name is wrong
    if size is not None and not (len(size) == 2 and 280 <= size[0] <= 4000 and 220 <= size[1] <= 4000):
        raise ValueError("size is a width and a height, such as (1000, 500). The width can be 280 to 4000, the height 220 to 4000.")
    heading = title or getattr(getattr(data, "info", None), "title", "") or ""
    request = Request(columns, x, y, by, how, bins, max(1, top), heading, size)
    svg, final = DRAW[kind](request)
    return Chart(svg, kind, final)


def suggest(data: Dataset) -> List[Dict[str, Any]]:
    """Charts that suit this data, best first, each with the columns to use."""
    c = Columns(data)
    value, time, place, label = c.main_value, c.time, c.code, c.main_label
    out: List[Dict[str, Any]] = []
    if time and value and len(set(c.values(time))) > 2:
        series = next((n for n in (("country" if "country" in c.names else None), label) if n and c.distinct(n) > 1), None)
        out.append({"kind": "line", "x": time, "y": value, "by": series})
    if place and value and c.distinct(place) > 8:
        out.insert(0 if c.distinct(place) > 20 else 1, {"kind": "map", "x": place, "y": value})
    if label and (value or c.distinct(label) < len(data)):
        out.append({"kind": "bar", "x": label, "y": value})
    if value:
        out.append({"kind": "histogram", "x": value})
    numbers = c.measures
    if len(numbers) > 1:
        out.append({"kind": "scatter", "x": numbers[0], "y": numbers[1]})
        out.append({"kind": "heatmap"})
    out.append({"kind": "missing"})
    return out
