"""Runs notebook code. Started by kernel.py as its own process, one per open notebook.

Requests arrive on stdin and replies leave on a private copy of stdout, one JSON object
per line, so anything the user's code prints cannot get mixed up with them.
"""

import _thread
import ast
import base64
import io
import json
import linecache
import os
import queue
import sys
import threading
import traceback
from typing import Any, Dict, Optional

_MIMES = (("_repr_svg_", "image/svg+xml"), ("_repr_png_", "image/png"), ("_repr_jpeg_", "image/jpeg"), ("_repr_html_", "text/html"),
          ("_repr_markdown_", "text/markdown"))
_MAX_TEXT = 200_000


class _Stream(io.TextIOBase):
    """Stands in for sys.stdout and sys.stderr."""

    encoding = "utf-8"

    def __init__(self, worker: "Worker", name: str) -> None:
        self._worker, self._name = worker, name

    def writable(self) -> bool:
        return True

    def write(self, text: str) -> int:
        if not isinstance(text, str):
            raise TypeError(f"write() argument must be str, not {type(text).__name__}")
        if text:
            self._worker.stream(self._name, text)
        return len(text)


class Worker:
    def __init__(self) -> None:
        self._out = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
        # Programs started by the user's code inherit these; send their output nowhere instead of into the replies.
        quiet = os.open(os.devnull, os.O_WRONLY)
        os.dup2(quiet, 1)
        self._lock = threading.Lock()
        self._jobs: "queue.Queue[Optional[Dict[str, Any]]]" = queue.Queue()
        self._busy = False
        self._printed = 0
        self.count = 0
        self.space: Dict[str, Any] = {"__name__": "__main__", "__builtins__": __builtins__, "display": self.display}

    def send(self, **message: Any) -> None:
        with self._lock:
            self._out.write(json.dumps(message, ensure_ascii=False, default=str) + "\n")
            self._out.flush()

    def stream(self, name: str, text: str) -> None:
        room = _MAX_TEXT - self._printed
        self._printed += len(text)
        if room > 0:
            self.send(type="stream", name=name, text=text[:room] + ("\n… output is too long, the rest is not shown\n" if len(text) > room else ""))

    def display(self, *values: Any) -> None:
        """Show values in the notebook, like the last line of a cell."""
        for value in values:
            self.send(type="display", data=_bundle(value))

    def listen(self) -> None:
        for line in io.TextIOWrapper(sys.__stdin__.buffer, encoding="utf-8"):
            message = json.loads(line)
            if message["type"] == "interrupt":
                if self._busy:
                    _thread.interrupt_main()
            else:
                self._jobs.put(message)
        os._exit(0)  # the server has gone

    def run(self) -> None:
        sys.stdout, sys.stderr = _Stream(self, "stdout"), _Stream(self, "stderr")
        sys.stdin = io.StringIO()
        _builtins().input = _no_input
        threading.Thread(target=self.listen, daemon=True).start()
        exec("import gov", self.space)
        self.send(type="ready")
        while True:
            try:
                job = self._jobs.get(timeout=0.5)  # wakes up regularly so Ctrl+C style interrupts get through
            except queue.Empty:
                continue
            except KeyboardInterrupt:
                continue
            if job:
                self.execute(job["code"])

    def execute(self, code: str) -> None:
        self.count += 1
        self._printed = 0
        name = f"<cell {self.count}>"
        linecache.cache[name] = (len(code), None, [line + "\n" for line in code.splitlines()], name)
        failed = None
        try:
            self._busy = True
            tree = ast.parse(code, name)
            last = tree.body.pop() if tree.body and isinstance(tree.body[-1], ast.Expr) else None
            exec(compile(tree, name, "exec"), self.space)
            if last is not None:
                value = eval(compile(ast.Expression(last.value), name, "eval"), self.space)
                if value is not None and not code.rstrip().endswith(";"):
                    self.space["_"] = value
                    self.send(type="result", data=_bundle(value))
        except KeyboardInterrupt:
            failed = {"ename": "Stopped", "evalue": "You stopped this cell.", "traceback": []}
        except SystemExit:
            failed = {"ename": "SystemExit", "evalue": "The cell asked Python to exit. The notebook keeps running.", "traceback": []}
        except BaseException as error:  # noqa: BLE001 - whatever the user's code raises belongs in the notebook
            failed = _describe(error)
        finally:
            self._busy = False
        if failed:
            self.send(type="error", **failed)
        self.send(type="done", count=self.count, ok=not failed)


def _describe(error: BaseException) -> Dict[str, Any]:
    shown = traceback.TracebackException.from_exception(error)
    # The first frames are this file running the cell; the user only needs their own.
    while shown.stack and not shown.stack[0].filename.startswith("<cell"):
        del shown.stack[0]
    return {"ename": type(error).__name__, "evalue": str(error), "traceback": "".join(shown.format()).splitlines()}


def _bundle(value: Any) -> Dict[str, Any]:
    """Every way a value can show itself; the page picks the richest it supports."""
    data: Dict[str, Any] = {}
    if not isinstance(value, type):
        full = getattr(value, "_repr_mimebundle_", None)
        if callable(full):
            try:
                made = full()
                data.update(made[0] if isinstance(made, tuple) else made or {})
            except Exception:  # noqa: BLE001 - a broken display method must not hide the value
                pass
        for method, mime in _MIMES:
            draw = getattr(value, method, None)
            if mime in data or not callable(draw):
                continue
            try:
                made = draw()
            except Exception:  # noqa: BLE001
                continue
            if made:
                data[mime] = base64.b64encode(made).decode("ascii") if isinstance(made, bytes) else made
    if "text/plain" not in data:
        try:
            data["text/plain"] = repr(value)[:_MAX_TEXT]
        except Exception as error:  # noqa: BLE001
            data["text/plain"] = f"<{type(value).__name__} that cannot be shown: {error}>"
    return data


def _no_input(prompt: object = "") -> str:
    raise RuntimeError("input() is not available in a gov notebook. Put the value in the cell instead.")


def _builtins() -> Any:
    import builtins
    return builtins


if __name__ == "__main__":
    Worker().run()
