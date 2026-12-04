"""Load a grammar and everything built from it, once.

Every command needs the same four objects in the same order, and the order
matters: the canonical machine must exist before the merge, and the merge
before the table, because the merge is what the witness search needs to know
which canonical states are behind a cell.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Union

from .automaton import Automaton, LALR, build_lr1, merge
from .dsl import load
from .grammar import Grammar
from .table import Table
from .verdict import Verdict, classify


@dataclass
class Project:
    grammar: Grammar
    lr1: Automaton
    lalr: LALR
    table: Table

    @classmethod
    def from_grammar(cls, grammar: Grammar) -> "Project":
        lr1 = build_lr1(grammar)
        lalr = merge(lr1)
        return cls(grammar, lr1, lalr, Table(grammar, lalr))

    @classmethod
    def load(cls, path: Union[str, Path]) -> "Project":
        return cls.from_grammar(load(path))

    def verdicts(self, max_len: int = 9) -> List[Verdict]:
        return classify(self.grammar, self.lr1, self.lalr, self.table, max_len=max_len)


def summary(project: Project) -> dict:
    g = project.grammar
    return {
        "productions": len(g.productions) - 1,
        "tokens": len(g.tokens),
        "nonterminals": len(g.nonterminals),
        "canonical_states": len(project.lr1.states),
        "lalr_states": len(project.lalr.states),
        "conflicts": len(project.table.conflicts),
        "unresolved": len(project.table.unresolved()),
        "resolved": len(project.table.resolutions),
        "start": g.start,
    }
