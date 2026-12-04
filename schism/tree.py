"""One tree, used by the parser, the ambiguity search, and the renderer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator, Optional, Tuple

from .lexer import Token


@dataclass(frozen=True)
class Node:
    symbol: str
    prod: Optional[int] = None
    children: Tuple["Node", ...] = ()
    token: Optional[Token] = None

    @property
    def is_token(self) -> bool:
        return self.prod is None

    def leaves(self) -> Iterator[Token]:
        if self.token is not None:
            yield self.token
            return
        for child in self.children:
            yield from child.leaves()

    def size(self) -> int:
        return 1 + sum(child.size() for child in self.children)

    def depth(self) -> int:
        if not self.children:
            return 1
        return 1 + max(child.depth() for child in self.children)

    def text(self) -> str:
        return " ".join(token.text for token in self.leaves())

    def walk(self) -> Iterator["Node"]:
        yield self
        for child in self.children:
            yield from child.walk()
