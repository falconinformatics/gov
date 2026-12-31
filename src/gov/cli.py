"""What `python -m gov` does: start the local server and open the browser."""

import argparse
import sys
from typing import List, Optional

from . import __version__
from .errors import GovError


def main(arguments: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m gov", description="Explore open government data from the whole world in your browser.")
    parser.add_argument("folder", nargs="?", default=".", help="where notebooks are kept (default: this folder)")
    parser.add_argument("--port", type=int, default=8899, help="port to use; the next free one is taken if it is busy (default: 8899)")
    parser.add_argument("--no-browser", action="store_true", help="only print the address")
    parser.add_argument("--version", action="version", version=f"gov {__version__}")
    options = parser.parse_args(arguments)
    if not 1 <= options.port <= 65000:
        parser.error("--port must be between 1 and 65000")
    from .server import serve
    try:
        serve(options.folder, options.port, not options.no_browser)
    except GovError as error:
        print(f"gov: {error}", file=sys.stderr)
        return 1
    return 0

