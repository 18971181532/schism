"""The demo: three grammars, three different reasons to have a conflict.

Each act makes a claim and then checks it against the machine it just built.
If a claim stops holding, the demo exits non-zero — a demo that only prints is
a screenshot, not evidence.

The grammar texts live here as well as in ``grammars/`` so that ``schism demo``
works from an installed package; ``tests/test_demo.py`` asserts the two copies
describe the same language.
"""

from __future__ import annotations

import importlib.util
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from .automaton import build_lr1, build_lalr
from .emit import source as emit_source
from .dsl import parse_text
from .ink import Ink
from .parse import Parser
from .render import plural, rule, tree_lines
from .table import Table, canonical_conflicts
from .verdict import signature
from .witness import all_witnesses

TEXTS: Dict[str, str] = {
    "expr": """
%start expr
%token NUM  [0-9]+
%token ID   [A-Za-z_][A-Za-z0-9_]*
%left '+' '-'
%left '*' '/'
%right '^'
expr : expr '+' expr | expr '-' expr | expr '*' expr
     | expr '/' expr | expr '^' expr
     | '(' expr ')' | NUM | ID ;
""",
    "dangling": """
%start stmt
%token IF    = "if"
%token THEN  = "then"
%token ELSE  = "else"
%token OTHER [a-z]+
stmt : IF expr THEN stmt
     | IF expr THEN stmt ELSE stmt
     | OTHER ;
expr : OTHER ;
""",
    "lalr-gap": """
%start s
%token a = "a"
%token b = "b"
%token c = "c"
%token d = "d"
%token e = "e"
s : a A d | b A e | a B e | b B d ;
A : c ;
B : c ;
""",
}


def _project(name: str):
    grammar = parse_text(TEXTS[name], f"grammars/{name}.g")
    lr1 = build_lr1(grammar)
    lalr = build_lalr(grammar)
    return grammar, lr1, lalr, Table(grammar, lalr)


def _has(node, symbol: str) -> bool:
    if node.symbol == symbol:
        return True
    return any(_has(child, symbol) for child in node.children)


def _line(ink: Ink, text: str) -> None:
    print(text)


def act_one(ink: Ink) -> bool:
    grammar, lr1, lalr, table = _project("expr")
    print(rule("1 · precedence settles it", ink))
    print(
        f"  grammars/expr.g   {len(grammar.productions) - 1} productions · "
        f"{len(table.conflicts)} conflicts · {len(table.unresolved())} left"
    )
    print()
    parser = Parser(grammar, table)
    root = parser.parse("1 + 2 * 3")
    for line in tree_lines(root, ink):
        print("  " + line)
    plus = next(
        node
        for node in root.walk()
        if node.prod is not None and any(child.symbol == "+" for child in node.children)
    )
    left, right = plus.children[0], plus.children[2]
    grouped = not _has(left, "*") and _has(right, "*")
    power = parser.parse("2 ^ 3 ^ 4")
    leans_right = _has(power.children[2], "^")
    print()
    print(
        "  "
        + (ink.green("ok") if grouped else ink.bad("no"))
        + "  the product sits under the sum"
        + "  ·  "
        + (ink.green("ok") if leans_right else ink.bad("no"))
        + "  ^ leans right"
    )
    return grouped and leans_right


def act_two(ink: Ink) -> bool:
    grammar, lr1, lalr, table = _project("dangling")
    print()
    print(rule("2 · the grammar really is ambiguous", ink))
    pairs = all_witnesses(grammar, lr1, lalr, table)
    conflict, witness = pairs[0]
    print(f"  grammars/dangling.g   {conflict.kind} in state {conflict.state} on {conflict.token}")
    print(f"  witness               {witness.shown() if witness else 'none'}")
    from .verdict import classify

    verdict = classify(grammar, lr1, lalr, table)[0]
    print(f"  verdict               {ink.red('ambiguous')} · {len(verdict.parses)} parses")
    print(f"  sentence              {' '.join(verdict.sentence)}")
    for number, tree in enumerate(verdict.parses, 1):
        print()
        print(ink.dim(f"  parse {number}"))
        for line in tree_lines(tree, ink):
            print("    " + line)
    distinct = len({signature(tree) for tree in verdict.parses}) == 2
    return verdict.kind == "ambiguous" and distinct


