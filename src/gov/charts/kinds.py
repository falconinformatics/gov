"""One function per chart. Each returns the SVG and the title it used."""

import math
import statistics
from collections import OrderedDict
from functools import lru_cache
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from ..places import countries, read_data
from .columns import Columns
from .svg import (GRID, HEIGHT, INK, MUTED, NEUTRAL, RAMP, SERIES, SURFACE, WARM, WIDTH, Scale, document, element, legend, number,
                  shorten, text, text_width, ticks, tip)

KINDS: Dict[str, str] = OrderedDict(
    line="Line", bar="Bar", map="World map", scatter="Scatter", histogram="Histogram", box="Box", donut="Donut",
    heatmap="Correlation", missing="Missing values")

_COMBINE: Dict[str, Callable[[Sequence[float]], float]] = {
    "mean": statistics.fmean, "sum": math.fsum, "median": statistics.median, "min": min, "max": max, "count": len, "latest": lambda v: v[-1]}
_HOW_NAMES = {"mean": "average", "sum": "total", "median": "median", "min": "lowest", "max": "highest", "count": "count", "latest": "latest"}
_MAX_POINTS = 4000


class Request(NamedTuple):
    columns: Columns
    x: Optional[str]
    y: Optional[str]
    by: Optional[str]
    how: Optional[str]
    bins: Optional[int]
    top: int
    title: str
    size: Optional[Tuple[int, int]] = None

    @property
    def width(self) -> int:
        return self.size[0] if self.size else WIDTH

    @property
    def height(self) -> int:
        return self.size[1] if self.size else HEIGHT

    def row(self, rows: int, around: int) -> float:
        """Height of one bar with its gap: 26, or less when a size was asked for and the rows would not fit."""
        return min(26.0, max(17.0, (self.height - around) / rows)) if self.size else 26.0


class _Plot:
    """The plotting area with its axes."""

    def __init__(self, r: Request, left: float = 64, right: float = 24, top: float = 66, bottom: float = 46, height: Optional[float] = None) -> None:
        self.left, self.right, self.top, self.bottom = left, r.width - right, top, (height or r.height) - bottom

    def y_axis(self, low: float, high: float) -> Tuple[Scale, str]:
        marks = ticks(low, high, max(3, round((self.bottom - self.top) / 62)))
        scale = Scale((marks[0], marks[-1]), (self.bottom, self.top))
        compact = max(abs(m) for m in marks) >= 10_000
        drawn = "".join(element("line", x1=self.left, x2=self.right, y1=scale(m), y2=scale(m), stroke="#A9B8C4" if m == 0 else GRID)
                        + text(self.left - 8, scale(m) + 4, number(m, compact), anchor="end", size=11) for m in marks)
        return scale, drawn

    def x_axis(self, low: float, high: float, years: bool = False) -> Tuple[Scale, str]:
        marks = ticks(low, high, max(3, round((self.right - self.left) / 96)))
        if years:
            marks = [m for m in marks if float(m).is_integer()]
            scale = Scale((low, high), (self.left + 6, self.right - 6))
            marks = [m for m in marks if low <= m <= high]
        else:
            scale = Scale((marks[0], marks[-1]), (self.left, self.right))
        compact = not years and max(abs(m) for m in marks or [0]) >= 1_000_000
        drawn = "".join(text(scale(m), self.bottom + 18, f"{m:g}" if years else number(m, compact), anchor="middle", size=11) for m in marks)
        return scale, drawn + element("line", x1=self.left, x2=self.right, y1=self.bottom, y2=self.bottom, stroke="#A9B8C4")

    def x_name(self, name: str) -> str:
        return text((self.left + self.right) / 2, self.bottom + 36, shorten(name, 500), anchor="middle", size=11.5)


# ----------------------------------------------------------------- choosing

