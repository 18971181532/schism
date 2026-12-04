"""Earley recognition, and the trees behind an ambiguous sentence.

Two different jobs, deliberately kept apart:

* Recognition answers "is this a prefix of some sentence?" and "is this a
  sentence at all?".  It is O(n³), has no trouble with left recursion, and is
  used to prune the search for an ambiguous completion — a suffix that already
  cannot be a prefix of anything is not worth extending.
* Enumeration answers "how many parses does this sentence have?".  It is a
  memoised span parser, which needs a grammar without cycles; the grammar
  loader rejects those, so the recursion is bounded by the input length.

Neither is used to build the production parser.  They are the independent
second opinion that lets the tool check its own verdict.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Sequence, Set, Tuple

from .grammar import Grammar
from .lexer import Token
from .tree import Node

Item = Tuple[int, int, int]


def _chart(grammar: Grammar, kinds: Sequence[str]) -> List[Set[Item]]:
    size = len(kinds)
    chart: List[Set[Item]] = [set() for _ in range(size + 1)]
    chart[0].add((0, 0, 0))
    for position in range(size + 1):
        queue = list(chart[position])
        while queue:
            prod_index, dot, origin = queue.pop()
            rhs = grammar.rhs(prod_index)
            if dot < len(rhs):
                symbol = rhs[dot]
                if symbol in grammar.nonterminals:
                    for index in grammar.by_lhs[symbol]:
                        item = (index, 0, position)
                        if item not in chart[position]:
                            chart[position].add(item)
                            queue.append(item)
                elif position < size and kinds[position] == symbol:
                    item = (prod_index, dot + 1, origin)
                    if item not in chart[position + 1]:
                        chart[position + 1].add(item)
            else:
                for other, other_dot, other_origin in list(chart[origin]):
                    other_rhs = grammar.rhs(other)
                    if other_dot < len(other_rhs) and other_rhs[other_dot] == grammar.lhs(prod_index):
                        item = (other, other_dot + 1, other_origin)
                        if item not in chart[position]:
                            chart[position].add(item)
                            queue.append(item)
    return chart


def recognize(grammar: Grammar, kinds: Sequence[str]) -> bool:
    chart = _chart(grammar, kinds)
    return (0, 1, 0) in chart[len(kinds)]


def viable_prefix(grammar: Grammar, kinds: Sequence[str]) -> bool:
    chart = _chart(grammar, kinds)
    return bool(chart[len(kinds)])


def completions(grammar: Grammar, kinds: Sequence[str]) -> List[str]:
    """Tokens that could come next in a prefix, in declaration order."""

    if not viable_prefix(grammar, kinds):
        return []
    out: List[str] = []
    chart = _chart(grammar, kinds)
    for prod_index, dot, origin in chart[len(kinds)]:
        rhs = grammar.rhs(prod_index)
        if dot < len(rhs) and rhs[dot] in grammar.tokens:
            if rhs[dot] not in out:
                out.append(rhs[dot])
    return [name for name in grammar.tokens if name in out]


@dataclass
class Forest:
    trees: List[Node]
    truncated: bool
    budget_hit: bool

    def __len__(self) -> int:
        return len(self.trees)


class _Enumerator:
    def __init__(self, grammar: Grammar, tokens: Sequence[Token], cap: int, budget: int) -> None:
        self.grammar = grammar
        self.tokens = tokens
        self.cap = cap
        self.budget = budget
        self.spent = 0
        self.memo: Dict[Tuple[str, int, int], List[Node]] = {}
        self.active: Set[Tuple[str, int, int]] = set()
        self.truncated = False
        self.budget_hit = False

    def parse(self, symbol: str, start: int, end: int) -> List[Node]:
        key = (symbol, start, end)
        if key in self.memo:
            return self.memo[key]
        if key in self.active:
            return []
        self.active.add(key)
        out: List[Node] = []
        for prod_index in self.grammar.by_lhs[symbol]:
            for children in self._sequences(self.grammar.rhs(prod_index), 0, start, end):
                out.append(Node(symbol, prod_index, tuple(children)))
                if len(out) >= self.cap:
                    self.truncated = True
                    break
            if len(out) >= self.cap:
                break
        self.active.discard(key)
        self.memo[key] = out
        return out

    def _sequences(
        self, rhs: Sequence[str], index: int, position: int, end: int
    ) -> List[Tuple[Node, ...]]:
        self.spent += 1
        if self.spent > self.budget:
            self.budget_hit = True
            return []
        if index == len(rhs):
            return [()] if position == end else []
        symbol = rhs[index]
        out: List[Tuple[Node, ...]] = []
        if symbol in self.grammar.terminals:
            if position < end and self.tokens[position].kind == symbol:
                terminal = Node(symbol, None, (), self.tokens[position])
                for rest in self._sequences(rhs, index + 1, position + 1, end):
                    out.append((terminal,) + rest)
                    if len(out) >= self.cap:
                        break
            return out
        for split in range(position, end + 1):
            heads = self.parse(symbol, position, split)
            if not heads:
                continue
            for head in heads:
                for rest in self._sequences(rhs, index + 1, split, end):
                    out.append((head,) + rest)
                    if len(out) >= self.cap:
                        return out
        return out


def trees(grammar: Grammar, tokens: Sequence[Token], cap: int = 4, budget: int = 400000) -> Forest:
    enumerator = _Enumerator(grammar, tokens, cap, budget)
    found = enumerator.parse(grammar.start, 0, len(tokens))
    return Forest(found, enumerator.truncated, enumerator.budget_hit)


def token_stream(kinds: Sequence[str]) -> List[Token]:
    """Synthetic tokens with no positions, for search and tests."""

    return [Token(kind, kind, 0, 0, 1, 1) for kind in kinds]
