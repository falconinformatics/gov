"""Notebook files. They are ordinary .ipynb files, so Jupyter and VS Code open them too."""

import json
import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from ..errors import GovError

_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\.|$)", re.IGNORECASE)


class NotebookError(GovError):
    """Raised when a notebook file cannot be found, read or saved."""


class NotebookFolder:
    """The notebooks in one folder: the one gov was started in."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder.resolve()

    def list(self) -> List[Dict[str, Any]]:
        found = [p for p in self.folder.glob("*.ipynb") if p.is_file()]
        return [{"name": p.name, "modified": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds"), "size": p.stat().st_size}
                for p in sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)]

    def create(self, name: str = "Untitled") -> str:
        stem = self._path(name).stem
        n, path = 1, self.folder / f"{stem}.ipynb"
        while path.exists():
            path = self.folder / f"{stem} {n}.ipynb"
            n += 1
        self._write(path, _document([{"cell_type": "code", "source": "", "outputs": [], "execution_count": None}]))
        return path.name

    def read(self, name: str) -> Dict[str, Any]:
        path = self._existing(name)
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
            if document.get("nbformat", 0) < 4 or not isinstance(document["cells"], list):
                raise ValueError
        except (ValueError, KeyError, AttributeError):
            raise NotebookError(f"{path.name} is not a notebook gov can read (it needs format 4 or newer).") from None
        for cell in document["cells"]:
            cell["source"] = _joined(cell.get("source"))
            for output in cell.get("outputs", []):
                if "text" in output:
                    output["text"] = _joined(output["text"])
                data = output.get("data", {})
                for mime in data:
                    if not mime.endswith("json"):
                        data[mime] = _joined(data[mime])
        return {"name": path.name, "cells": document["cells"], "metadata": document.get("metadata", {}), "modified": path.stat().st_mtime}

    def save(self, name: str, cells: List[Dict[str, Any]], metadata: Dict[str, Any]) -> float:
        path = self._existing(name)
        self._write(path, _document(cells, metadata))
        return path.stat().st_mtime

    def rename(self, old: str, new: str) -> str:
        source, target = self._existing(old), self._path(new)
        if target.exists() and target.name.lower() != source.name.lower():
            raise NotebookError(f"There is already a notebook called {target.name}.")
        source.rename(target)
        return target.name

    def delete(self, name: str) -> None:
        """Move to a trash folder beside the notebooks, so a wrong click can be undone."""
        path = self._existing(name)
        trash = self.folder / ".gov-trash"
        trash.mkdir(exist_ok=True)
        path.rename(trash / f"{path.stem} {datetime.now():%Y-%m-%d %H%M%S}.ipynb")

    def _path(self, name: str) -> Path:
        name = name.strip()
        stem = name[:-6] if name.lower().endswith(".ipynb") else name
        stem = stem.strip(" .")
        if not stem or len(stem) > 120 or _BAD.search(stem) or _RESERVED.match(stem):
            raise NotebookError("Choose a name without \\ / : * ? \" < > |")
        return self.folder / f"{stem}.ipynb"

    def _existing(self, name: str) -> Path:
        path = self._path(name)
        if not path.is_file():
            raise NotebookError(f"There is no notebook called {path.name} in {self.folder}.")
        return path

    @staticmethod
    def _write(path: Path, document: Dict[str, Any]) -> None:
        temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
        try:
            temporary.write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            os.replace(temporary, path)
        except OSError as error:
            temporary.unlink(missing_ok=True)
            raise NotebookError(f"Could not save {path.name}: {error.strerror or error}") from None


def _document(cells: List[Dict[str, Any]], metadata: Any = None) -> Dict[str, Any]:
    clean = []
    for cell in cells:
        kind = cell.get("cell_type")
        if kind not in ("code", "markdown", "raw"):
            raise NotebookError(f"Unknown cell type {kind!r}.")
        out = {"cell_type": kind, "id": re.sub(r"[^a-zA-Z0-9_-]", "", str(cell.get("id") or ""))[:64] or uuid.uuid4().hex[:8],
               "metadata": cell.get("metadata") or {}, "source": str(cell.get("source", "")).splitlines(keepends=True)}
        if kind == "code":
            out["outputs"], out["execution_count"] = cell.get("outputs") or [], cell.get("execution_count")
        clean.append(out)
    kernel = {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python"}}
    return {"cells": clean, "metadata": {**kernel, **(metadata or {})}, "nbformat": 4, "nbformat_minor": 5}


def _joined(text: Any) -> str:
    return "".join(text) if isinstance(text, list) else str(text or "")
