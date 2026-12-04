"""Text layout: trees, tables, and the conflict block.

Nothing here decides anything.  Everything it prints was computed elsewhere,
which is why the same block can be reused by ``check``, ``explain`` and the
demo without any of them drifting from the others.
"""

from __future__ import annotations

from typing import Callable, List, Optional, Sequence

from .grammar import Grammar
from .ink import Ink
from .table import Action, Conflict, describe
from .tree import Node
from .verdict import Verdict
from .witness import Witness

WIDTH = 76


def rule(title: str, ink: Ink, width: int = WIDTH) -> str:
    head = f"── {title} "
    return ink.dim(head + "─" * max(0, width - len(head)))


def plural(count: int, word: str, many: Optional[str] = None) -> str:
    if count == 1:
        return f"{count} {word}"
    return f"{count} {many or word + 's'}"


def columns(
    rows: Sequence[Sequence[str]],
    headers: Sequence[str] = (),
    styles: Optional[Sequence[Optional[Callable[[str], str]]]] = None,
) -> List[str]:
    """Plain aligned columns; padding happens before any colour is applied."""

    table = [list(headers)] + [list(row) for row in rows] if headers else [list(row) for row in rows]
    if not table:
        return []
    widths = [max(len(row[index]) for row in table) for index in range(len(table[0]))]
    out: List[str] = []
    for number, row in enumerate(table):
        cells: List[str] = []
        for index, cell in enumerate(row):
            padded = cell.ljust(widths[index])
            if index == len(row) - 1:
                padded = padded.rstrip()
            style = styles[index] if styles and index < len(styles) else None
            cells.append(style(padded) if style else padded)
        line = "  ".join(cells).rstrip()
        out.append(line)
    return out


def tree_lines(node: Node, ink: Ink, hide: Optional[Sequence[str]] = None) -> List[str]:
    hidden = set(hide or ())

    def shown(children: Sequence[Node]) -> List[Node]:
        return [child for child in children if not (child.prod is None and child.symbol in hidden)]

    def label(item: Node) -> str:
        if item.prod is None:
            text = item.token.text if item.token is not None else ""
            if text == item.symbol:
                return ink.cyan(f"'{item.symbol}'")
            return f"{ink.cyan(item.symbol)} {ink.dim(repr(text))}"
        if not item.children:
            return f"{ink.bold(item.symbol)} {ink.dim('· ε')}"
        return ink.bold(item.symbol)

    out = [label(node)]
    kids = shown(node.children)
    if not kids:  # pragma: no cover - only the root can be a leaf in practice
        return out

    def walk(children: Sequence[Node], prefix: str) -> None:
        for index, child in enumerate(children):
            last = index == len(children) - 1
            out.append(prefix + ("└─ " if last else "├─ ") + label(child))
            grand = shown(child.children)
            if grand:
                walk(grand, prefix + ("   " if last else "│  "))

    walk(kids, "")
    return out


def action_text(grammar: Grammar, action: Action) -> str:
    return describe(grammar, action)


def conflict_lines(
    grammar: Grammar,
    conflict: Conflict,
    witness: Optional[Witness],
    verdict: Optional[Verdict],
    ink: Ink,
    width: int = WIDTH,
) -> List[str]:
    token = ink.yellow(repr(conflict.token))
    head = f"conflict  state {conflict.state} · {token} · {conflict.kind}"
    out = [ink.bold(head)]
    for action in conflict.actions:
        shown = action_text(grammar, action)
        mark = ink.green("✓ ") if conflict.resolved and action == conflict.winner else "  "
        out.append(f"  {mark}{shown}")
    if conflict.resolved:
        out.append(f"  {ink.dim('resolved')}  {conflict.why}")
    if witness is not None:
        out.append(f"  {ink.dim('witness')}   {witness_text(witness, ink)}")
        if witness.replayed:
            out.append(f"  {ink.dim('replay')}    {ink.dim(witness.note)}")
        else:
            out.append(f"  {ink.dim('replay')}    {ink.red(witness.note)}")
    if verdict is not None and verdict.kind != "resolved":
        if verdict.kind == "ambiguous":
            out.append(
                f"  {ink.dim('verdict')}   {ink.red('ambiguous')} · "
                f"{plural(len(verdict.parses), 'parse')} of {' '.join(verdict.sentence)}"
            )
            out.append(f"            {ink.dim(verdict.note)}")
        elif verdict.kind == "merge":
            out.append(f"  {ink.dim('verdict')}   {ink.green('merge artifact')} · {verdict.note}")
        else:
            out.append(f"  {ink.dim('verdict')}   {ink.warn('not LR(1)')} · {verdict.note}")
    return out


def witness_text(witness: Witness, ink: Ink) -> str:
    """The witness, with the conflict token picked out."""

    if not witness.prefix:
        return ink.yellow(repr(witness.token))
    return " ".join(witness.prefix) + " " + ink.yellow(f"· {witness.token}")
