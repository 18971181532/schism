"""Tokens, positions, and the longest-match rule.

Lexing is maximal munch across tokens *and* ignored patterns together: an
ignore rule that matches more characters than any token wins, which is what
makes ``# comment`` work without the comment pattern having to be declared as
a token.  Ties go to the earlier declaration, so a keyword listed before the
identifier rule is not swallowed by it.
"""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass
from typing import List, Sequence, Tuple

from .errors import LexError
from .grammar import EOF, Grammar


@dataclass(frozen=True)
class Token:
    """One lexed token, with the position a reader needs."""

    kind: str
    text: str
    start: int
    end: int
    line: int
    column: int

    def shown(self) -> str:
        if self.kind == EOF:
            return "end of input"
        return f"{self.kind} {self.text!r}" if self.text != self.kind else f"{self.kind!r}"


class Lexer:
    def __init__(self, grammar: Grammar) -> None:
        self.grammar = grammar
        self._patterns: List[Tuple[str, "re.Pattern[str]", bool]] = []
        for spec in sorted(grammar.tokens.values(), key=lambda t: t.order):
            try:
                compiled = re.compile(spec.regex)
            except re.error as exc:  # pragma: no cover - checked in the grammar
                raise LexError(f"token {spec.name}: {exc}", grammar.source) from None
            self._patterns.append((spec.name, compiled, False))
        # Whitespace is always ignorable; a grammar that cares about it is not
        # a grammar this tool is for.  %ignore adds comment syntax on top.
        for pattern in [r"\s+"] + list(grammar.ignores):
            self._patterns.append(("", re.compile(pattern), True))
        self._line_starts = [0]

    def tokens(self, text: str) -> List[Token]:
        self._line_starts = [0]
        for index, ch in enumerate(text):
            if ch == "\n":
                self._line_starts.append(index + 1)
        out: List[Token] = []
        pos = 0
        size = len(text)
        while pos < size:
            best_kind = ""
            best_end = -1
            best_ignore = False
            for kind, pattern, ignore in self._patterns:
                match = pattern.match(text, pos)
                if match is None:
                    continue
                end = match.end()
                if end == pos:
                    continue
                if end > best_end:
                    best_end = end
                    best_kind = kind
                    best_ignore = ignore
            if best_end < 0:
                line, column = self.position(pos)
                raise LexError(
                    f"no token starts with {text[pos]!r}", f"line {line}, column {column}"
                )
            if not best_ignore:
                line, column = self.position(pos)
                out.append(Token(best_kind, text[pos:best_end], pos, best_end, line, column))
            pos = best_end
        line, column = self.position(size)
        out.append(Token(EOF, "", size, size, line, column))
        return out

    def position(self, offset: int) -> Tuple[int, int]:
        index = bisect.bisect_right(self._line_starts, offset) - 1
        index = max(0, index)
        return index + 1, offset - self._line_starts[index] + 1

    def source_line(self, text: str, line: int) -> str:
        lines = text.splitlines()
        if 1 <= line <= len(lines):
            return lines[line - 1]
        return ""


def token_kinds(tokens: Sequence[Token]) -> Tuple[str, ...]:
    return tuple(token.kind for token in tokens)


def show_stream(tokens: Sequence[Token]) -> str:
    return " ".join(token.kind for token in tokens)
