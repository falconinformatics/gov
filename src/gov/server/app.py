"""HTTP layer: who may talk to the server, static files, and JSON in and out.

Notebooks run code, so like Jupyter this server only listens on this computer and
only answers a browser that was opened with the secret token.
"""

import hmac
import json
import mimetypes
import secrets
import socket
import sys
import threading
import traceback
import urllib.parse
import webbrowser
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import Any, Dict, Iterator, Optional, Union

from .._paths import home
from ..errors import GovError
from ..notebook.files import NotebookFolder
from ..notebook.kernel import Kernels
from ..store import Store
from .api import ROUTES, Download, Request, SetSession

_HOSTS = ("127.0.0.1", "localhost")
_MAX_BODY = 64 * 1024 * 1024
_TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8",
          ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2"}
_POLICY = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-src 'self' data:; "
           "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


class _Fields(Dict[str, Any]):
    """What the page sent. A missing field is the caller's mistake, not a crash."""

    def __missing__(self, name: str) -> Any:
        raise GovError(f"The request is missing {name!r}.")


class GovServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"  # on Windows this would let two servers share a port

    def __init__(self, port: int, folder: Path, token: Optional[str] = None) -> None:
        super().__init__(("127.0.0.1", port), _Handler)
        self.port = self.server_address[1]
        self.token = token or secrets.token_urlsafe(24)
        self.folder = NotebookFolder(folder)
        self.kernels = Kernels(self.folder.folder)
        self.store = Store(home() / "gov.sqlite")
        self.static = resources.files("gov.server").joinpath("static")

    @property
    def address(self) -> str:
        return f"http://localhost:{self.port}/"

    @property
    def private_address(self) -> str:
        return f"{self.address}?token={self.token}"

    def close(self) -> None:
        self.kernels.stop_all()
        self.server_close()

    def handle_error(self, request: Any, client_address: Any) -> None:
        if not isinstance(sys.exc_info()[1], ConnectionError):  # a closed tab is not an error
            super().handle_error(request, client_address)


