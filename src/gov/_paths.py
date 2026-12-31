"""Where gov keeps its own files. Set GOV_HOME to move them."""

import os
import sys
from pathlib import Path


def home() -> Path:
    """Folder for accounts, saved datasets, settings and the download cache."""
    override = os.environ.get("GOV_HOME")
    if override:
        folder = Path(override).expanduser()
    elif sys.platform == "win32":
        folder = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "gov"
    elif sys.platform == "darwin":
        folder = Path.home() / "Library" / "Application Support" / "gov"
    else:
        folder = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "gov"
    folder.mkdir(parents=True, exist_ok=True)
    return folder
