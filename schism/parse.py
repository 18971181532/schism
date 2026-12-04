"""The parser the tables describe.

There is nothing clever here on purpose.  The point of the package is the
table, so the runtime is the smallest thing that can honestly be called a
parser: shift, reduce, accept, and an error message that names the alternatives
instead of shrugging.
"""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from .errors import ParseError
from .grammar import EOF, Grammar
from .lexer import Lexer, Token
from .table import Table, describe
from .tree import Node


class Parser:
    def __init__(self, grammar: Grammar, table: Table, lexer: Optional[Lexer] = None) -> None:
        self.grammar = grammar
        self.table = table
        self.lexer = lexer or Lexer(grammar)

    def parse(self, text: str, trace: Optional[List[str]] = None) -> Node:
        tokens = self.lexer.tokens(text)
        return self.parse_tokens(tokens, trace=trace)

    def parse_tokens(self, tokens: Sequence[Token], trace: Optional[List[str]] = None) -> Node:
        stack: List[Tuple[int, Optional[Node]]] = [(0, None)]
        pos = 0
        for _ in range(2000000):
            state, _ = stack[-1]
            token = tokens[pos] if pos < len(tokens) else tokens[-1]
            actions = self.table.actions(state, token.kind)
            if not actions:
                raise self._error(state, token)
            action = self.table.chosen(state, token.kind)
            if trace is not None:
                trace.append(
                    f"{' '.join(str(s) for s, _ in stack):<18} {token.kind:<10} {describe(self.grammar, action)}"
                )
            if action[0] == "shift":
                stack.append((action[1], Node(token.kind, None, (), token)))
                pos += 1
            elif action[0] == "reduce":
                prod_index = action[1]
                body = self.grammar.rhs(prod_index)
                children = tuple(node for _, node in stack[-len(body) :]) if body else ()
                if body:
                    del stack[-len(body) :]
                node = Node(self.grammar.lhs(prod_index), prod_index, children)
                target = self.table.goto.get((stack[-1][0], self.grammar.lhs(prod_index)))
                if target is None:  # pragma: no cover - a table built by this package
                    raise ParseError(
                        f"the table has no goto for {self.grammar.lhs(prod_index)} in state {stack[-1][0]}"
                    )
                stack.append((target, node))
            elif action[0] == "accept":
                node = stack[-1][1]
                if node is None:  # pragma: no cover - only an empty grammar gets here
                    raise ParseError("accepted without building a tree")
                return node
            else:
                raise ParseError(
                    f"{token.kind} is non-associative, so this chain needs parentheses",
                    expected=self.expected(state),
                    token=token,
                    line=token.line,
                    column=token.column,
                )
        raise ParseError("the parser did not terminate")  # pragma: no cover

    def expected(self, state: int) -> List[str]:
        names = [name for name in self.grammar.tokens if self.table.actions(state, name)]
        if self.table.actions(state, EOF):
            names.append(EOF)
        return names

    def _error(self, state: int, token: Token) -> ParseError:
        expected = self.expected(state)
        if token.kind == EOF:
            found = "the input ends"
        else:
            found = f"{token.kind} {token.text!r}"
        if expected:
            listed = ", ".join(expected[:-1]) + f" or {expected[-1]}" if len(expected) > 1 else expected[0]
            message = f"unexpected {found}; expected {listed}"
        else:
            message = f"unexpected {found}; nothing can follow here"
        return ParseError(
            message,
            expected=expected,
            token=token,
            line=token.line,
            column=token.column,
        )