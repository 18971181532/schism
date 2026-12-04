"""Canonical LR(1) states, then the merge that makes them LALR(1).

An item is ``(production, dot, lookahead)``.  The canonical machine is built
first because it is the honest one: every state knows exactly which tokens can
follow, so a conflict there is a fact about the grammar.  LALR is then obtained
by merging states with equal cores, which is cheaper to run and, on a few
grammars, less precise.  Keeping both around is what lets the tool say *which*
of the two is responsible for a conflict.

The merge is the textbook one: the union of the lookaheads of every canonical
state sharing a core.  Transitions are checked for agreement rather than
assumed, because a silent disagreement here would corrupt every table cell
downstream.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Sequence, Set, Tuple

from .errors import AutomatonError
from .grammar import EOF, Grammar

Item = Tuple[int, int, str]
Core = FrozenSet[Tuple[int, int]]
Key = Tuple[int, str]


def closure(grammar: Grammar, items: Sequence[Item]) -> FrozenSet[Item]:
    result: Set[Item] = set(items)
    work: List[Item] = list(items)
    while work:
        prod_index, dot, lookahead = work.pop()
        rhs = grammar.rhs(prod_index)
        if dot >= len(rhs):
            continue
        sym = rhs[dot]
        if sym not in grammar.nonterminals:
            continue
        followers = grammar.first(rhs[dot + 1 :] + (lookahead,))
        for index in grammar.by_lhs[sym]:
            for follower in followers:
                item = (index, 0, follower)
                if item not in result:
                    result.add(item)
                    work.append(item)
    return frozenset(result)


@dataclass
class Automaton:
    states: List[FrozenSet[Item]]
    transitions: Dict[Key, int]
    grammar: Grammar

    def goto(self, state: int, symbol: str) -> int:
        return self.transitions[(state, symbol)]

    def core(self, state: int) -> Core:
        return frozenset((prod, dot) for prod, dot, _ in self.states[state])

    def items_of(self, state: int) -> List[Item]:
        return sorted(self.states[state])


def build_lr1(grammar: Grammar, limit: int = 6000) -> Automaton:
    start: FrozenSet[Item] = closure(grammar, [(0, 0, EOF)])
    states: List[FrozenSet[Item]] = [start]
    index: Dict[FrozenSet[Item], int] = {start: 0}
    transitions: Dict[Key, int] = {}
    cursor = 0
    while cursor < len(states):
        items = states[cursor]
        buckets: Dict[str, Set[Item]] = {}
        for prod_index, dot, lookahead in items:
            rhs = grammar.rhs(prod_index)
            if dot < len(rhs):
                buckets.setdefault(rhs[dot], set()).add((prod_index, dot + 1, lookahead))
        for symbol in sorted(buckets):
            target = closure(grammar, sorted(buckets[symbol]))
            found = index.get(target)
            if found is None:
                if len(states) >= limit:
                    raise AutomatonError(
                        f"the canonical LR(1) machine passed {limit} states; "
                        "this grammar is too large for the honest construction"
                    )
                found = len(states)
                index[target] = found
                states.append(target)
            transitions[(cursor, symbol)] = found
        cursor += 1
    return Automaton(states, transitions, grammar)


@dataclass
class LALR:
    """The merged machine, plus the canonical states each one came from."""

    states: List[FrozenSet[Item]]
    transitions: Dict[Key, int]
    members: List[Tuple[int, ...]]
    canonical: List[int]
    grammar: Grammar

    def goto(self, state: int, symbol: str) -> int:
        return self.transitions[(state, symbol)]

    def core(self, state: int) -> Core:
        return frozenset((prod, dot) for prod, dot, _ in self.states[state])

    def items_of(self, state: int) -> List[Item]:
        return sorted(self.states[state])


def merge(lr1: Automaton) -> LALR:
    groups: Dict[Core, List[int]] = {}
    for state in range(len(lr1.states)):
        groups.setdefault(lr1.core(state), []).append(state)

    ordered = sorted(groups.values(), key=lambda members: members[0])
    where: Dict[int, int] = {}
    for merged, members in enumerate(ordered):
        for state in members:
            where[state] = merged

    states: List[FrozenSet[Item]] = []
    members_out: List[Tuple[int, ...]] = []
    for members in ordered:
        union: Set[Item] = set()
        for state in members:
            union |= lr1.states[state]
        states.append(frozenset(union))
        members_out.append(tuple(members))

    transitions: Dict[Key, int] = {}
    for (state, symbol), target in lr1.transitions.items():
        key = (where[state], symbol)
        merged_target = where[target]
        if key in transitions and transitions[key] != merged_target:
            raise AutomatonError(
                f"merging states {state} and {key[0]} disagrees on {symbol!r}; "
                "the cores are not compatible"
            )
        transitions[key] = merged_target

    return LALR(
        states=states,
        transitions=transitions,
        members=members_out,
        canonical=[members[0] for members in ordered],
        grammar=lr1.grammar,
    )


def build_lalr(grammar: Grammar, limit: int = 6000) -> LALR:
    return merge(build_lr1(grammar, limit=limit))


def item_text(grammar: Grammar, item: Item) -> str:
    prod_index, dot, lookahead = item
    prod = grammar.productions[prod_index]
    rhs = list(prod.rhs)
    rhs.insert(dot, "·")
    return f"{prod.lhs} → {' '.join(rhs) if rhs else '·'}, {lookahead}"


def core_text(grammar: Grammar, item: Item) -> str:
    prod_index, dot = item
    prod = grammar.productions[prod_index]
    rhs = list(prod.rhs)
    rhs.insert(dot, "·")
    return f"{prod.lhs} → {' '.join(rhs) if rhs else '·'}"


def lookaheads(lalr: LALR, state: int) -> Dict[Tuple[int, int], Set[str]]:
    out: Dict[Tuple[int, int], Set[str]] = {}
    for prod_index, dot, lookahead in lalr.states[state]:
        out.setdefault((prod_index, dot), set()).add(lookahead)
    return out
