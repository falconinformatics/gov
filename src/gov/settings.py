"""API keys for the few portals that need one. Environment variables win over saved keys."""

import json
import os
from typing import Dict, Optional

from ._paths import home

#: Portals that need a key: setting name -> environment variable.
KEYS = {"data_gov_in": "DATA_GOV_IN_API_KEY"}


def get(name: str) -> Optional[str]:
    return os.environ.get(KEYS[name]) or _saved().get(name)


def set_key(name: str, value: Optional[str]) -> None:
    """Save an API key on this computer, or remove it with None."""
    if name not in KEYS:
        raise ValueError(f"Unknown key {name!r}. Choose from: {', '.join(KEYS)}.")
    saved = _saved()
    if value and value.strip():
        saved[name] = value.strip()
    else:
        saved.pop(name, None)
    path = home() / "keys.json"
    path.write_text(json.dumps(saved), encoding="utf-8")
    if os.name == "posix":
        path.chmod(0o600)


def _saved() -> Dict[str, str]:
    try:
        return json.loads((home() / "keys.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
