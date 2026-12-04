"""Every way this tool says no.

The four errors below all carry a ``where`` string — a file name, a state
number, a line — because the interesting part of a diagnostic is never the
complaint, it is the address.  Nothing in this package raises a bare
``Exception``; if you see one from schism, it is a bug.
"""

from __future__ import annotations

from typing import Iterable, Optional


class SchismError(Exception):
    """Base class; carries an optional address for the reader."""

    def __init__(self, message: str, where: Optional[str] = None) -> None:
        self.message = message
        self.where = where
        super().__init__(self.render())

    def render(self) -> str:
        if self.where:
            return f"{self.where}: {self.message}"
        return self.message


class GrammarError(SchismError):
    """The .g file does not describe a grammar."""


class LexError(SchismError):
    """The input contains a character no token can start with."""


class ParseError(SchismError):
    """The input is not a sentence of the grammar.

    Extra fields, because "unexpected token" without the alternatives is not a
    diagnostic.  ``expected`` is filled from the table row the parser was in.
    """

    def __init__(
        self,
        message: str,
        where: Optional[str] = None,
        expected: Iterable[str] = (),
        token: Optional[object] = None,
        line: int = 0,
        column: int = 0,
    ) -> None:
        super().__init__(message, where)
        self.expected = tuple(expected)
        self.token = token
        self.line = line
        self.column = column


class AutomatonError(SchismError):
    """The state machine could not be built (too large, or inconsistent)."""
