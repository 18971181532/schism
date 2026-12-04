"""The file format and the checks that run before the table is built."""

import unittest

from schism.errors import GrammarError
from schism.dsl import parse_text
from schism.grammar import AUGMENTED, EOF
from support import EXPR, GAP, JSON, NULLABLE, grammar


class FormatTest(unittest.TestCase):
    def test_start_defaults_to_the_first_rule(self):
        g = grammar("s : 'x' | t ;\nt : 'y' ;")
        self.assertEqual(g.start, "s")

    def test_an_explicit_start_is_honoured(self):
        g = grammar("%start t\ns : 'y' ;\nt : 'x' | s ;")
        self.assertEqual(g.start, "t")

    def test_an_augmented_production_is_prepended(self):
        g = grammar("s : 'x' ;")
        self.assertEqual(g.productions[0].lhs, AUGMENTED)
        self.assertEqual(g.productions[0].rhs, ("s",))

    def test_a_literal_token_equals_the_text_it_matches(self):
        g = grammar("%start e\n%token PLUS = \"+\"\n%token N [0-9]+\ne : e PLUS e | N ;")
        self.assertEqual(g.tokens["PLUS"].pattern, r"\+")
        self.assertTrue(g.tokens["PLUS"].literal)

    def test_a_quoted_pattern_is_a_regular_expression(self):
        g = grammar(JSON)
        self.assertEqual(g.tokens["STRING"].pattern, '"[^"]*"')
        self.assertFalse(g.tokens["STRING"].literal)

    def test_a_literal_in_a_production_becomes_a_token(self):
        g = grammar("e : e '+' e | 'n' ;")
        self.assertIn("+", g.tokens)
        self.assertEqual(g.tokens["+"].pattern, r"\+")

    def test_ignore_patterns_may_be_quoted_or_bare(self):
        g = grammar('%start s\n%ignore "#[^\\n]*"\n%ignore %s+\ns : \'x\' ;')
        self.assertEqual(g.ignores, ["#[^\\n]*", "%s+"])

    def test_production_precedence_is_the_rightmost_terminal(self):
        g = grammar(EXPR)
        plus = next(p for p in g.productions if p.rhs == ("expr", "+", "expr"))
        atom = next(p for p in g.productions if p.rhs == ("NUM",))
        self.assertEqual((plus.prec, plus.assoc), (1, "left"))
        self.assertEqual((atom.prec, atom.assoc), (0, ""))

    def test_power_is_right_associative(self):
        g = grammar(EXPR)
        power = next(p for p in g.productions if p.rhs == ("expr", "^", "expr"))
        self.assertEqual(power.assoc, "right")

    def test_multiple_productions_on_one_line(self):
        g = grammar("s : 'a' ;\ns : 'b' ;")
        self.assertEqual(len(g.productions), 3)

    def test_a_production_may_span_lines(self):
        g = grammar("s : 'a'\n  | 'b'\n  | 'c'\n  ;")
        self.assertEqual(len(g.productions), 4)

    def test_comments_are_stripped_from_productions(self):
        g = grammar("s : 'a' # the letter\n  | 'b' ;")
        self.assertEqual(len(g.productions), 3)

    def test_stats_counts_the_user_productions(self):
        g = grammar(GAP)
        self.assertEqual(g.stats(), {"productions": 6, "terminals": 5, "nonterminals": 3})


class DerivedSetsTest(unittest.TestCase):
    def test_first_of_an_expression(self):
        g = grammar(EXPR)
        self.assertEqual(g.first(["expr"]), {"NUM", "ID", "("})
        self.assertEqual(g.first(["expr", "+", "expr"]), {"NUM", "ID", "("})
        self.assertEqual(g.first(["NUM", "+"]), {"NUM"})

    def test_nullable_symbols(self):
        g = grammar(NULLABLE)
        self.assertEqual(g.nullable, {"a", "b", "s"})
        self.assertTrue(g.nullable)
        self.assertEqual(g.first(["s"]), {"X", "Y"})

    def test_a_nullable_start_has_length_zero(self):
        g = grammar(NULLABLE)
        self.assertEqual(g.minlen["s"], 0)
        self.assertEqual(g.shortest["s"], ())

    def test_shortest_string_for_the_gap_grammar(self):
        g = grammar(GAP)
        self.assertEqual(g.minlen["s"], 3)
        self.assertEqual(g.shortest["s"], ("a", "c", "d"))

    def test_dollar_is_a_terminal_with_length_zero(self):
        g = grammar(EXPR)
        self.assertIn(EOF, g.terminals)
        self.assertEqual(g.minlen[EOF], 0)


class RejectionTest(unittest.TestCase):
    def assertRejected(self, text, fragment):
        with self.assertRaises(GrammarError) as caught:
            parse_text(text, "t.g")
        self.assertIn(fragment, str(caught.exception))
        return caught.exception

    def test_a_file_without_productions(self):
        self.assertRejected("%start s\n%token X = \"x\"\n", "no productions")

    def test_a_missing_semicolon(self):
        self.assertRejected("s : 'x'", "missing its ';'")

    def test_an_undefined_symbol(self):
        self.assertRejected("s : 'x' y ;", "neither a token nor a nonterminal")

    def test_a_duplicate_production(self):
        error = self.assertRejected("s : 'x' ;\ns : 'x' ;", "defined twice")
        self.assertIn("t.g:1", str(error))

    def test_an_unreachable_nonterminal(self):
        self.assertRejected("s : 'x' ;\nt : 'y' ;", "unreachable")

    def test_a_nonterminal_that_never_finishes(self):
        self.assertRejected("s : t ;\nt : t 'x' ;", "never derive a terminal string")

    def test_a_cycle_that_reads_nothing(self):
        self.assertRejected("s : a | 'x' ;\na : s ;", "without reading anything")

    def test_an_unknown_start(self):
        self.assertRejected("%start t\ns : 'x' ;", "start symbol")

    def test_a_token_that_is_also_a_nonterminal(self):
        self.assertRejected("%start s\n%token s = \"s\"\ns : 'x' ;", "both a token and a nonterminal")

    def test_a_bad_regular_expression(self):
        self.assertRejected("%start s\n%token X [0-9\ns : X ;", "unterminated character set")

    def test_a_literal_that_shadows_another_token(self):
        self.assertRejected(
            "%start s\n%token X = \"x\"\ns : 'x' ;", "already token"
        )

    def test_a_reserved_token_name(self):
        self.assertRejected("%start s\n%token $ = \"x\"\ns : 'x' ;", "not a valid token name")

    def test_an_invalid_nonterminal_name(self):
        self.assertRejected("s-t : 'x' ;", "not a valid nonterminal name")

    def test_a_token_without_a_pattern(self):
        self.assertRejected("%start s\n%token X\ns : X ;", "needs a pattern")

    def test_an_unknown_directive(self):
        self.assertRejected("%start s\n%wibble\ns : 'x' ;", "unknown directive")

    def test_precedence_for_an_undeclared_token(self):
        self.assertRejected("%start s\n%left X\ns : 'y' ;", "not a declared token")

    def test_precedence_given_twice(self):
        self.assertRejected(
            "%start s\n%token X = \"x\"\n%left X\n%right X\ns : X ;", "precedence twice"
        )

    def test_an_empty_literal(self):
        self.assertRejected("%start s\n%token X = \"\"\ns : X ;", "empty literal")

    def test_two_statements_on_one_line_are_rejected(self):
        with self.assertRaises(GrammarError) as caught:
            parse_text("s : 'x' ; t : 'y' ;", "t.g")
        self.assertIn("after ';'", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
