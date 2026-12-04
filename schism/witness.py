"""The shortest input that walks the parser into a conflict.

A conflict is a property of a table cell, and a cell is reached by a stack, not
by a string.  Saying "state 7 on ELSE" is precise and useless; saying
``if x then if y then z · else`` is something a person can check.  This module
turns the first into the second.

The search runs on *canonical LR(1) items*, not merged states, because the
lookahead in a merged state may come from a context the shortest prefix does
not produce.  An item carries its own lookahead, so a path to
``(production, dot, lookahead)`` is a path to a place where that token really
is next.  The result is then replayed through the table: a witness that the
parser does not actually reach is not a witness.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from .automaton import Automaton, Item, LALR
from .grammar import EOF, Grammar
from .table import Action, Conflict, Table

Node = Tuple[int, Item]


@dataclass
class Witness:
    state: int
    token: str
    prefix: Tuple[str, ...]
    actions: Tuple[Action, ...]
    replayed: bool = False
    note: str = ""

    @property
    def tokens(self) -> Tuple[str, ...]:
        return self.prefix + (self.token,)

    def shown(self) -> str:
        return " ".join(self.tokens) if self.tokens else "ε"

    def length(self) -> int:
        return len(self.tokens)


class _Search:
    """Dijkstra over (canonical state, item) with two kinds of edges."""

    def __init__(self, grammar: Grammar, machine: Automaton) -> None:
        self.grammar = grammar
        self.machine = machine
        self.dist: Dict[Node, int] = {}
        self.prev: Dict[Node, Tuple[Node, Tuple[str, ...]]] = {}

    def run(self) -> None:
        start: Node = (0, (0, 0, EOF))
        self.dist[start] = 0
        heap: List[Tuple[int, Node]] = [(0, start)]
        while heap:
            cost, node = heapq.heappop(heap)
            if cost > self.dist.get(node, 1 << 30):
                continue
            for target, step, label in self._edges(node):
                candidate = cost + step
                if candidate < self.dist.get(target, 1 << 30):
                    self.dist[target] = candidate
                    self.prev[target] = (node, label)
                    heapq.heappush(heap, (candidate, target))

    def _edges(self, node: Node) -> List[Tuple[Node, int, Tuple[str, ...]]]:
        state, (prod_index, dot, lookahead) = node
        rhs = self.grammar.rhs(prod_index)
        if dot >= len(rhs):
            return []
        symbol = rhs[dot]
        out: List[Tuple[Node, int, Tuple[str, ...]]] = []
        if symbol in self.grammar.nonterminals:
            followers = self.grammar.first(rhs[dot + 1 :] + (lookahead,))
            for index in self.grammar.by_lhs[symbol]:
                for follower in followers:
                    out.append(((state, (index, 0, follower)), 0, ()))
        target = self.machine.transitions.get((state, symbol))
        if target is not None:
            label = self.grammar.shortest[symbol]
            out.append(((target, (prod_index, dot + 1, lookahead)), len(label), label))
        return out

    def string(self, node: Node) -> Tuple[str, ...]:
        parts: List[Tuple[str, ...]] = []
        cursor = node
        while cursor in self.prev:
            cursor, label = self.prev[cursor]
            parts.append(label)
        out: List[str] = []
        for part in reversed(parts):
            out.extend(part)
        return tuple(out)

    def best(self, nodes: Sequence[Node]) -> Optional[Tuple[int, Node]]:
        found = [(self.dist[node], node) for node in nodes if node in self.dist]
        if not found:
            return None
        found.sort(key=lambda pair: (pair[0], pair[1][0]))
        return found[0]


def shortest_witness(grammar: Grammar, machine: Automaton, lalr: LALR, table: Table, conflict: Conflict) -> Optional[Witness]:
    search = _Search(grammar, machine)
    search.run()
    candidates: List[Node] = []
    members = lalr.members[conflict.state]
    for canonical in members:
        if conflict.reduces:
            for prod_index in conflict.reduces:
                candidates.append((canonical, (prod_index, len(grammar.rhs(prod_index)), conflict.token)))
        for prod_index, dot, lookahead in machine.states[canonical]:
            rhs = grammar.rhs(prod_index)
            if dot < len(rhs) and rhs[dot] == conflict.token:
                candidates.append((canonical, (prod_index, dot, lookahead)))
    best = search.best(candidates)
    if best is None:
        return None
    _, node = best
    prefix = search.string(node)
    witness = Witness(conflict.state, conflict.token, prefix, conflict.actions)
    witness.replayed, witness.note = _replay(grammar, table, witness)
    return witness


def _replay(grammar: Grammar, table: Table, witness: Witness) -> Tuple[bool, str]:
    """Walk the witness through the real table and look for the cell.

    The parser is allowed to choose the shift on a conflict, exactly as
    ``Table.chosen`` does; the question here is only whether the stack arrives
    at the claimed state with the claimed token, not whether it then agrees
    with the claim.
    """

    tokens = list(witness.tokens)
    stack = [0]
    pos = 0
    seen: List[Tuple[int, str]] = []
    for _ in range(200000):
        state = stack[-1]
        token = tokens[pos] if pos < len(tokens) else EOF
        seen.append((state, token))
        if (state, token) == (witness.state, witness.token) and table.actions(state, token):
            return True, f"reached state {state} on {token} after {pos} token(s)"
        action = table.chosen(state, token)
        if action is None:
            return False, f"the parser stops at {token} in state {state} before the conflict"
        if action[0] == "shift":
            stack.append(action[1])
            pos += 1
        elif action[0] == "reduce":
            body = grammar.rhs(action[1])
            if body:
                del stack[-len(body) :]
            target = table.goto.get((stack[-1], grammar.lhs(action[1])))
            if target is None:
                return False, f"no goto for {grammar.lhs(action[1])} in state {stack[-1]}"
            stack.append(target)
        elif action[0] == "accept":
            return False, "the parser accepted the witness before the intended cell"
        else:
            return False, f"the grammar makes {token} a syntax error in state {state}"
    return False, "no verdict after 200000 steps"


def all_witnesses(grammar: Grammar, machine: Automaton, lalr: LALR, table: Table) -> List[Tuple[Conflict, Optional[Witness]]]:
    out: List[Tuple[Conflict, Optional[Witness]]] = []
    for conflict in table.conflicts:
        out.append((conflict, shortest_witness(grammar, machine, lalr, table, conflict)))
    return out


def check_lengths(witnesses: Sequence[Witness]) -> Optional[Witness]:
    return min(witnesses, key=lambda w: w.length()) if witnesses else None
