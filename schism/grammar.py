"""The grammar as an object, and the facts derived from it.

Everything the rest of the package needs — FIRST sets, shortest derivations,
the augmented start production — is computed once, here, and then treated as
immutable.  The file format lives in ``dsl``; this module only knows symbols,
productions, and what follows from them.

Validation is deliberately strict.  A tool that builds a parser table from a
broken grammar does not fail at the grammar, it fails three steps later in a
table cell nobody can explain, so the cheap checks all happen up front.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Sequence, Set, Tuple

from .errors import GrammarError

EOF = "$"
AUGMENTED = "@start"


@dataclass(frozen=True)
class TokenSpec:
    """One terminal.

    ``literal`` tokens are matched with ``re.escape``; the flag exists so that
    ``'+'`` and ``+`` cannot silently drift apart when a pattern is rewritten.
    """

    name: str
    pattern: str
    literal: bool = False
    prec: int = 0
    assoc: str = ""
    order: int = 0

    @property
    def regex(self) -> str:
        # A literal's pattern is already escaped where the token is declared;
        # escaping the *name* here would be wrong for IF = "if".
        return self.pattern

    def shown(self) -> str:
        return self.name


@dataclass(frozen=True)
class Production:
    """A production, with the augmented start at index 0."""

    index: int
    lhs: str
    rhs: Tuple[str, ...]
    where: str = ""
    prec: int = 0
    assoc: str = ""

    def shown(self) -> str:
        body = " ".join(self.rhs) if self.rhs else "ε"
        return f"{self.lhs} → {body}"


@dataclass
class RawRule:
    lhs: str
    rhs: Tuple[str, ...]
    where: str


class Grammar:
    """A context-free grammar with the derived tables every algorithm wants."""

    def __init__(
        self,
        tokens: Dict[str, TokenSpec],
        productions: Sequence[Production],
        start: str,
        ignores: Sequence[str],
        source: str = "<grammar>",
    ) -> None:
        self.tokens = dict(tokens)
        self.productions: List[Production] = list(productions)
        self.start = start
        self.ignores = list(ignores)
        self.source = source

        self.terminals: Set[str] = set(self.tokens) | {EOF}
        # The augmented start is a rule, not a symbol the grammar can mention;
        # keeping it out of ``nonterminals`` keeps it out of FIRST, out of the
        # reachability check, and out of every diagnostic.
        self.nonterminals: Set[str] = {
            p.lhs for p in self.productions if p.lhs != AUGMENTED
        }
        self.by_lhs: Dict[str, List[int]] = {nt: [] for nt in self.nonterminals}
        self.by_lhs[AUGMENTED] = [0]
        for prod in self.productions[1:]:
            self.by_lhs[prod.lhs].append(prod.index)

        self._check_symbols()
        self.nullable: Set[str] = set()
        self.first_nt: Dict[str, Set[str]] = {nt: set() for nt in self.nonterminals}
        self._compute_nullable()
        self._compute_first()
        self.minlen: Dict[str, int] = {}
        self.shortest: Dict[str, Tuple[str, ...]] = {}
        self._compute_shortest()
        self._validate()

    # -- construction ----------------------------------------------------

    @classmethod
    def build(
        cls,
        tokens: Dict[str, TokenSpec],
        raws: Sequence[RawRule],
        start: str,
        ignores: Sequence[str],
        source: str,
    ) -> "Grammar":
        auto = dict(tokens)
        order = max((t.order for t in auto.values()), default=-1)
        resolved: List[Tuple[str, Tuple[str, ...], str]] = []
        for raw in raws:
            rhs: List[str] = []
            for sym in raw.rhs:
                if is_literal(sym):
                    name = unquote(sym)
                    if name not in auto:
                        # 'x' names a token by its text.  If that text is already
                        # a token with another name, the two are different
                        # terminals that match the same input, and one of them
                        # will shadow the other at lexing time.  That is always a
                        # mistake, and never a silent one here.
                        for spec in auto.values():
                            if spec.literal and spec.pattern == re.escape(name):
                                raise GrammarError(
                                    f"the literal {name!r} is already token {spec.name!r}; "
                                    f"write {spec.name} in the production instead",
                                    raw.where,
                                )
                        order += 1
                        auto[name] = TokenSpec(name, re.escape(name), True, 0, "", order)
                    rhs.append(name)
                else:
                    rhs.append(sym)
            resolved.append((raw.lhs, tuple(rhs), raw.where))

        seen: Dict[Tuple[str, Tuple[str, ...]], str] = {}
        productions: List[Production] = [
            Production(0, AUGMENTED, (start,), f"{source}: start")
        ]
        for index, (lhs, rhs, where) in enumerate(resolved, start=1):
            key = (lhs, rhs)
            if key in seen:
                raise GrammarError(
                    f"{lhs} → {' '.join(rhs) or 'ε'} is defined twice "
                    f"(first at {seen[key]})",
                    where,
                )
            seen[key] = where
            prod = Production(index, lhs, rhs, where)
            prod = _with_precedence(prod, auto)
            productions.append(prod)
        return cls(auto, productions, start, ignores, source)

    # -- derived facts ---------------------------------------------------

    def _compute_nullable(self) -> None:
        changed = True
        while changed:
            changed = False
            for prod in self.productions[1:]:
                if prod.lhs in self.nullable:
                    continue
                if all(s in self.nullable for s in prod.rhs):
                    self.nullable.add(prod.lhs)
                    changed = True

    def _compute_first(self) -> None:
        changed = True
        while changed:
            changed = False
            for prod in self.productions[1:]:
                for sym in prod.rhs:
                    if sym in self.terminals:
                        if sym not in self.first_nt[prod.lhs]:
                            self.first_nt[prod.lhs].add(sym)
                            changed = True
                        break
                    before = len(self.first_nt[prod.lhs])
                    self.first_nt[prod.lhs] |= self.first_nt[sym]
                    if len(self.first_nt[prod.lhs]) != before:
                        changed = True
                    if sym not in self.nullable:
                        break

    def first(self, seq: Sequence[str]) -> Set[str]:
        """FIRST of a symbol string; ``$`` is treated as a terminal."""

        out: Set[str] = set()
        for sym in seq:
            if sym in self.terminals:
                out.add(sym)
                return out
            out |= self.first_nt[sym]
            if sym not in self.nullable:
                return out
        return out

    def _compute_shortest(self) -> None:
        """Shortest terminal string each symbol can derive.

        Cycles are rejected by ``_validate``, so this fixpoint terminates by
        construction; the guard is only there to turn a future bug into a
        message instead of a hang.
        """

        inf = 1 << 30
        length: Dict[str, int] = {t: 1 for t in self.terminals}
        length[EOF] = 0
        text: Dict[str, Tuple[str, ...]] = {t: (t,) for t in self.terminals}
        text[EOF] = ()
        for nt in self.nonterminals:
            length[nt] = inf
            text[nt] = ()
        for _ in range(len(self.productions) + len(self.nonterminals) + 2):
            changed = False
            for prod in self.productions[1:]:
                total = 0
                ok = True
                for sym in prod.rhs:
                    if length[sym] >= inf:
                        ok = False
                        break
                    total += length[sym]
                if not ok or total >= length[prod.lhs]:
                    continue
                length[prod.lhs] = total
                text[prod.lhs] = tuple(t for sym in prod.rhs for t in text[sym])
                changed = True
            if not changed:
                break
        self.minlen = length
        self.shortest = text

    # -- checks ----------------------------------------------------------

    def _check_symbols(self) -> None:
        """Everything the derived sets index by must exist before they run."""

        if len(self.productions) == 1:
            raise GrammarError("no productions", self.source)
        if self.start not in self.nonterminals:
            raise GrammarError(
                f"the start symbol {self.start!r} is not the left side of any production",
                self.source,
            )
        for prod in self.productions[1:]:
            for sym in prod.rhs:
                if sym not in self.terminals and sym not in self.nonterminals:
                    raise GrammarError(f"{sym!r} is neither a token nor a nonterminal", prod.where)
        for nt in sorted(self.nonterminals):
            if not self.by_lhs.get(nt):
                raise GrammarError(f"{nt!r} has no productions", self.source)

    def _validate(self) -> None:
        self._check_reachable()
        self._check_productive()
        self._check_cycles()

    def _check_reachable(self) -> None:
        seen = {self.start}
        work = [self.start]
        while work:
            nt = work.pop()
            for index in self.by_lhs[nt]:
                for sym in self.productions[index].rhs:
                    if sym in self.nonterminals and sym not in seen:
                        seen.add(sym)
                        work.append(sym)
        missing = sorted(self.nonterminals - seen)
        if missing:
            raise GrammarError(
                "unreachable from the start symbol: " + ", ".join(missing), self.source
            )

    def _check_productive(self) -> None:
        productive: Set[str] = set()
        changed = True
        while changed:
            changed = False
            for prod in self.productions[1:]:
                if prod.lhs in productive:
                    continue
                if all(s in productive or s in self.terminals for s in prod.rhs):
                    productive.add(prod.lhs)
                    changed = True
        stuck = sorted(self.nonterminals - productive)
        if stuck:
            raise GrammarError(
                "these nonterminals can never derive a terminal string: " + ", ".join(stuck),
                self.source,
            )

    def _check_cycles(self) -> None:
        """Reject A ⇒+ A.

        Only derivations that consume nothing count: left recursion such as
        ``expr → expr '+' term`` reaches the same nonterminal again but reads a
        token on the way, which is exactly what an LR parser is built for.  An
        edge A → B therefore exists only when every *other* symbol in the
        production is nullable, and a cycle in that graph is a real one.
        """

        edges: Dict[str, Set[str]] = {nt: set() for nt in self.nonterminals}
        for prod in self.productions[1:]:
            for index, sym in enumerate(prod.rhs):
                if sym not in self.nonterminals:
                    continue
                others = prod.rhs[:index] + prod.rhs[index + 1 :]
                if all(other in self.nullable for other in others):
                    edges[prod.lhs].add(sym)

        colour: Dict[str, int] = {nt: 0 for nt in self.nonterminals}
        stack: List[str] = []

        def visit(nt: str) -> None:
            colour[nt] = 1
            stack.append(nt)
            for nxt in sorted(edges[nt]):
                if colour[nxt] == 1:
                    start = stack.index(nxt)
                    path = stack[start:] + [nxt]
                    raise GrammarError(
                        "this cycle derives a symbol from itself without reading "
                        "anything: " + " → ".join(path),
                        self.source,
                    )
                if colour[nxt] == 0:
                    visit(nxt)
            stack.pop()
            colour[nt] = 2

        for nt in sorted(self.nonterminals):
            if colour[nt] == 0:
                visit(nt)

    # -- small helpers ---------------------------------------------------

    def rhs(self, index: int) -> Tuple[str, ...]:
        return self.productions[index].rhs

    def lhs(self, index: int) -> str:
        return self.productions[index].lhs

    def is_terminal(self, sym: str) -> bool:
        return sym in self.terminals

    def token(self, name: str) -> TokenSpec:
        return self.tokens[name]

    def stats(self) -> Dict[str, int]:
        return {
            "productions": len(self.productions) - 1,
            "terminals": len(self.tokens),
            "nonterminals": len(self.nonterminals),
        }


def is_literal(sym: str) -> bool:
    return len(sym) >= 2 and sym[0] in "'\"" and sym[-1] == sym[0]


def unquote(sym: str) -> str:
    return sym[1:-1]


def _with_precedence(prod: Production, tokens: Dict[str, TokenSpec]) -> Production:
    prec = 0
    assoc = ""
    for sym in reversed(prod.rhs):
        spec = tokens.get(sym)
        if spec is not None and spec.prec:
            prec = spec.prec
            assoc = spec.assoc
            break
    return Production(prod.index, prod.lhs, prod.rhs, prod.where, prec, assoc)
