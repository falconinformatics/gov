"""Small helpers for drawing: text sizes, round numbers, colours and SVG elements."""

import math
from html import escape
from typing import Any, List, Optional, Sequence, Tuple

WIDTH, HEIGHT = 760, 420
FONT = "Segoe UI, Inter, system-ui, -apple-system, sans-serif"

# Falcon blue leads. The order is checked for colour blindness; do not reorder or extend it.
SERIES = ("#2D76AB", "#D97706", "#16834A", "#9A5BC4", "#C2414B", "#0E9AA7")
RAMP = ("#C3DAEA", "#94BDD9", "#5F9BC5", "#2D76AB", "#12466E")
WARM = ("#F3D3B0", "#E5A25A", "#C26A05")
NEUTRAL, INK, MUTED, GRID, SURFACE = "#E9EDF1", "#1B2B38", "#566878", "#E3E9EE", "#FFFFFF"


def element(tag: str, content: str = "", **attributes: Any) -> str:
    attrs = "".join(f' {k.rstrip("_").replace("_", "-")}="{_attribute(v)}"' for k, v in attributes.items() if v is not None)
    return f"<{tag}{attrs}>{content}</{tag}>" if content else f"<{tag}{attrs}/>"


def _attribute(value: Any) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".") if isinstance(value, float) else escape(str(value), quote=True)


def text(x: float, y: float, words: str, *, size: float = 12, fill: str = MUTED, anchor: str = "start", weight: Optional[int] = None,
         transform: Optional[str] = None) -> str:
    return element("text", escape(words), x=float(x), y=float(y), font_size=size, fill=fill, text_anchor=anchor, font_weight=weight, transform=transform)


def tip(words: str) -> str:
    """Hover text. Browsers show it on their own; the gov page shows it in a nicer box."""
    return f"<title>{escape(words)}</title>"


def text_width(words: str, size: float = 12) -> float:
    """Close enough for layout: average letter widths of a system sans-serif, wide for Asian scripts."""
    return sum(1.0 if ord(ch) > 0x2E80 else 0.3 if ch in "iljtf.,:;'|! " else 0.86 if ch in "mwMW%@" else 0.66 if ch.isupper() else 0.55 for ch in words) * size


def shorten(words: str, width: float, size: float = 12) -> str:
    if text_width(words, size) <= width:
        return words
    while words and text_width(words + "…", size) > width:
        words = words[:-1]
    return words.rstrip() + "…"


def number(value: Optional[float], compact: bool = False) -> str:
    if value is None:
        return "no data"
    size = abs(value)
    if compact and size >= 10_000:
        for limit, letter in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
            if size >= limit * 0.99995:
                return f"{value / limit:.4g}{letter}"
    if size >= 1000 or float(value).is_integer() and size < 1e15:
        return f"{value:,.0f}"
    return "0" if not value else f"{value:,.2f}".rstrip("0").rstrip(".") if size >= 1 else f"{value:.3g}"


def ticks(low: float, high: float, count: int = 5) -> List[float]:
    """Round numbers covering low..high."""
    if high <= low:
        high = low + (abs(low) or 1)
    rough = (high - low) / count
    power = 10 ** math.floor(math.log10(rough))
    step = next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= rough * 0.999)
    first, last = math.floor(low / step + 1e-9), math.ceil(high / step - 1e-9)
    return [round(i * step, 12) for i in range(first, last + 1)]


class Scale:
    """Maps data values to positions."""

    def __init__(self, domain: Tuple[float, float], span: Tuple[float, float]) -> None:
        self.low, self.high = domain
        self.start, self.end = span

    def __call__(self, value: float) -> float:
        width = (self.high - self.low) or 1
        return self.start + (value - self.low) / width * (self.end - self.start)


def legend(items: Sequence[Tuple[str, str]], x: float, y: float, width: float) -> Tuple[str, float]:
    """Swatches with names, wrapping onto new lines. Returns the drawing and its height."""
    out, at, line = [], x, y
    for name, colour in items:
        name = shorten(name, 190)
        needed = 18 + text_width(name) + 16
        if at + needed > x + width and at > x:
            at, line = x, line + 20
        out.append(element("rect", x=at, y=line - 9, width=10, height=10, rx=2.5, fill=colour) + text(at + 16, line, name, fill=INK))
        at += needed
    return "".join(out), line - y + 20 if items else 0


def document(body: str, title: str, subtitle: str, width: float = WIDTH, height: float = HEIGHT) -> str:
    heading = text(16, 28, shorten(title, width - 32, 16), size=16, fill=INK, weight=600)
    if subtitle and subtitle.casefold() != title.casefold():
        heading += text(16, 47, shorten(subtitle, width - 32), size=12)
    return element("svg", element("rect", width=width, height=height, fill=SURFACE) + heading + body, xmlns="http://www.w3.org/2000/svg",
                   viewBox=f"0 0 {width:g} {height:g}", width=width, height=height, font_family=FONT, role="img", aria_label=title)
