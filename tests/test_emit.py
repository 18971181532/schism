"""The emitted parser: a file that has never heard of this package."""

import types
import unittest

from schism.emit import source as emit_source
from schism.table import Table
from schism.automaton import build_lalr
from support import EXPR, JSON, grammar

_EXPR_GRAMMAR = grammar(EXPR)
SRC = emit_source(_EXPR_GRAMMAR, Table(_EXPR_GRAMMAR, build_lalr(_EXPR_GRAMMAR)), name="calc")


def load(src=SRC):
    module = types.ModuleType("generated_parser")
    exec(compile(src, "generated_parser.py", "exec"), module.__dict__)
    return module


class EmitTest(unittest.TestCase):
    def test_the_source_does_not_import_the_generator(self):
        self.assertNotIn("import schism", SRC)
        self.assertNotIn("from schism", SRC)

    def test_the_source_is_python(self):
        compile(SRC, "calc.py", "exec")

    def test_it_carries_the_tables_and_the_rules(self):
        for needle in ("TOKENS =", "ACTIONS =", "GOTO =", "PRODUCTIONS =", "IGNORES ="):
            self.assertIn(needle, SRC)

    def test_the_generated_parser_parses(self):
        module = load()
        tree = module.parse("1 + 2 * 3")
        self.assertEqual(tree.text(), "1 + 2 * 3")
        self.assertEqual(tree.symbol, "expr")

    def test_precedence_survives_the_move(self):
        module = load()
        tree = module.parse("1 + 2 * 3")
        self.assertEqual(tree.children[1].text(), "+")
        self.assertEqual(tree.children[2].children[1].text(), "*")

    def test_whitespace_and_comments_are_still_ignored(self):
        g = grammar('%start s\n%ignore "#[^\\n]*"\n%token X = "x"\ns : X ;')
        src = emit_source(g, Table(g, build_lalr(g)))
        module = load(src)
        self.assertEqual(module.parse("# hello\nx # tail").text(), "x")

    def test_an_error_names_the_position(self):
        module = load()
        with self.assertRaises(module.ParseError) as caught:
            module.parse("1 + * 2")
        error = caught.exception
        self.assertEqual((error.line, error.column), (1, 5))
        self.assertIn("expected", str(error))

    def test_a_json_parser_also_survives(self):
        g = grammar(JSON)
        module = load(emit_source(g, Table(g, build_lalr(g))))
        tree = module.parse('{"a": [1, true, null]}')
        self.assertEqual(tree.symbol, "value")

    def test_the_tree_pretty_print_is_indented(self):
        module = load()
        lines = module.parse("1 + 2").pretty()
        self.assertEqual(lines[0], "expr")
        self.assertTrue(any(line.startswith("├─") or line.startswith("└─") for line in lines[1:]))


if __name__ == "__main__":
    unittest.main()
