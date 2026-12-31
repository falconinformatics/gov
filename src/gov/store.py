"""Optional accounts and saved datasets, in one small SQLite file on this computer."""

import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, List, Optional

from .errors import GovError

GUEST = "guest"
_SESSION_DAYS = 30
_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (name TEXT PRIMARY KEY COLLATE NOCASE, salt BLOB NOT NULL, password BLOB NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (token BLOB PRIMARY KEY, user TEXT NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS saved (user TEXT NOT NULL COLLATE NOCASE, id TEXT NOT NULL, details TEXT NOT NULL, added REAL NOT NULL, PRIMARY KEY (user, id));
"""


class AccountError(GovError):
    """Raised when signing in or up does not work."""


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


class Store:
    def __init__(self, path: Path) -> None:
        self._path = path
        with closing(self._open()) as db, db:
            db.executescript(_SCHEMA)
        if path.exists() and hasattr(path, "chmod"):
            path.chmod(0o600)

    def _open(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path, timeout=10)

    # ------------------------------------------------------------- accounts
    def sign_up(self, name: str, password: str) -> str:
        name = name.strip()
        if not 2 <= len(name) <= 40 or name.lower() == GUEST or not name.isprintable():
            raise AccountError("Choose a username of 2 to 40 characters.")
        if len(password) < 8:
            raise AccountError("Choose a password of at least 8 characters.")
        salt = secrets.token_bytes(16)
        try:
            with closing(self._open()) as db, db:
                db.execute("INSERT INTO users VALUES (?, ?, ?, ?)", (name, salt, _hash(password, salt), time.time()))
        except sqlite3.IntegrityError:
            raise AccountError(f"The username {name} is taken on this computer.") from None
        return self._new_session(name)

    def sign_in(self, name: str, password: str) -> str:
        with closing(self._open()) as db:
            row = db.execute("SELECT name, salt, password FROM users WHERE name = ?", (name.strip(),)).fetchone()
        # Hash even when the user does not exist, so timing does not reveal which names do.
        found = _hash(password, row[1] if row else b"0" * 16)
        if not row or not hmac.compare_digest(found, row[2]):
            raise AccountError("The username or password is not right.")
        return self._new_session(row[0])

    def _new_session(self, name: str) -> str:
        token = secrets.token_urlsafe(32)
        with closing(self._open()) as db, db:
            db.execute("DELETE FROM sessions WHERE expires < ?", (time.time(),))
            db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (_token_hash(token), name, time.time() + _SESSION_DAYS * 86400))
        return token

    def user_of(self, token: Optional[str]) -> Optional[str]:
        if not token:
            return None
        with closing(self._open()) as db:
            row = db.execute("SELECT user FROM sessions WHERE token = ? AND expires > ?", (_token_hash(token), time.time())).fetchone()
        return row[0] if row else None

    def sign_out(self, token: str) -> None:
        with closing(self._open()) as db, db:
            db.execute("DELETE FROM sessions WHERE token = ?", (_token_hash(token),))

    # ------------------------------------------------------- saved datasets
    def saved(self, user: str) -> List[Dict[str, Any]]:
        with closing(self._open()) as db:
            rows = db.execute("SELECT details FROM saved WHERE user = ? ORDER BY added DESC", (user,)).fetchall()
        return [json.loads(row[0]) for row in rows]

    def save(self, user: str, details: Dict[str, Any]) -> None:
        with closing(self._open()) as db, db:
            db.execute("INSERT OR REPLACE INTO saved VALUES (?, ?, ?, ?)", (user, details["id"], json.dumps(details), time.time()))

    def unsave(self, user: str, dataset_id: str) -> None:
        with closing(self._open()) as db, db:
            db.execute("DELETE FROM saved WHERE user = ? AND id = ?", (user, dataset_id))


def _token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()