def _number_column(r: Request, name: Optional[str], role: str = "y") -> str:
    name = name or r.columns.main_value
    if name is None:
        raise ValueError("This table has no number column to draw. Try a bar chart of a text column, which counts rows.")
    if not r.columns.is_numeric(name):
        raise ValueError(f"{name!r} holds text, so it cannot be used as {role}. Number columns: {', '.join(_numeric(r.columns)) or 'none'}.")
    return name


def _numeric(c: Columns) -> List[str]:
    return [n for n in c.names if c.is_numeric(n)]


def _implied_value(c: Columns, x: Optional[str]) -> Optional[str]:
    """What to measure when only a label was chosen: statistics have a value; plain records are counted."""
    return c.main_value if x is None or (c.time and c.code) else None


def _numbers(r: Request, name: str) -> List[float]:
    return [float(v) for v in r.columns.values(name) if v is not None]


def _grouped(r: Request, key: str, value: Optional[str]) -> Tuple[Dict[Any, float], str]:
    """One number per distinct key, and a note saying how rows were combined."""
    c = r.columns
    if value is None:
        counts: Dict[Any, float] = {}
        for item in c.values(key):
            if item is not None:
                counts[item] = counts.get(item, 0) + 1
        return counts, "Number of rows"
    time = c.time if c.time != key else None
    how = r.how or ("latest" if time else "mean")
    if how not in _COMBINE:
        raise ValueError(f"Unknown way to combine rows {how!r}. Choose from: {', '.join(_COMBINE)}.")
    when = c.values(time) if time else [0] * c.length
    groups: Dict[Any, List[Tuple[Any, float]]] = {}
    for item, moment, amount in zip(c.values(key), when, c.values(value)):
        if item is not None and amount is not None and moment is not None:
            groups.setdefault(item, []).append((moment, float(amount)))
    if how == "latest" and time:
        # Several rows can share the latest date (men, women, all): average them rather than pick one at random.
        out, years, mixed = {}, set(), False
        for item, pairs in groups.items():
            newest = max(m for m, _ in pairs)
            amounts = [a for m, a in pairs if m == newest]
            out[item], mixed = statistics.fmean(amounts), mixed or len(amounts) > 1
            years.add(newest)
        span = f"{min(years)}" if len(years) == 1 else f"{min(years)} to {max(years)}, latest for each" if years else ""
        return out, f"{value.capitalize()}, {span}" + (", average of several rows" if mixed else "")
    combined = {item: _COMBINE[how]([a for _, a in pairs]) for item, pairs in groups.items()}
    several = any(len(p) > 1 for p in groups.values())
    return combined, f"{value}, {_HOW_NAMES[how]} per {key}" if several or r.how else value


def _nothing(name: str) -> ValueError:
    return ValueError(f"{name!r} has no values to draw.")


def _span(values: Sequence[float], zero: bool) -> Tuple[float, float]:
    low, high = min(values), max(values)
    if zero or 0 < low < 0.35 * high:
        low, high = min(low, 0), max(high, 0)
    return low, high


# -------------------------------------------------------------------- charts

