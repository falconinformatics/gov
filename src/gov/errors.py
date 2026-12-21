from typing import Sequence


class GovError(Exception):
    """Base class for every error raised by gov."""


class DataFormatError(GovError, ValueError):
    """Raised when data cannot be read or interpreted as expected."""


class ColumnNotFoundError(GovError, KeyError):
    """Raised when a dataset has no column with the requested name."""

    def __init__(self, column: str, suggestions: Sequence[str]) -> None:
        self.column = column
        self.suggestions = list(suggestions)
        message = f"Column {column!r} not found."
        if self.suggestions:
            message += " Did you mean: " + ", ".join(self.suggestions) + "?"
        self.message = message
        super().__init__(message)

    # KeyError wraps its message in quotes in str(); show it as written instead.
    def __str__(self) -> str:
        return self.message
