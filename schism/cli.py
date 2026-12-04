"""The command line: seven verbs, one of which is the demo.

Output is plain text on purpose.  A conflict report is read by a person
deciding whether to rewrite a grammar; the JSON form exists for the other
case, where it is read by a script that has already decided.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from . import __version__
from .automaton import item_text
from .emit import source as emit_source
from .errors import LexError, ParseError, SchismError
from .grammar import EOF
from .ink import Ink
from .parse import Parser
from .pipeline import Project, summary
from .render import columns, conflict_lines, plural, rule, tree_lines
from .table import Conflict, Table, describe
from .verdict import Verdict
from .witness import all_witnesses


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="schism",
        description="A parser generator that shows you where the grammar splits.",
    )
    parser.add_argument("--color", choices=["auto", "always", "never"], default="auto")
    parser.add_argument("--version", action="version", version=f"schism {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def colour(p: argparse.ArgumentParser) -> None:
        p.add_argument("--color", choices=["auto", "always", "never"], default=argparse.SUPPRESS)

    check = sub.add_parser("check", help="validate a grammar, build the table, classify conflicts")
    check.add_argument("grammar")
    check.add_argument("--json", action="store_true")
    check.add_argument("--all", action="store_true", help="show resolved conflicts too")
    check.add_argument("--max-len", type=int, default=9, help="longest sentence tried for ambiguity")
    colour(check)

    table = sub.add_parser("table", help="print the LALR states and their actions")
    table.add_argument("grammar")
    table.add_argument("--state", type=int)
    table.add_argument("--json", action="store_true")
    colour(table)

    parse = sub.add_parser("parse", help="parse a file or an expression")
    parse.add_argument("grammar")
    parse.add_argument("file", nargs="?")
    parse.add_argument("-e", "--expression")
    parse.add_argument("--trace", action="store_true")
    parse.add_argument("--no-tree", action="store_true")
    colour(parse)

    explain = sub.add_parser("explain", help="one cell, in full")
    explain.add_argument("grammar")
    explain.add_argument("--state", type=int)
    explain.add_argument("--token")
    explain.add_argument("--max-len", type=int, default=9)
    colour(explain)

    emit = sub.add_parser("emit", help="write a standalone parser")
    emit.add_argument("grammar")
    emit.add_argument("-o", "--output", required=True)
    emit.add_argument("--force", action="store_true", help="emit even with unresolved conflicts")
    colour(emit)

    demo = sub.add_parser("demo", help="four claims, checked against the machines")
    colour(demo)

    sub.add_parser("version", help="print the version")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            # UTF-8 even when redirected: the report is full of box drawing and
            # arrows, and a Windows pipe defaults to a code page that has none
            # of them.
            stream.reconfigure(encoding="utf-8", newline="\n")
        except (AttributeError, ValueError):  # pragma: no cover - exotic streams
            pass
    args = build_parser().parse_args(argv)
    ink = Ink(getattr(args, "color", "auto"))
    try:
        if args.command == "check":
            return cmd_check(args, ink)
        if args.command == "table":
            return cmd_table(args, ink)
        if args.command == "parse":
            return cmd_parse(args, ink)
        if args.command == "explain":
            return cmd_explain(args, ink)
        if args.command == "emit":
            return cmd_emit(args, ink)
        if args.command == "demo":
            from .demo import run

            return run(ink)
        if args.command == "version":
            print(f"schism {__version__}")
            return 0
    except SchismError as error:
        print(f"schism: {error}", file=sys.stderr)
        return 2
    except BrokenPipeError:  # pragma: no cover - `schism table ... | head`
        return 0
    return 2


# -- check ---------------------------------------------------------------


def cmd_check(args: argparse.Namespace, ink: Ink) -> int:
    project = Project.load(args.grammar)
    stats = summary(project)
    verdicts = project.verdicts(args.max_len)
    unresolved = [v for v in verdicts if not v.conflict.resolved]
    if args.json:
        print(json.dumps(report_json(project, verdicts), indent=2, ensure_ascii=False))
        return 1 if unresolved else 0

    out: List[str] = [ink.bold(args.grammar)]
    out.append(
        "  "
        + " · ".join(
            [
                plural(stats["productions"], "production"),
                plural(stats["tokens"], "token"),
                plural(stats["nonterminals"], "nonterminal"),
            ]
        )
    )
    out.append(
        "  "
        + ink.dim(
            f"canonical LR(1) {stats['canonical_states']} states · "
            f"LALR {stats['lalr_states']} states · start {stats['start']}"
        )
    )
    if stats["conflicts"]:
        out.append(
            "  "
            + ink.dim(
                f"conflicts {stats['conflicts']} · resolved {stats['resolved']} · "
                f"unresolved {stats['unresolved']}"
            )
        )
    else:
        out.append("  " + ink.dim("no conflicts"))

    if project.table.resolutions and not unresolved:
        reasons: Dict[str, int] = {}
        for resolution in project.table.resolutions:
            key = "associativity" if "associative" in resolution.reason else "precedence"
            reasons[key] = reasons.get(key, 0) + 1
        out.append("")
        out.append("  " + ink.green("all conflicts resolved") + ink.dim(" — " + ", ".join(f"{n} by {why}" for why, n in reasons.items())))

    if args.all:
        for verdict in verdicts:
            if verdict.conflict.resolved:
                out.append("")
                out.extend(conflict_lines(project.grammar, verdict.conflict, verdict.witness, verdict, ink))

    for verdict in unresolved:
        out.append("")
        out.extend(conflict_lines(project.grammar, verdict.conflict, verdict.witness, verdict, ink))

    out.append("")
    if unresolved:
        out.append(ink.bad(f"{plural(len(unresolved), 'conflict')} left unresolved"))
    else:
        out.append(ink.ok("the table decides every cell"))
    print("\n".join(out))
    return 1 if unresolved else 0


def report_json(project: Project, verdicts: Sequence[Verdict]) -> dict:
    grammar = project.grammar
    stats = summary(project)
    conflicts = []
    for verdict in verdicts:
        conflict = verdict.conflict
        entry = {
            "state": conflict.state,
            "token": conflict.token,
            "kind": conflict.kind,
            "actions": [describe(grammar, action) for action in conflict.actions],
            "resolved": conflict.resolved,
            "why": conflict.why,
            "witness": list(verdict.witness.tokens) if verdict.witness else None,
            "replayed": bool(verdict.witness and verdict.witness.replayed),
            "verdict": None if conflict.resolved else verdict.kind,
            "sentence": list(verdict.sentence) if verdict.sentence else None,
            "parses": len(verdict.parses),
        }
        conflicts.append(entry)
    return {
        "grammar": {
            "path": grammar.source,
            "start": grammar.start,
            "productions": stats["productions"],
            "tokens": stats["tokens"],
            "nonterminals": stats["nonterminals"],
        },
        "states": {"canonical": stats["canonical_states"], "lalr": stats["lalr_states"]},
        "conflicts": conflicts,
        "unresolved": stats["unresolved"],
    }


# -- table ---------------------------------------------------------------


def cmd_table(args: argparse.Namespace, ink: Ink) -> int:
    project = Project.load(args.grammar)
    grammar = project.grammar
    if args.state is not None:
        if not 0 <= args.state < len(project.lalr.states):
            print(f"schism: there is no state {args.state}", file=sys.stderr)
            return 2
        wanted = [args.state]
    else:
        wanted = list(range(len(project.lalr.states)))
    if args.json:
        payload = {}
        for state in wanted:
            payload[str(state)] = {
                "items": [item_text(grammar, item) for item in project.lalr.items_of(state)],
                "actions": {
                    token: [describe(grammar, action) for action in actions]
                    for token, actions in _row(project.table, state)
                },
            }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    lines: List[str] = []
    for number, state in enumerate(wanted):
        if number:
            lines.append("")
        items = [item_text(grammar, item) for item in project.lalr.items_of(state)]
        row = _row(project.table, state)
        lines.append(ink.bold(f"state {state}") + ink.dim(f"  ({len(items)} items)"))
        for item in items:
            lines.append("  " + item.replace("·", ink.yellow("·")))
        if row:
            lines.append("  " + ink.dim("actions"))
            rows = [
                (token, " · ".join(describe(grammar, action) for action in actions))
                for token, actions in row
            ]
            for line in columns(rows):
                lines.append("    " + line)
    print("\n".join(lines))
    return 0


def _row(table: Table, state: int) -> List[tuple]:
    order = {name: spec.order for name, spec in table.grammar.tokens.items()}
    tokens = sorted(table.row(state), key=lambda token: (order.get(token, 10**6), token != EOF, token))
    return [(token, table.actions(state, token)) for token in tokens]


# -- parse ---------------------------------------------------------------


def cmd_parse(args: argparse.Namespace, ink: Ink) -> int:
    project = Project.load(args.grammar)
    if args.expression is not None and args.file is not None:
        print("schism: give a file or -e, not both", file=sys.stderr)
        return 2
    if args.expression is not None:
        text = args.expression
        where = "<expression>"
    elif args.file and args.file != "-":
        try:
            text = Path(args.file).read_text(encoding="utf-8")
        except OSError as error:
            print(f"schism: cannot read {args.file}: {error.strerror}", file=sys.stderr)
            return 2
        where = args.file
    else:
        text = sys.stdin.read()
        where = "<stdin>"
    parser = Parser(project.grammar, project.table)
    trace: List[str] = []
    try:
        node = parser.parse(text, trace=trace if args.trace else None)
    except (ParseError, LexError) as error:
        print(render_error(error, text, where, ink), file=sys.stderr)
        return 1
    if args.trace:
        print(rule("trace", ink))
        print(ink.dim(f"{'stack':<18} {'lookahead':<10} action"))
        for line in trace:
            print("  " + line)
        print()
    if not args.no_tree:
        print(rule("tree", ink))
        print("\n".join(tree_lines(node, ink)))
    return 0


def render_error(error: SchismError, text: str, where: str, ink: Ink) -> str:
    line = getattr(error, "line", 0)
    column = getattr(error, "column", 0)
    head = f"{where}:{line}:{column}: {error.message}" if line else f"{where}: {error.message}"
    lines = [ink.bad(head)]
    source = text.splitlines()
    if 1 <= line <= len(source):
        lines.append("  " + source[line - 1])
        lines.append("  " + " " * max(0, column - 1) + ink.red("^"))
    return "\n".join(lines)


# -- explain -------------------------------------------------------------


def cmd_explain(args: argparse.Namespace, ink: Ink) -> int:
    project = Project.load(args.grammar)
    grammar = project.grammar
    conflicts = project.table.conflicts
    if not conflicts:
        print(f"{project.grammar.source}: no conflicts to explain")
        return 0
    chosen: Optional[Conflict] = None
    if args.state is not None or args.token is not None:
        for conflict in conflicts:
            if args.state is not None and conflict.state != args.state:
                continue
            if args.token is not None and conflict.token != args.token:
                continue
            chosen = conflict
            break
        if chosen is None:
            print("schism: no conflict matches that state and token", file=sys.stderr)
            return 2
    else:
        unresolved = project.table.unresolved()
        chosen = unresolved[0] if unresolved else conflicts[0]

    verdicts = {id(v.conflict): v for v in project.verdicts(args.max_len)}
    verdict = verdicts.get(id(chosen))
    if verdict is None:
        pairs = dict((id(c), w) for c, w in all_witnesses(grammar, project.lr1, project.lalr, project.table))
        witness = pairs.get(id(chosen))
    else:
        witness = verdict.witness

    lines = [rule(f"state {chosen.state}", ink)]
    for item in project.lalr.items_of(chosen.state):
        lines.append("  " + item_text(grammar, item).replace("·", ink.yellow("·")))
    lines.append("")
    lines.extend(conflict_lines(grammar, chosen, witness, verdict, ink))
    if verdict is not None and verdict.parses:
        lines.append("")
        lines.append(ink.dim("the two parses"))
        for number, tree in enumerate(verdict.parses, 1):
            lines.append("")
            lines.append(ink.bold(f"tree {number}"))
            lines.extend("  " + line for line in tree_lines(tree, ink))
    print("\n".join(lines))
    return 0


# -- emit ----------------------------------------------------------------


def cmd_emit(args: argparse.Namespace, ink: Ink) -> int:
    project = Project.load(args.grammar)
    unresolved = project.table.unresolved()
    if unresolved and not args.force:
        print(
            f"schism: {plural(len(unresolved), 'conflict')} is unresolved; "
            "fix the grammar or pass --force to pick shift",
            file=sys.stderr,
        )
        return 1
    destination = Path(args.output)
    text = emit_source(project.grammar, project.table, name=destination.stem)
    destination.write_text(text, encoding="utf-8")
    lines = len(text.splitlines())
    print(f"wrote {destination} · {lines} lines · {len(project.lalr.states)} states")
    return 0