def line(r: Request) -> Tuple[str, str]:
    c = r.columns
    x = r.x or c.time or next(iter(_numeric(c)), None)
    if x is None:
        raise ValueError("A line chart needs a year, date or number column for x.")
    y = _number_column(r, r.y if r.y else next((m for m in [c.main_value] if m != x), None))
    by = r.by or (None if r.x and r.y else next((n for n in ("country",) if n in c.names and c.distinct(n) > 1), None))
    groups: Dict[str, Dict[Any, List[float]]] = {}
    names = c.values(by) if by else [y] * c.length
    for moment, amount, name in zip(c.values(x), c.values(y), names):
        if moment is not None and amount is not None and name is not None:
            groups.setdefault(str(name), {}).setdefault(moment, []).append(float(amount))
    if not groups:
        raise _nothing(y)
    numeric = c.is_numeric(x)
    if not numeric and len({m for g in groups.values() for m in g}) > 1 and not c.is_time(x):
        raise ValueError(f"{x!r} holds text. Use a bar chart, or choose a year, date or number column for x.")
    combine = r.how if r.how in _COMBINE and r.how != "latest" else "mean"
    mixed = any(len(v) > 1 for g in groups.values() for v in g.values())
    # The series that are largest at the end are the ones people look for.
    order = sorted(groups, key=lambda n: -_COMBINE[combine](groups[n][max(groups[n])]))
    shown = sorted(order[:len(SERIES)], key=list(groups).index)
    moments = sorted({m for n in shown for m in groups[n]})
    place = {m: float(m) if numeric else float(i) for i, m in enumerate(moments)}
    series = {n: [(m, _COMBINE[combine](groups[n][m])) for m in sorted(groups[n])] for n in shown}
    notes = [y if by and y != "value" else ""]
    if mixed:
        notes.append(f"{_HOW_NAMES[combine]} of the rows for each {x}")
    if len(order) > len(shown):
        notes.append(f"{len(shown)} largest of {len(order)} shown")
    key, key_height = legend([(n, SERIES[i]) for i, n in enumerate(shown)] if len(shown) > 1 else [], 16, 72, r.width - 32)
    plot = _Plot(r, top=72 + key_height)
    low, high = _span([v for s in series.values() for _, v in s], zero=False)
    sy, axis_y = plot.y_axis(low, high)
    if numeric:
        sx, axis_x = plot.x_axis(min(place.values()), max(place.values()), years=c.is_time(x) or all(p.is_integer() for p in place.values()))
    else:
        sx = Scale((0, max(len(moments) - 1, 1)), (plot.left + 6, plot.right - 6))
        step = max(1, math.ceil(len(moments) * (text_width(str(moments[0])[:10], 11) + 18) / (plot.right - plot.left)))
        axis_x = "".join(text(sx(i), plot.bottom + 18, str(moments[i])[:10], anchor="middle", size=11) for i in range(0, len(moments), step))
    marks = []
    for i, name in enumerate(shown):
        points = [(sx(place[m]), sy(v)) for m, v in series[name]]
        marks.append(element("path", d="M" + "L".join(f"{px:.1f} {py:.1f}" for px, py in points), fill="none", stroke=SERIES[i],
                             stroke_width=2, stroke_linejoin="round", stroke_linecap="round"))
        end = points[-1]
        marks.append(element("circle", cx=end[0], cy=end[1], r=4, fill=SERIES[i], stroke=SURFACE, stroke_width=2))
        if len(points) * len(shown) <= _MAX_POINTS:
            for (px, py), (m, v) in zip(points, series[name]):
                label = f"{name}\n{m}: {number(v)}" if by else f"{m}: {number(v)}"
                marks.append(element("circle", tip(label), class_="hit", cx=px, cy=py, r=7, fill=SERIES[i], fill_opacity=0))
    title = r.title or f"{y} by {x}"
    return document(axis_y + axis_x + key + "".join(marks), title, ", ".join(n for n in notes if n), r.width, r.height), title


