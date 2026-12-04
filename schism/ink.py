"""Colour, when something is actually looking.

`NO_COLOR` wins over everything, then an explicit request, then a terminal
check.  The same rule as every other command-line tool, implemented once so
that a redirected pipe never contains escape codes.
"""

from __future__ import annotations

import os
import sys
from typing import Optional, TextIO

_CODES = {
    "bold": "1",
    "dim": "2",
    "red": "31",
    "green": "32",
    "yellow": "33",
    "blue": "34",
    "magenta": "35",
    "cyan": "36",
    "grey": "90",
}


class Ink:
    def __init__(self, mode: str = "auto", stream: Optional[TextIO] = None) -> None:
        self.stream = stream or sys.stdout
        if mode == "always":
            self.enabled = True
        elif mode == "never":
            self.enabled = False
        else:
            self.enabled = (
                not os.environ.get("NO_COLOR")
                and os.environ.get("TERM") != "dumb"
                and bool(getattr(self.stream, "isatty", lambda: False)())
            )

    def paint(self, text: str, *styles: str) -> str:
        if not self.enabled or not styles:
            return text
        codes = ";".join(_CODES[style] for style in styles if style in _CODES)
        return f"\x1b[{codes}m{text}\x1b[0m" if codes else text

    def __call__(self, text: str, *styles: str) -> str:
        return self.paint(text, *styles)

    # Named conveniences; short names keep the renderer readable.
    def bold(self, text: str) -> str:
        return self.paint(text, "bold")

    def dim(self, text: str) -> str:
        return self.paint(text, "dim")

    def red(self, text: str) -> str:
        return self.paint(text, "red")

    def green(self, text: str) -> str:
        return self.paint(text, "green")

    def yellow(self, text: str) -> str:
        return self.paint(text, "yellow")

    def cyan(self, text: str) -> str:
        return self.paint(text, "cyan")

    def grey(self, text: str) -> str:
        return self.paint(text, "grey")

    def ok(self, text: str) -> str:
        return self.paint(text, "green", "bold")

    def bad(self, text: str) -> str:
        return self.paint(text, "red", "bold")

    def warn(self, text: str) -> str:
        return self.paint(text, "yellow", "bold")
