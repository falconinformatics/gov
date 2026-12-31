"""How tables appear in a notebook: rich in gov, plain HTML in Jupyter, text elsewhere."""

from html import escape
from typing import Any, Dict, Sequence

TABLE_MIME = "application/vnd.gov.table+json"
PREVIEW_ROWS = 200
_HTML_ROWS = 20


def table_bundle(columns: Sequence[str], rows: Sequence[Sequence[Any]], total: int, text: str) -> Dict[str, Any]:
    head = "".join(f"<th>{escape(c)}</th>" for c in columns)
    body = "".join("<tr>" + "".join(f"<td>{escape('' if v is None else str(v))}</td>" for v in row) + "</tr>" for row in rows[:_HTML_ROWS])
    html = f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table><p>{total:,} rows × {len(columns)} columns</p>"
    return {"text/plain": text, "text/html": html,
            TABLE_MIME: {"columns": list(columns), "rows": [list(r) for r in rows], "total": total}}