def bar(r: Request) -> Tuple[str, str]:
    c = r.columns
    x = r.x or c.main_label or c.names[0]
    y = r.y or (None if r.how == "count" else _implied_value(c, r.x))
    if y is not None and r.how != "count":
        y = _number_column(r, y)
    groups, note = _grouped(r, x, None if r.how == "count" else y)
    if not groups:
        raise _nothing(x)
    title = r.title or (f"{y} by {x}" if y else f"Rows by {x}")
    if c.is_time(x):
        return _columns(r, sorted(groups.items())[-60:], title, note, x), title
    order = sorted(groups.items(), key=lambda item: -item[1])
    shown = order[:r.top]
    if len(order) > len(shown):
        note += f", top {len(shown)} of {len(order):,}"
    names = [shorten(str(k), 210) for k, _ in shown]
    left = 28 + max(text_width(n) for n in names)
    row = r.row(len(shown), 94)
    height = 84 + row * len(shown) + 10
    low, high = min(0.0, min(v for _, v in shown)), max(0.0, max(v for _, v in shown))
    scale = Scale((low, high), (left + (60 if low < 0 else 0), r.width - 86))
    marks = []
    for i, ((key, value), name) in enumerate(zip(shown, names)):
        top, start, end = 70 + row * i, scale(0), scale(value)
        marks.append(element("g", tip(f"{key}\n{number(value)}") + element("rect", x=0, y=top - 3, width=r.width, height=row, fill="none", pointer_events="all")
                             + element("path", d=_rounded(start, end, top, row - 6), fill=SERIES[0]), class_="mark")
                     + text(left - 12, top + row / 2 + 1, name, anchor="end", fill=INK)
                     + text(end + (6 if value >= 0 else -6), top + row / 2 + 1, number(value, True), anchor="start" if value >= 0 else "end", fill=INK))
    marks.append(element("line", x1=scale(0), x2=scale(0), y1=64, y2=height - 18, stroke="#A9B8C4"))
    return document("".join(marks), title, note, r.width, height), title


def _rounded(start: float, end: float, top: float, height: float, radius: float = 4) -> str:
    """A horizontal bar, square at the baseline and rounded at its end."""
    way = 1 if end >= start else -1
    r = min(radius, abs(end - start))
    return (f"M{start:.1f} {top:.1f}H{end - way * r:.1f}Q{end:.1f} {top:.1f} {end:.1f} {top + r:.1f}V{top + height - r:.1f}"
            f"Q{end:.1f} {top + height:.1f} {end - way * r:.1f} {top + height:.1f}H{start:.1f}Z")


def _columns(r: Request, items: Sequence[Tuple[Any, float]], title: str, note: str, x: str) -> str:
    plot = _Plot(r)
    sy, axis = plot.y_axis(min(0.0, min(v for _, v in items)), max(0.0, max(v for _, v in items)))
    slot = (plot.right - plot.left) / len(items)
    thick = min(24.0, slot - 2)
    every = max(1, math.ceil((text_width(str(items[0][0])[:10], 11) + 12) / slot))
    marks = []
    for i, (key, value) in enumerate(items):
        middle, base, end = plot.left + slot * (i + 0.5), sy(0), sy(value)
        curve = min(4.0, abs(base - end), thick / 2)
        way = 1 if end <= base else -1
        d = (f"M{middle - thick / 2:.1f} {base:.1f}V{end + way * curve:.1f}Q{middle - thick / 2:.1f} {end:.1f} {middle - thick / 2 + curve:.1f} {end:.1f}"
             f"H{middle + thick / 2 - curve:.1f}Q{middle + thick / 2:.1f} {end:.1f} {middle + thick / 2:.1f} {end + way * curve:.1f}V{base:.1f}Z")
        marks.append(element("path", tip(f"{key}\n{number(value)}"), d=d, fill=SERIES[0], class_="mark"))
        if (len(items) - 1 - i) % every == 0:
            marks.append(text(middle, plot.bottom + 18, str(key)[:10], anchor="middle", size=11))
    return document(axis + "".join(marks) + plot.x_name(x), title, note, r.width, r.height)


