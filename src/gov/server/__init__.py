"""The local web server behind `python -m gov`."""

from .app import GovServer, serve

__all__ = ["GovServer", "serve"]
