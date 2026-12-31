"""Starts, feeds and stops the Python processes behind open notebooks."""

import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Dict, Iterator, List

from ..errors import GovError


class KernelError(GovError):
    """Raised when a notebook's Python process cannot take a request."""


class Kernel:
    """One Python process. It remembers variables between cells until it is restarted."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._running = threading.Lock()
        self._start()

    def _start(self) -> None:
        flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {"start_new_session": True}
        # Let the process import the same gov, even when it runs from a source checkout.
        path = os.pathsep.join(p for p in (str(Path(__file__).resolve().parents[2]), os.environ.get("PYTHONPATH")) if p)
        self._process = subprocess.Popen(
            [sys.executable, "-u", "-m", "gov.notebook.worker"], cwd=self._folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, encoding="utf-8", env={**os.environ, "PYTHONPATH": path, "PYTHONIOENCODING": "utf-8"}, **flags)  # type: ignore[call-overload]

    @property
    def busy(self) -> bool:
        return self._running.locked()

    def execute(self, code: str) -> Iterator[Dict[str, Any]]:
        """Run a cell and yield its output as it appears. The last message has type "done"."""
        if not self._running.acquire(timeout=2):  # a restart takes a moment
            raise KernelError("Another cell is still running.")
        try:
            process = self._process
            if process.poll() is not None:
                self._start()
                process = self._process
            self._send(process, type="execute", code=code)
            assert process.stdout is not None
            for line in process.stdout:
                message = json.loads(line)
                if message["type"] == "ready":
                    continue
                yield message
                if message["type"] == "done":
                    return
            yield {"type": "error", "ename": "Restarted", "evalue": "Python stopped, so earlier variables are gone. Run the cells above again.", "traceback": []}
            yield {"type": "done", "count": None, "ok": False}
        finally:
            self._running.release()

    @staticmethod
    def _send(process: "subprocess.Popen[str]", **message: Any) -> None:
        try:
            assert process.stdin is not None
            process.stdin.write(json.dumps(message) + "\n")
            process.stdin.flush()
        except (OSError, ValueError):
            raise KernelError("Python stopped. Restart it and run the cells again.") from None

    def interrupt(self) -> None:
        if self.busy:
            self._send(self._process, type="interrupt")

    def restart(self) -> None:
        self.stop()
        with self._running:  # the run that was cut off finishes first
            self._start()

    def stop(self) -> None:
        self._process.kill()
        self._process.wait(5)


class Kernels:
    """The running kernels, by notebook name."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._kernels: Dict[str, Kernel] = {}
        self._lock = threading.Lock()

    def get(self, name: str) -> Kernel:
        with self._lock:
            if name not in self._kernels:
                self._kernels[name] = Kernel(self._folder)
            return self._kernels[name]

    def running(self) -> List[str]:
        return list(self._kernels)

    def rename(self, old: str, new: str) -> None:
        with self._lock:
            if old in self._kernels:
                self._kernels[new] = self._kernels.pop(old)

    def stop(self, name: str) -> None:
        with self._lock:
            kernel = self._kernels.pop(name, None)
        if kernel:
            kernel.stop()

    def stop_all(self) -> None:
        for name in self.running():
            self.stop(name)