def scatter(r: Request) -> Tuple[str, str]:
    c = r.columns
    choices = c.measures if len(c.measures) > 1 else _numeric(c)  # with one measure, show it against the year
    x = _number_column(r, r.x or next((n for n in choices if n != r.y), None), "x")
    y = _number_column(r, r.y or next((n for n in choices if n != x), None))
    names = c.values(r.by) if r.by else [None] * c.length
    label = c.main_label
    labels = c.values(label) if label else [None] * c.length
    points = [(float(a), float(b), n, t) for a, b, n, t in zip(c.values(x), c.values(y), names, labels) if a is not None and b is not None]
    if not points:
        raise ValueError(f"No row has both {x!r} and {y!r}.")
    note = f"{len(points):,} rows"
    if len(points) > _MAX_POINTS:
        points = points[::math.ceil(len(points) / _MAX_POINTS)]
        note += f", {len(points):,} shown"
    groups: List[Any] = sorted({p[2] for p in points if p[2] is not None}, key=lambda n: -sum(p[2] == n for p in points)) if r.by else []
    colours = {n: SERIES[i] for i, n in enumerate(groups[:3])}
    items = [(str(n), colour) for n, colour in colours.items()] + ([("Other", "#9AA8B4")] if len(groups) > 3 else [])
    key, key_height = legend(items if len(groups) > 1 else [], 16, 72, r.width - 32)
    plot = _Plot(r, top=72 + key_height)
    sy, axis_y = plot.y_axis(*_span([p[1] for p in points], False))
    sx, axis_x = plot.x_axis(*_span([p[0] for p in points], False))
    marks = [element("circle", tip("\n".join(str(t) for t in (word, name if name != word else None, f"{x}: {number(a)}", f"{y}: {number(b)}") if t)),
                     cx=sx(a), cy=sy(b), r=4 if len(points) < 800 else 3, fill=colours.get(name, SERIES[0] if not r.by else "#9AA8B4"), fill_opacity=0.72,
                     stroke=SURFACE, class_="mark") for a, b, name, word in points]
    title = r.title or f"{y} against {x}"
    return document(axis_y + axis_x + key + "".join(marks) + plot.x_name(x), title, f"{y} against {x}, {note}", r.width, r.height), title


def histogram(r: Request) -> Tuple[str, str]:
    x = _number_column(r, r.x or r.y, "x")
    values = _numbers(r, x)
    if not values:
        raise _nothing(x)
    low, high = min(values), max(values)
    count = r.bins or min(30, max(5, math.ceil(math.log2(len(values)) + 1)))
    edges = ticks(low, high, count) if low < high else [low - 0.5, low + 0.5]
    step = edges[1] - edges[0]
    if edges[-1] <= high and low < high:
        edges.append(edges[-1] + step)
    totals = [0] * (len(edges) - 1)
    for v in values:
        totals[min(int((v - edges[0]) / step + 1e-9), len(totals) - 1)] += 1
    plot = _Plot(r)
    sy, axis_y = plot.y_axis(0, max(totals))
    sx = Scale((edges[0], edges[-1]), (plot.left, plot.right))
    marks = "".join(element("rect", tip(f"{number(a)} to {number(b)}\n{n:,} rows"), x=sx(a) + 1, y=sy(n), width=max(sx(b) - sx(a) - 2, 1),
                            height=plot.bottom - sy(n), fill=SERIES[0], class_="mark") for a, b, n in zip(edges, edges[1:], totals) if n)
    every = max(1, math.ceil(len(edges) / 9))
    axis_x = "".join(text(sx(e), plot.bottom + 18, number(e, True), anchor="middle", size=11) for e in edges[::every])
    middle = statistics.median(values)
    marks += (element("line", x1=sx(middle), x2=sx(middle), y1=plot.top - 4, y2=plot.bottom, stroke=MUTED, stroke_width=1.5, stroke_dasharray="6 4")
              + text(sx(middle) + (6 if sx(middle) < r.width - 160 else -6), plot.top + 4, f"Median {number(middle)}", anchor="start" if sx(middle) < r.width - 160 else "end", fill=INK))
    title = r.title or f"Spread of {x}"
    return document(axis_y + axis_x + marks + plot.x_name(x), title, f"Rows for each range of {x}, {len(values):,} values", r.width, r.height), title


