from typing import Sequence


class GovError(Exception):
    """Base class for every error raised by gov."""


class DataFormatError(GovError, ValueError):
    """Raised when data cannot be read or interpreted as expected."""


class SourceError(GovError):
    """Raised when a data portal cannot be reached or refuses a request."""


class ColumnNotFoundError(GovError, KeyError):
    """Raised when a dataset has no column with the requested name."""

    def __init__(self, column: str, suggestions: Sequence[str]) -> None:
        self.column = column
        self.suggestions = list(suggestions)
        self.message = _with_suggestions(f"Column {column!r} not found.", suggestions)
        super().__init__(self.message)

    # KeyError wraps its message in quotes in str(); show it as written instead.
    def __str__(self) -> str:
        return self.message


class PlaceNotFoundError(GovError, ValueError):
    """Raised for a continent, country, state or city gov does not know."""

    def __init__(self, kind: str, name: str, suggestions: Sequence[str]) -> None:
        self.suggestions = list(suggestions)
        super().__init__(_with_suggestions(f"No {kind} called {name!r}.", suggestions))


def _with_suggestions(message: str, suggestions: Sequence[str]) -> str:
    return message + (" Did you mean: " + ", ".join(suggestions) + "?" if suggestions else "")