def act_three(ink: Ink) -> bool:
    grammar, lr1, lalr, table = _project("lalr-gap")
    print()
    print(rule("3 · the conflict is in the table, not the grammar", ink))
    conflicts = table.conflicts
    canon = canonical_conflicts(grammar, lr1)
    print(
        f"  grammars/lalr-gap.g   {plural(len(conflicts), 'conflict')} after merging · "
        f"{plural(len(canon), 'conflict')} before"
    )
    for conflict in conflicts:
        print(f"    state {conflict.state} on {conflict.token}: " + " vs ".join(a[0] for a in conflict.actions))
    from .verdict import classify

    kinds = [verdict.kind for verdict in classify(grammar, lr1, lalr, table)]
    print(
        f"  verdict               {ink.green('merge artifact')} · "
        f"{kinds.count('merge')}/{len(kinds)} conflicts disappear without the merge"
    )
    sentences = [["a", "c", "d"], ["a", "c", "e"], ["b", "c", "d"], ["b", "c", "e"]]
    canonical_parser = Parser(grammar, Table(grammar, lr1))
    merged_parser = Parser(grammar, table)
    canonical_ok = [kinds for kinds in sentences if _parses(canonical_parser, kinds)]
    merged_fail = [kinds for kinds in sentences if not _parses(merged_parser, kinds)]
    print()
    print(f"  canonical LR(1)   {len(canonical_ok)}/4   " + " · ".join(" ".join(s) for s in sentences))
    print(f"  merged LALR       {4 - len(merged_fail)}/4   lost " + ", ".join(" ".join(s) for s in merged_fail))
    print(
        "  "
        + ink.dim(
            "the merged state cannot tell which c it just read, so it reduces A "
            "and the context asks for B"
        )
    )
    return (
        len(canon) == 0
        and kinds == ["merge", "merge"]
        and len(canonical_ok) == 4
        and len(merged_fail) == 2
    )


def _parses(parser: Parser, kinds: Sequence[str]) -> bool:
    try:
        parser.parse(" ".join(kinds))
        return True
    except Exception:
        return False


def act_four(ink: Ink) -> bool:
    grammar, lr1, lalr, table = _project("expr")
    print()
    print(rule("4 · the table leaves home", ink))
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "arithmetic.py"
        path.write_text(emit_source(grammar, table, name="arithmetic"), encoding="utf-8")
        spec = importlib.util.spec_from_file_location("arithmetic_generated", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)  # type: ignore[union-attr]
        tree = module.parse("(1 + 2) * 3")
        text = tree.text()
        lines = len(path.read_text(encoding="utf-8").splitlines())
    print(f"  emitted arithmetic.py  {lines} lines · no import of schism")
    print(f"  it parses '(1 + 2) * 3' and returns {text!r}")
    return text == "( 1 + 2 ) * 3"


def run(ink: Optional[Ink] = None) -> int:
    ink = ink or Ink()
    print(ink.bold("schism") + ink.dim("  ·  a parser generator that shows where the grammar splits"))
    results: List[bool] = []
    for act in (act_one, act_two, act_three, act_four):
        try:
            results.append(bool(act(ink)))
        except Exception as error:  # pragma: no cover - a broken build, shown plainly
            print(ink.bad(f"  the act raised {type(error).__name__}: {error}"))
            results.append(False)
    print()
    if all(results):
        print(ink.ok(f"{len(results)}/{len(results)} claims hold"))
        return 0
    print(ink.bad(f"{sum(results)}/{len(results)} claims hold"))
    return 1