def box(r: Request) -> Tuple[str, str]:
    c = r.columns
    y = _number_column(r, r.y or (r.x if r.x and c.is_numeric(r.x) and not r.by else None))
    by = r.by or (r.x if r.x and r.x != y else None)
    groups: Dict[str, List[float]] = {}
    for name, value in zip(c.values(by) if by else [y] * c.length, c.values(y)):
        if name is not None and value is not None:
            groups.setdefault(str(name), []).append(float(value))
    if not groups:
        raise _nothing(y)
    order = sorted(groups, key=lambda n: -len(groups[n]))[:min(r.top, 12)]
    order.sort(key=lambda n: -statistics.median(groups[n]))
    left = 28 + max(text_width(shorten(n, 200)) for n in order)
    height = 124 + 40 * len(order)
    plot = _Plot(r, left=left, height=height)
    sx, axis = plot.x_axis(*_span([v for n in order for v in groups[n]], False))
    marks = [axis]
    for i, name in enumerate(order):
        values = sorted(groups[name])
        q1, q2, q3 = statistics.quantiles(values, n=4, method="inclusive") if len(values) > 1 else (values[0],) * 3
        reach = 1.5 * (q3 - q1)
        inside = [v for v in values if q1 - reach <= v <= q3 + reach]
        outside = [v for v in values if not q1 - reach <= v <= q3 + reach]
        middle = plot.top + 40 * i + 20
        marks.append(text(left - 12, middle + 4, shorten(name, 200), anchor="end", fill=INK))
        label = f"{name}\nMedian {number(q2)}\nMiddle half {number(q1)} to {number(q3)}\nUsual range {number(inside[0])} to {number(inside[-1])}\n{len(values):,} values"
        marks.append(element("g", tip(label) + element("line", x1=sx(inside[0]), x2=sx(inside[-1]), y1=middle, y2=middle, stroke=MUTED, stroke_width=1.5)
                             + element("rect", x=sx(q1), y=middle - 11, width=max(sx(q3) - sx(q1), 2), height=22, rx=4, fill=RAMP[1])
                             + element("line", x1=sx(q2), x2=sx(q2), y1=middle - 11, y2=middle + 11, stroke=RAMP[4], stroke_width=2.5), class_="mark"))
        step = max(1, len(outside) // 150)
        marks += [element("circle", tip(f"{name}\n{number(v)}"), cx=sx(v), cy=middle, r=3, fill=SERIES[0], fill_opacity=0.55, class_="mark") for v in outside[::step]]
    title = r.title or (f"{y} by {by}" if by else f"Spread of {y}")
    note = f"{y}: box is the middle half, line is the median, dots are unusual values"
    if len(groups) > len(order):
        note += f", {len(order)} of {len(groups)} groups"
    return document("".join(marks) + plot.x_name(y), title, note, r.width, height), title


def donut(r: Request) -> Tuple[str, str]:
    c = r.columns
    x = r.x or c.main_label
    if x is None:
        raise ValueError("A donut needs a column of names or groups.")
    y = _number_column(r, r.y) if r.y else _implied_value(c, r.x)
    if r.how is None and y and not c.time:
        r = r._replace(how="sum")
    groups, note = _grouped(r, x, y)
    parts = sorted(((str(k), v) for k, v in groups.items() if v), key=lambda item: -item[1])
    if not parts:
        raise _nothing(x)
    if any(v < 0 for _, v in parts):
        raise ValueError(f"{y!r} has negative values, which a donut cannot show. Try a bar chart.")
    shown = parts[:5] + ([(f"Other ({len(parts) - 5})", math.fsum(v for _, v in parts[5:]))] if len(parts) > 6 else parts[5:6])
    whole = math.fsum(v for _, v in shown)
    colours = [*SERIES[:5], "#9AA8B4" if len(parts) > 6 else SERIES[5]]
    cx, cy, outer, inner, angle = 215.0, 240.0, 150.0, 92.0, -math.pi / 2
    marks = []
    for i, (name, value) in enumerate(shown):
        share = value / whole
        turn = min(share, 0.99999) * 2 * math.pi
        a, b = angle, angle + turn
        large = int(turn > math.pi)
        d = (f"M{cx + outer * math.cos(a):.2f} {cy + outer * math.sin(a):.2f}A{outer} {outer} 0 {large} 1 {cx + outer * math.cos(b):.2f} {cy + outer * math.sin(b):.2f}"
             f"L{cx + inner * math.cos(b):.2f} {cy + inner * math.sin(b):.2f}A{inner} {inner} 0 {large} 0 {cx + inner * math.cos(a):.2f} {cy + inner * math.sin(a):.2f}Z")
        marks.append(element("path", tip(f"{name}\n{number(value)} ({share:.1%})"), d=d, fill=colours[i], stroke=SURFACE, stroke_width=2, class_="mark"))
        row = cy - 17 * len(shown) + 34 * i + 14
        marks.append(element("rect", x=420, y=row - 10, width=12, height=12, rx=3, fill=colours[i]) + text(442, row, shorten(name, 200, 13), size=13, fill=INK)
                     + text(WIDTH - 24, row, f"{share:.1%}", size=13, fill=INK, anchor="end", weight=600))
        angle = b
    marks.append(text(cx, cy + 4, number(whole, True), size=24, fill=INK, anchor="middle", weight=600) + text(cx, cy + 24, "total", anchor="middle"))
    title = r.title or f"Share of {y or 'rows'} by {x}"
    return document("".join(marks), title, note), title


def heatmap(r: Request) -> Tuple[str, str]:
    c = r.columns
    names = (c.measures or _numeric(c))[:12]
    if len(names) < 2:
        raise ValueError("A correlation chart needs at least two number columns.")
    left = 28 + max(text_width(shorten(n, 170), 11.5) for n in names)
    cell_w, cell_h = min((r.width - left - 24) / len(names), 110), 34
    height = 96 + cell_h * len(names) + 30
    marks = []
    for i, a in enumerate(names):
        marks.append(text(left - 10, 98 + cell_h * i + 21, shorten(a, 170, 11.5), anchor="end", fill=INK, size=11.5))
        marks.append(text(left + cell_w * (i + 0.5), 88, shorten(a, cell_w - 6, 11), anchor="middle", size=11))
        for j, b in enumerate(names):
            value = 1.0 if i == j else _correlation(c.values(a), c.values(b))
            x, y = left + cell_w * j, 98.0 + cell_h * i
            fill = NEUTRAL if value is None or abs(value) < 0.1 else (RAMP[1:] if value > 0 else WARM)[min(int(abs(value) * (4 if value > 0 else 3)), 3 if value > 0 else 2)]
            words = "not enough data" if value is None else f"{value:.2f}"
            marks.append(element("rect", tip(f"{a} and {b}\n{words}"), x=x + 1, y=y + 1, width=cell_w - 2, height=cell_h - 2, rx=3, fill=fill, class_="mark"))
            if value is not None and cell_w > 34:
                marks.append(text(x + cell_w / 2, y + 21, words, anchor="middle", size=11.5,
                                  fill="#FFFFFF" if fill in (RAMP[3], RAMP[4], WARM[2]) else INK))
    title = r.title or "How the number columns move together"
    return document("".join(marks), title, "Correlation: 1 rises together (blue), -1 moves opposite (orange), 0 no link", r.width, height), title


def _correlation(a: Sequence[Any], b: Sequence[Any]) -> Optional[float]:
    pairs = [(float(p), float(q)) for p, q in zip(a, b) if p is not None and q is not None]
    if len(pairs) < 3:
        return None
    mean_a, mean_b = statistics.fmean(p for p, _ in pairs), statistics.fmean(q for _, q in pairs)
    top = math.fsum((p - mean_a) * (q - mean_b) for p, q in pairs)
    size = math.sqrt(math.fsum((p - mean_a) ** 2 for p, _ in pairs) * math.fsum((q - mean_b) ** 2 for _, q in pairs))
    return top / size if size else None


def missing(r: Request) -> Tuple[str, str]:
    c = r.columns
    counts = [(name, sum(v is None for v in c.values(name))) for name in c.names]
    counts.sort(key=lambda item: -item[1])
    shown = counts[:20]
    left = 28 + max(text_width(shorten(n, 210)) for n, _ in shown)
    row = r.row(len(shown), 92)
    height = 84 + row * len(shown) + 8
    width = r.width - 120 - left
    marks = []
    for i, (name, empty) in enumerate(shown):
        top, share = 70 + row * i, empty / c.length
        words = "complete" if not empty else f"{share:.1%}" if share >= 0.001 else "<0.1%"
        marks.append(element("g", tip(f"{name}\n{empty:,} of {c.length:,} rows are empty") + element("rect", x=left, y=top, width=width, height=row - 6, rx=4, fill=NEUTRAL)
                             + (element("rect", x=left, y=top, width=max(width * share, 2), height=row - 6, rx=4, fill=SERIES[1]) if empty else ""), class_="mark")
                     + text(left - 12, top + row / 2 + 1, shorten(name, 210), anchor="end", fill=INK) + text(left + width + 10, top + row / 2 + 1, words, fill=INK))
    title = r.title or "Missing values"
    gaps = sum(1 for _, n in counts if n)
    note = f"Share of empty cells in each column, {gaps} of {len(counts)} columns have gaps" if gaps else f"No gaps: all {len(counts)} columns are complete"
    return document("".join(marks), title, note, r.width, height), title


@lru_cache(maxsize=None)
def _world() -> Dict[str, Any]:
    return read_data("world.json")


def world_map(r: Request) -> Tuple[str, str]:
    c = r.columns
    x = r.x or c.code
    if x is None:
        raise ValueError("A world map needs a column of three-letter country codes, such as IND.")
    y = _number_column(r, r.y)
    groups, note = _grouped(r, x, y)
    known = {country.iso3: country.name for country in countries()}
    groups = {k: v for k, v in groups.items() if k in known}
    if not groups:
        raise ValueError(f"{x!r} has no three-letter country codes with a value.")
    ranked = sorted(groups.values())
    # Equal-sized groups, so one giant country does not turn the rest of the map pale.
    limits = sorted({ranked[min(len(ranked) * i // 5, len(ranked) - 1)] for i in range(1, 5)})

    def colour(value: float) -> str:
        step = sum(value >= limit for limit in limits)
        return RAMP[step + (len(RAMP) - 1 - len(limits))]
    height = r.height if r.size else HEIGHT + 44
    world, scale = _world(), min((r.width - 32) / 1000, (height - 108) / 487)
    marks = []
    for code, path in world["paths"].items():
        value = groups.get(code)
        marks.append(element("path", tip(f"{known.get(code, code)}\n{number(value)}"), d=path, fill=NEUTRAL if value is None else colour(value),
                             stroke=SURFACE, stroke_width=0.6, class_="mark"))
    for code, (dx, dy) in world["dots"].items():
        if code in groups:
            marks.append(element("circle", tip(f"{known[code]}\n{number(groups[code])}"), cx=dx, cy=dy, r=3.6, fill=colour(groups[code]), stroke=SURFACE, stroke_width=0.8, class_="mark"))
    steps = [ranked[0], *limits, ranked[-1]]
    names = [(f"{number(a, True)} to {number(b, True)}", RAMP[i + (len(RAMP) - 1 - len(limits))]) for i, (a, b) in enumerate(zip(steps, steps[1:]))]
    key, _ = legend([*names, ("No data", NEUTRAL)], 16, height - 24, r.width - 32)
    title = r.title or f"{y} around the world"
    return document(element("g", "".join(marks), transform=f"translate({(r.width - 1000 * scale) / 2:.1f} 62) scale({scale:.4f})") + key, title, note, r.width, height), title


DRAW: Dict[str, Callable[[Request], Tuple[str, str]]] = {
    "line": line, "bar": bar, "map": world_map, "scatter": scatter, "histogram": histogram, "box": box, "donut": donut,
    "heatmap": heatmap, "missing": missing}