class _Handler(BaseHTTPRequestHandler):
    server: GovServer
    protocol_version = "HTTP/1.1"
    server_version = "gov"
    sys_version = ""

    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")

    def log_message(self, format: str, *args: Any) -> None:
        pass  # request logs would print the token

    # ------------------------------------------------------------- security
    def _host_is_local(self) -> bool:
        """Refuse other host names, which a hostile site could point at this computer."""
        name, _, port = self.headers.get("Host", "").partition(":")
        return name in _HOSTS and port == str(self.server.port)

    def _cookie(self, name: str) -> Optional[str]:
        try:
            jar = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        found = jar.get(f"{name}-{self.server.port}")
        return found.value if found else None

    def _set_cookie(self, name: str, value: str, days: int) -> None:
        self.send_header("Set-Cookie", f"{name}-{self.server.port}={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={days * 86400}")

    def _token_matches(self, given: Optional[str]) -> bool:
        return bool(given) and hmac.compare_digest(str(given).encode(), self.server.token.encode())

    def _same_site(self) -> bool:
        origin = self.headers.get("Origin")
        allowed = {f"http://{host}:{self.server.port}" for host in _HOSTS}
        return origin in allowed and self.headers.get("Content-Type", "").startswith("application/json")

    # -------------------------------------------------------------- routing
    def _handle(self, method: str) -> None:
        length = int(self.headers.get("Content-Length") or 0) if (self.headers.get("Content-Length") or "0").isdigit() else -1
        if not 0 <= length <= _MAX_BODY or self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            return self._json({"error": "The request is too large."}, 413)
        body = self.rfile.read(length)
        if not self._host_is_local():
            return self._json({"error": "gov only answers on this computer."}, 403)
        parts = urllib.parse.urlsplit(self.path)
        query = _Fields(urllib.parse.parse_qsl(parts.query))
        if method == "GET" and parts.path == "/" and self._token_matches(query.get("token")):
            return self._welcome()
        if not self._token_matches(self._cookie("gov")):
            return self._locked(parts.path)
        if parts.path.startswith("/api/"):
            return self._api(method, parts.path[5:], query, body)
        if method == "GET":
            return self._static(parts.path)
        return self._json({"error": "Not found."}, 404)

    def _welcome(self) -> None:
        """Trade the token in the address for a cookie, then drop it from the address bar."""
        self.send_response(303)
        self._set_cookie("gov", self.server.token, 30)
        self.send_header("Location", "/")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _locked(self, path: str) -> None:
        if path.startswith("/api/"):
            return self._json({"error": "gov was restarted. Open the new address shown in the terminal.", "locked": True}, 401)
        self._bytes(self.server.static.joinpath("locked.html").read_bytes(), _TYPES[".html"], 401)

    def _api(self, method: str, name: str, query: Dict[str, str], body: bytes) -> None:
        route = ROUTES.get((method, name))
        if route is None:
            return self._json({"error": "Not found."}, 404)
        if method == "POST" and not self._same_site():
            return self._json({"error": "This request did not come from the gov page."}, 403)
        try:
            data = json.loads(body) if body else {}
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object.")
            session = self._cookie("gov-user")
            answer = route(Request(self.server, query, _Fields(data), session, self.server.store.user_of(session)))
        except (GovError, ValueError, TypeError) as error:
            return self._json({"error": str(error), "kind": type(error).__name__, "key": getattr(error, "name", None)}, 400)
        except Exception:  # noqa: BLE001 - keep serving, and show the details where a developer will look
            traceback.print_exc()
            return self._json({"error": "Something went wrong inside gov. The terminal has the details."}, 500)
        self._reply(answer)

    def _reply(self, answer: Any) -> None:
        if isinstance(answer, Download):
            quoted = urllib.parse.quote(answer.name)
            return self._bytes(answer.body, answer.kind, extra={"Content-Disposition": f"attachment; filename*=UTF-8''{quoted}"})
        if isinstance(answer, SetSession):
            body = json.dumps(answer.data).encode()
            self.send_response(200)
            self._set_cookie("gov-user", answer.token or "", 30 if answer.token else 0)
            return self._finish(body, "application/json")
        if isinstance(answer, Iterator):
            return self._stream(answer)
        self._json(answer)

    def _stream(self, messages: Iterator[Dict[str, Any]]) -> None:
        """Send one JSON object per line as soon as each is ready."""
        first = next(messages, None)  # raises here, before the headers, if the kernel refuses
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        connected = True
        while first is not None:
            if connected:
                line = json.dumps(first, ensure_ascii=False).encode() + b"\n"
                try:
                    self.wfile.write(b"%X\r\n%s\r\n" % (len(line), line))
                    self.wfile.flush()
                except ConnectionError:
                    connected = False  # the tab was closed; let the cell finish so the kernel stays usable
            first = next(messages, None)
        if connected:
            self.wfile.write(b"0\r\n\r\n")

    def _static(self, path: str) -> None:
        name = "index.html" if path == "/" else path.lstrip("/")
        if ".." in name or "\\" in name or ":" in name or not all(name.split("/")):
            return self._json({"error": "Not found."}, 404)
        if name == "world.json":
            return self._bytes(resources.files("gov.data").joinpath(name).read_bytes(), _TYPES[".json"], extra={"Cache-Control": "max-age=86400"})
        file = self.server.static.joinpath(*name.split("/"))
        if not file.is_file():
            return self._json({"error": "Not found."}, 404)
        kind = _TYPES.get(Path(name).suffix) or mimetypes.guess_type(name)[0] or "application/octet-stream"
        self._bytes(file.read_bytes(), kind, extra={"Cache-Control": "max-age=604800" if name.endswith(".woff2") else "no-cache"})

    def _json(self, value: Any, status: int = 200) -> None:
        self._bytes(json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8"), "application/json", status, {"Cache-Control": "no-store"})

    def _bytes(self, body: bytes, kind: str, status: int = 200, extra: Optional[Dict[str, str]] = None) -> None:
        self.send_response(status)
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        self._finish(body, kind)

    def _finish(self, body: bytes, kind: str) -> None:
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", _POLICY)
        self.end_headers()
        self.wfile.write(body)


def _free_port(wanted: int) -> int:
    """The wanted port, or the next free one, as Jupyter does."""
    for port in range(wanted, wanted + 50):
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise GovError(f"Ports {wanted} to {wanted + 49} are all in use. Choose another with --port.")


def serve(folder: Union[str, Path] = ".", port: int = 8899, open_browser: bool = True) -> None:
    """Start gov and keep it running until Ctrl+C."""
    folder = Path(folder).expanduser()
    if not folder.is_dir():
        raise GovError(f"There is no folder called {folder}.")
    server = GovServer(_free_port(port), folder)
    print(f"\n  GOV is running at {server.private_address}\n  Notebooks are saved in {server.folder.folder}\n  Press Ctrl+C to stop.\n", flush=True)
    if open_browser:
        threading.Thread(target=webbrowser.open, args=(server.private_address,), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("  Stopped.")
    finally:
        server.close()
