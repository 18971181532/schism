"""The action table, and the conflicts that survive precedence.

A cell is a *set* of actions, not one action.  Collapsing it early would throw
away the only interesting fact in the table, so the parser, the reporter and
the ambiguity checker all read the same cell and decide for themselves what to
do with a disagreement.

Precedence resolves exactly one shape: one shift against one reduce, where
both sides have a declared level.  Everything else — reduce/reduce, three-way
cells, a level missing on either side — stays a conflict, because inventing a
winner there is how a parser generator silently accepts a grammar it cannot
actually parse deterministically.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple, Union

from .automaton import Automaton, LALR
from .grammar import EOF, Grammar

Action = Tuple  # ("shift", state) | ("reduce", production) | ("accept",) | ("error",)


@dataclass
class Conflict:
    state: int
    token: str
    actions: Tuple[Action, ...]
    reduces: Tuple[int, ...] = ()
    resolved: bool = False
    winner: Optional[Action] = None
    why: str = ""

    @property
    def kind(self) -> str:
        shifts = sum(1 for action in self.actions if action[0] == "shift")
        reduces = sum(1 for action in self.actions if action[0] == "reduce")
        if shifts and reduces:
            return "shift/reduce"
        if reduces > 1:
            return "reduce/reduce"
        return "unclassified"


@dataclass
class Resolution:
    state: int
    token: str
    winner: Action
    reason: str


class Table:
    """Actions for a machine — merged or canonical.

    Taking the machine as a parameter rather than always merging is what lets
    the demo run the same grammar through both constructions and compare what
    each one can parse.  A table is a table; only the state numbering differs.
    """

    def __init__(self, grammar: Grammar, machine: Union[LALR, Automaton]) -> None:
        self.grammar = grammar
        self.machine = machine
        self.cells: Dict[Tuple[int, str], Tuple[Action, ...]] = {}
        self.goto: Dict[Tuple[int, str], int] = dict(machine.transitions)
        self.conflicts: List[Conflict] = []
        self.resolutions: List[Resolution] = []
        self._build()

    def _build(self) -> None:
        g = self.grammar
        grouped: Dict[Tuple[int, str], List[Action]] = {}
        for state in range(len(self.machine.states)):
            for prod_index, dot, lookahead in self.machine.items_of(state):
                rhs = g.rhs(prod_index)
                if dot < len(rhs):
                    sym = rhs[dot]
                    if sym in g.terminals:
                        grouped.setdefault((state, sym), []).append(
                            ("shift", self.machine.goto(state, sym))
                        )
                elif prod_index == 0:
                    grouped.setdefault((state, EOF), []).append(("accept",))
                else:
                    grouped.setdefault((state, lookahead), []).append(("reduce", prod_index))

        def rank(action: Action) -> tuple:
            return ({"shift": 0, "accept": 1, "reduce": 2, "error": 3}[action[0]], action)

        for key in sorted(grouped):
            actions = tuple(sorted(set(grouped[key]), key=rank))
            state, token = key
            if len(actions) == 1:
                self.cells[key] = actions
                continue
            conflict = Conflict(state, token, actions)
            conflict.reduces = tuple(sorted(a[1] for a in actions if a[0] == "reduce"))
            resolved = self._resolve(conflict)
            if resolved is None:
                self.cells[key] = actions
                self.conflicts.append(conflict)
            else:
                self.cells[key] = (resolved,)
                conflict.resolved = True
                self.conflicts.append(conflict)

    def _resolve(self, conflict: Conflict) -> Optional[Action]:
        """Apply precedence to a plain shift/reduce pair, and only that."""

        shifts = [a for a in conflict.actions if a[0] == "shift"]
        reduces = [a for a in conflict.actions if a[0] == "reduce"]
        if len(shifts) != 1 or len(reduces) != 1 or len(conflict.actions) != 2:
            return None
        spec = self.grammar.tokens.get(conflict.token)
        if spec is None or not spec.prec:
            return None
        production = self.grammar.productions[reduces[0][1]]
        if not production.prec:
            return None

        where = f"state {conflict.state} on {conflict.token!r}"
        if production.prec > spec.prec:
            why = f"reduce wins: {production.shown()} ({production.prec}) outranks {conflict.token} ({spec.prec})"
            winner = reduces[0]
        elif production.prec < spec.prec:
            why = f"shift wins: {conflict.token} ({spec.prec}) outranks {production.shown()} ({production.prec})"
            winner = shifts[0]
        elif spec.assoc == "left":
            why = f"reduce wins: {conflict.token} is left associative"
            winner = reduces[0]
        elif spec.assoc == "right":
            why = f"shift wins: {conflict.token} is right associative"
            winner = shifts[0]
        elif spec.assoc == "nonassoc":
            why = f"neither: {conflict.token} is non-associative, so this is a syntax error"
            winner = ("error",)
        else:  # pragma: no cover - a level without associativity cannot be declared
            return None
        conflict.why = why
        conflict.winner = winner
        self.resolutions.append(Resolution(conflict.state, conflict.token, winner, why))
        return winner

    # -- reading ---------------------------------------------------------

    def actions(self, state: int, token: str) -> Tuple[Action, ...]:
        return self.cells.get((state, token), ())

    def chosen(self, state: int, token: str) -> Optional[Action]:
        actions = self.actions(state, token)
        if not actions:
            return None
        if len(actions) == 1:
            return actions[0]
        # A grammar with unresolved conflicts still has to parse if the user
        # asks it to: shift first is the convention every yacc descendant uses,
        # and it is the choice that consumes input instead of guessing.
        for action in actions:
            if action[0] == "shift":
                return action
        return actions[0]

    @property
    def lalr(self) -> Union[LALR, Automaton]:
        """The machine behind the table; kept as a name because callers say it."""

        return self.machine

    def unresolved(self) -> List[Conflict]:
        return [conflict for conflict in self.conflicts if not conflict.resolved]

    def expected(self, state: int) -> List[str]:
        return [token for (s, token) in self.cells if s == state]

    def row(self, state: int) -> Dict[str, Tuple[Action, ...]]:
        return {
            token: actions
            for (s, token), actions in self.cells.items()
            if s == state
        }

    def stats(self) -> Dict[str, int]:
        return {
            "states": len(self.machine.states),
            "cells": len(self.cells),
            "conflicts": len(self.conflicts),
            "unresolved": len(self.unresolved()),
            "resolved": len(self.resolutions),
        }


def canonical_conflicts(grammar: Grammar, machine: Automaton) -> List[Conflict]:
    """Count conflicts in the canonical LR(1) machine.

    Used only to answer "would the honest construction have decided this?".
    It is a separate pass because the merged table cannot tell you.
    """

    found: List[Conflict] = []
    for state in range(len(machine.states)):
        grouped: Dict[str, List[Action]] = {}
        for prod_index, dot, lookahead in machine.items_of(state):
            rhs = grammar.rhs(prod_index)
            if dot < len(rhs):
                sym = rhs[dot]
                if sym in grammar.terminals:
                    grouped.setdefault(sym, []).append(("shift", machine.goto(state, sym)))
            elif prod_index == 0:
                grouped.setdefault(EOF, []).append(("accept",))
            else:
                grouped.setdefault(lookahead, []).append(("reduce", prod_index))
        for token, actions in grouped.items():
            unique = tuple(sorted(set(actions), key=repr))
            if len(unique) > 1:
                conflict = Conflict(state, token, unique)
                conflict.reduces = tuple(sorted(a[1] for a in unique if a[0] == "reduce"))
                found.append(conflict)
    return found


def describe(grammar: Grammar, action: Action) -> str:
    if action[0] == "shift":
        return f"shift {action[1]}"
    if action[0] == "reduce":
        return f"reduce {action[1]} ({grammar.productions[action[1]].shown()})"
    if action[0] == "accept":
        return "accept"
    return "error"
