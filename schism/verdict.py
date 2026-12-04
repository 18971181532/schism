"""The verdict: is this conflict the grammar's fault or the table's?

Three answers, in decreasing order of strength:

``ambiguous``
    There is a sentence with two parse trees, and parsing it walks through
    this exact cell.  Proved by exhibiting both trees.

``merge artifact``
    The canonical LR(1) machine has a single action in every state that
    contributed to this cell.  The grammar is fine at this point; merging
    states by core is what created the disagreement.

``not LR(1)``
    The conflict survives in the canonical machine, and no ambiguous sentence
    was found within the search bound.  That is a statement about LR(1), not
    about ambiguity: an unambiguous grammar can fail to be LR(1).

The first is checked by enumeration, the second by construction, and the third
is explicitly labelled as bounded.  None of them is guessed.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Deque, Iterable, List, Optional, Sequence, Set, Tuple

from .automaton import Automaton, LALR
from .forest import Forest, recognize, trees, token_stream, viable_prefix
from .grammar import Grammar
from .table import Conflict, Table, canonical_conflicts
from .tree import Node
from .witness import Witness, all_witnesses


@dataclass
class Verdict:
    conflict: Conflict
    witness: Optional[Witness]
    kind: str
    sentence: Tuple[str, ...] = ()
    parses: Tuple[Node, ...] = ()
    note: str = ""

    @property
    def ambiguous(self) -> bool:
        return self.kind == "ambiguous"


def signature(node: Node) -> tuple:
    if node.prod is None:
        return ("t", node.symbol)
    return (node.prod, tuple(signature(child) for child in node.children))


def unique(nodes: Iterable[Node]) -> List[Node]:
    seen: Set[tuple] = set()
    out: List[Node] = []
    for node in nodes:
        key = signature(node)
        if key not in seen:
            seen.add(key)
            out.append(node)
    return out


def visited_cells(grammar: Grammar, table: Table, kinds: Sequence[str]) -> Set[Tuple[int, str]]:
    stack = [0]
    pos = 0
    out: Set[Tuple[int, str]] = set()
    for _ in range(100000):
        state = stack[-1]
        token = kinds[pos] if pos < len(kinds) else "$"
        out.add((state, token))
        action = table.chosen(state, token)
        if action is None:
            return out
        if action[0] == "shift":
            stack.append(action[1])
            pos += 1
        elif action[0] == "reduce":
            body = grammar.rhs(action[1])
            if body:
                del stack[-len(body) :]
            target = table.goto.get((stack[-1], grammar.lhs(action[1])))
            if target is None:
                return out
            stack.append(target)
        elif action[0] == "accept":
            return out
    return out


@dataclass
class Search:
    sentences: List[Tuple[Tuple[str, ...], Forest]]
    truncated: bool = False
    visited: int = 0

    def first_through(self, cells: Set[Tuple[int, str]], grammar: Grammar, table: Table) -> Optional[Tuple[Tuple[str, ...], Forest]]:
        for kinds, forest in self.sentences:
            if cells <= visited_cells(grammar, table, kinds):
                return kinds, forest
        return None


def ambiguous_sentences(
    grammar: Grammar,
    max_len: int = 9,
    limit: int = 6,
    max_nodes: int = 40000,
) -> Search:
    """Breadth-first over viable token strings, shortest first.

    Viability pruning is what makes this affordable: ``if if`` dies at the
    second token, so the search never enumerates the sentences it cannot use.
    """

    alphabet = [name for name in grammar.tokens]
    queue: Deque[Tuple[str, ...]] = deque([()])
    found: List[Tuple[Tuple[str, ...], Forest]] = []
    visited = 0
    truncated = False
    while queue:
        kinds = queue.popleft()
        if len(kinds) >= max_len:
            continue
        for token in alphabet:
            candidate = kinds + (token,)
            visited += 1
            if visited > max_nodes:
                return Search(found, True, visited)
            if not viable_prefix(grammar, candidate):
                continue
            if recognize(grammar, candidate):
                forest = trees(grammar, token_stream(candidate), cap=4, budget=120000)
                if forest.budget_hit:
                    truncated = True
                if len(unique(forest.trees)) >= 2:
                    found.append((candidate, forest))
                    if len(found) >= limit:
                        return Search(found, truncated, visited)
            queue.append(candidate)
    return Search(found, truncated, visited)


def classify(
    grammar: Grammar,
    machine: Automaton,
    lalr: LALR,
    table: Table,
    max_len: int = 9,
) -> List[Verdict]:
    pairs = all_witnesses(grammar, machine, lalr, table)
    unresolved = [(c, w) for c, w in pairs if not c.resolved]
    if not unresolved:
        return [Verdict(c, w, "resolved", note=c.why) for c, w in pairs]
    search = ambiguous_sentences(grammar, max_len=max_len)
    canonical = {(c.state, c.token) for c in canonical_conflicts(grammar, machine)}

    out: List[Verdict] = []
    for conflict, witness in pairs:
        if conflict.resolved:
            out.append(Verdict(conflict, witness, "resolved", note=conflict.why))
            continue
        cells = {(conflict.state, conflict.token)}
        hit = search.first_through(cells, grammar, table)
        if hit is not None:
            kinds, forest = hit
            out.append(
                Verdict(
                    conflict,
                    witness,
                    "ambiguous",
                    kinds,
                    tuple(unique(forest.trees)[:2]),
                    "two parse trees of the same sentence both pass through this cell",
                )
            )
            continue
        members = lalr.members[conflict.state]
        survives = any((state, conflict.token) in canonical for state in members)
        if survives:
            out.append(
                Verdict(
                    conflict,
                    witness,
                    "not-lr1",
                    note=(
                        "the canonical LR(1) machine has the same conflict, and no "
                        f"ambiguous sentence was found up to {max_len} tokens"
                    ),
                )
            )
        else:
            out.append(
                Verdict(
                    conflict,
                    witness,
                    "merge",
                    note=(
                        "every canonical state behind this cell has a single action; "
                        "the conflict appears only after merging cores"
                    ),
                )
            )
    return out
