"""Downloads: one place for time-outs, size limits, caching and plain-language errors."""

import gzip
import hashlib
import ipaddress
import json
import os
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from pathlib import Path
from typing import Any, Mapping, Optional

from ._paths import home
from .errors import SourceError

USER_AGENT = "gov-python (open data library)"
MAX_BYTES = 150 * 1024 * 1024
HOUR = 3600
DAY = 24 * HOUR

_CACHE_LIMIT = 1024 ** 3
_SAFE = "%/:=&?~#+!$,;'@()*[]"


def get(url: str, params: Optional[Mapping[str, Any]] = None, *, timeout: float = 20, cache: float = HOUR,
        headers: Optional[Mapping[str, str]] = None, secret: Optional[Mapping[str, str]] = None) -> bytes:
    """Fetch a URL. Answers are kept on disk for `cache` seconds; 0 turns that off.

    `secret` parameters (API keys) are sent but never written to the cache name or shown in errors.
    """
    full = _with_params(url, params)
    path = _cache_folder() / hashlib.sha256(full.encode()).hexdigest()
    try:
        if cache and time.time() - path.stat().st_mtime < cache:
            return path.read_bytes()
    except OSError:  # not cached, or another gov is replacing it right now
        pass
    body = _download(_with_params(full, secret), full, timeout, headers or {})
    if cache:
        _write(path, body)
    return body


def get_json(url: str, params: Optional[Mapping[str, Any]] = None, **options: Any) -> Any:
    body = get(url, params, **options)
    try:
        return json.loads(body.decode("utf-8-sig"))
    except ValueError:
        raise SourceError(f"{host_of(url)} sent a page instead of data. It may be down or blocking programs.") from None


def host_of(url: str) -> str:
    return urllib.parse.urlsplit(url).hostname or url


def clear_cache() -> None:
    for path in _cache_folder().iterdir():
        path.unlink(missing_ok=True)


def _with_params(url: str, params: Optional[Mapping[str, Any]]) -> str:
    if params:
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None}, doseq=True)
        url += ("&" if "?" in url else "?") + query
    return urllib.parse.quote(url, safe=_SAFE)


def _check_public(url: str) -> None:
    """Portal listings are written by strangers, so never follow one into the user's own network."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise SourceError(f"gov cannot open this kind of link: {url[:120]}")
    try:
        found = socket.getaddrinfo(parts.hostname, None)
    except (OSError, UnicodeError):
        raise SourceError(f"Could not find {parts.hostname}. Check your internet connection.") from None
    if any(not ipaddress.ip_address(item[4][0].split("%")[0]).is_global for item in found):
        raise SourceError(f"{parts.hostname} is a private address, so gov will not open it.")


class _SafeRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        _check_public(newurl)
        return super().redirect_request(req, fp, code, msg, headers, urllib.parse.quote(newurl, safe=_SAFE))

    http_error_308 = urllib.request.HTTPRedirectHandler.http_error_302  # Python 3.9 and 3.10 do not follow 308


_opener = urllib.request.build_opener(_SafeRedirects)


def _download(url: str, shown: str, timeout: float, headers: Mapping[str, str]) -> bytes:
    _check_public(url)
    host = host_of(shown)
    sent = {"User-Agent": USER_AGENT, "Accept": "application/json, text/csv, */*", "Accept-Encoding": "gzip", **headers}
    for attempt in (1, 2):
        try:
            with _opener.open(urllib.request.Request(url, headers=sent), timeout=timeout) as response:
                return _read(response, host, time.monotonic() + max(timeout * 4, 60))
        except urllib.error.HTTPError as error:
            raise SourceError(_explain_status(error.code, host)) from None
        except (ConnectionResetError, ConnectionAbortedError):
            if attempt == 2:
                raise SourceError(f"{host} closed the connection. Try again in a minute.") from None
        except (socket.timeout, TimeoutError):
            raise SourceError(f"{host} took too long to answer.") from None
        except urllib.error.URLError as error:
            if isinstance(error.reason, ssl.SSLError):
                raise SourceError(f"{host} has a security certificate that could not be verified.") from None
            if isinstance(error.reason, (socket.timeout, TimeoutError)):
                raise SourceError(f"{host} took too long to answer.") from None
            if attempt == 2 or not isinstance(error.reason, (ConnectionResetError, ConnectionAbortedError)):
                raise SourceError(f"Could not reach {host}.") from None
        except (OSError, EOFError, zlib.error, ValueError) as error:
            if isinstance(error, SourceError):
                raise
            raise SourceError(f"The download from {host} broke off.") from None
        time.sleep(0.5)
    raise SourceError(f"Could not reach {host}.")


def _read(response: Any, host: str, deadline: float) -> bytes:
    stream = gzip.GzipFile(fileobj=response) if response.headers.get("Content-Encoding") == "gzip" else response
    parts, size = [], 0
    while True:
        part = stream.read(262144)
        if not part:
            return b"".join(parts)
        parts.append(part)
        size += len(part)
        if size > MAX_BYTES:
            raise SourceError(f"This file from {host} is larger than {MAX_BYTES // 1024 ** 2} MB, so gov did not open it.")
        if time.monotonic() > deadline:
            raise SourceError(f"The download from {host} was too slow, so gov stopped it.")


def _explain_status(code: int, host: str) -> str:
    if code in (401, 403):
        return f"{host} does not allow programs to download this (error {code})."
    if code == 404:
        return f"{host} no longer has this file (error 404)."
    if code == 429:
        return f"{host} is receiving too many requests. Wait a minute and try again."
    return f"{host} has a problem at the moment (error {code})."


def _cache_folder() -> Path:
    folder = home() / "cache"
    folder.mkdir(exist_ok=True)
    return folder


def _write(path: Path, body: bytes) -> None:
    temporary = path.with_name(f"{path.name}.{os.getpid()}.{time.monotonic_ns()}")
    try:
        temporary.write_bytes(body)
        os.replace(temporary, path)
    except OSError:  # a full disk or a file in use must not stop the user seeing the data
        temporary.unlink(missing_ok=True)
        return
    if path.name[:1] == "0":  # tidy up now and then
        _trim(path.parent)


def _trim(folder: Path) -> None:
    """Delete the oldest files once the cache is too large. Another gov may be doing the same."""
    files = []
    for entry in os.scandir(folder):
        try:
            files.append((entry.stat().st_mtime, entry.stat().st_size, Path(entry.path)))
        except OSError:
            continue
    total = 0
    for _, size, path in sorted(files, reverse=True):
        total += size
        if total > _CACHE_LIMIT:
            try:
                path.unlink()
            except OSError:  # already gone, or open in another gov
                continue
