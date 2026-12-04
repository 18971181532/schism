"""The runtime: shift, reduce, accept, and errors that name the alternatives."""

import unittest

from schism.errors import LexError, ParseError
from schism.parse import Parser
from schism.pipeline import Project
from support import DANGLING, EXPR, JSON, NULLABLE, grammar


def parser_for(text):
    g = grammar(text)
    return Parser(g, Project.from_grammar(g).table)


class ParseTest(unittest.TestCase):
    def test_multiplication_binds_tighter_than_addition(self):
        node = parser_for(EXPR).parse("1 + 2 * 3")
        self.assertEqual(node.symbol, "expr")
        self.assertEqual([child.symbol for child in node.children], ["expr", "+", "expr"])
        right = node.children[2]
        self.assertTrue(any(child.symbol == "*" for child in right.children))

    def test_power_is_right_associative(self):
        node = parser_for(EXPR).parse("2 ^ 3 ^ 4")
        right = node.children[2]
        self.assertTrue(any(child.symbol == "^" for child in right.children))

    def test_parentheses_change_the_shape(self):
        node = parser_for(EXPR).parse("(1 + 2) * 3")
        self.assertEqual(node.children[1].symbol, "*")
        self.assertEqual(node.children[0].children[1].children[1].symbol, "+")

    def test_a_json_document_round_trips(self):
        text = '{"a": [1, 2, {"b": null}], "c": "hi"}'
        node = parser_for(JSON).parse(text)
        self.assertEqual(node.text(), '{ "a" : [ 1 , 2 , { "b" : null } ] , "c" : "hi" }')
        self.assertEqual(node.symbol, "value")

    def test_an_empty_sentence_of_a_nullable_grammar(self):
        node = parser_for(NULLABLE).parse("")
        self.assertEqual(node.text(), "")
        self.assertGreaterEqual(node.size(), 3)

    def test_an_unexpected_token_lists_the_expectations(self):
        with self.assertRaises(ParseError) as caught:
            parser_for(EXPR).parse("1 + * 2")
        error = caught.exception
        self.assertIn("unexpected", str(error))
        self.assertEqual(error.expected, ("NUM", "ID", "("))
        self.assertEqual((error.line, error.column), (1, 5))
        self.assertIn("expected", str(error))

    def test_the_end_of_input_is_a_position_too(self):
        with self.assertRaises(ParseError) as caught:
            parser_for(EXPR).parse("")
        error = caught.exception
        self.assertIn("end of input", str(error))
        self.assertEqual((error.line, error.column), (1, 1))

    def test_trailing_input_is_rejected(self):
        with self.assertRaises(ParseError) as caught:
            parser_for(EXPR).parse("1 2")
        self.assertIn("unexpected", str(caught.exception))

    def test_a_nonassociative_chain_says_what_to_do(self):
        text = "%start e\n%token N [0-9]+\n%nonassoc '<'\ne : e '<' e | N ;"
        with self.assertRaises(ParseError) as caught:
            parser_for(text).parse("1 < 2 < 3")
        self.assertIn("parentheses", str(caught.exception))

    def test_an_unknown_character_is_a_lex_error(self):
        with self.assertRaises(LexError):
            parser_for(EXPR).parse("1 @ 2")

    def test_the_trace_shows_both_moves(self):
        trace = []
        parser_for(EXPR).parse("1 + 2", trace=trace)
        self.assertTrue(any("shift" in line for line in trace))
        self.assertTrue(any("reduce" in line for line in trace))
        self.assertTrue(any("accept" in line for line in trace))

    def test_the_tree_can_be_walked(self):
        node = parser_for(DANGLING).parse("if x then y")
        symbols = [item.symbol for item in node.walk()]
        self.assertIn("stmt", symbols)
        self.assertIn("OTHER", symbols)
        self.assertEqual(len(list(node.leaves())), 4)


if __name__ == "__main__":
    unittest.main()
