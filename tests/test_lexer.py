"""Tokens: maximal munch, positions, and the two ways lexing stops."""

import unittest

from schism.errors import LexError
from schism.grammar import EOF
from schism.lexer import Lexer, show_stream, token_kinds
from support import DANGLING, EXPR, JSON, grammar


class LexingTest(unittest.TestCase):
    def setUp(self):
        self.lexer = Lexer(grammar(EXPR))

    def kinds(self, text):
        return token_kinds(self.lexer.tokens(text))

    def test_a_simple_stream(self):
        self.assertEqual(self.kinds("1 + x"), ("NUM", "+", "ID", EOF))

    def test_the_end_of_input_is_always_a_token(self):
        tokens = self.lexer.tokens("")
        self.assertEqual(len(tokens), 1)
        self.assertEqual(tokens[0].kind, EOF)
        self.assertEqual((tokens[0].line, tokens[0].column), (1, 1))

    def test_a_keyword_beats_an_identifier_of_the_same_length(self):
        lexer = Lexer(grammar(DANGLING))
        self.assertEqual(token_kinds(lexer.tokens("if")), ("IF", EOF))
        self.assertEqual(token_kinds(lexer.tokens("ifx")), ("OTHER", EOF))

    def test_the_longest_match_wins(self):
        g = grammar("%start s\n%token ONE = \"1\"\n%token NUM [0-9]+\ns : NUM ;")
        lexer = Lexer(g)
        self.assertEqual(token_kinds(lexer.tokens("123")), ("NUM", EOF))

    def test_positions_are_one_based_and_follow_newlines(self):
        tokens = self.lexer.tokens("1 + x\n  * 2")
        star = tokens[3]
        self.assertEqual(star.kind, "*")
        self.assertEqual((star.line, star.column), (2, 3))
        self.assertEqual(star.text, "*")

    def test_whitespace_is_ignored_without_being_declared(self):
        self.assertEqual(self.kinds("1\t+\n 2"), ("NUM", "+", "NUM", EOF))

    def test_a_declared_ignore_hides_comments(self):
        g = grammar('%start s\n%ignore "#[^\\n]*"\ns : \'x\' ;')
        lexer = Lexer(g)
        self.assertEqual(token_kinds(lexer.tokens("# note\nx # tail")), ("x", EOF))

    def test_an_unknown_character_names_its_position(self):
        with self.assertRaises(LexError) as caught:
            self.lexer.tokens("1 + @")
        self.assertIn("line 1, column 5", str(caught.exception))

    def test_a_pattern_that_matches_nothing_does_not_loop(self):
        g = grammar("%start s\n%token EMPTY a*\ns : 'b' ;")
        lexer = Lexer(g)
        with self.assertRaises(LexError):
            lexer.tokens("c")

    def test_a_string_keeps_its_quotes(self):
        lexer = Lexer(grammar(JSON))
        tokens = lexer.tokens('"a b"')
        self.assertEqual(tokens[0].kind, "STRING")
        self.assertEqual(tokens[0].text, '"a b"')

    def test_show_stream_is_for_diagnostics(self):
        self.assertEqual(show_stream(self.lexer.tokens("1+2")), "NUM + NUM $")


if __name__ == "__main__":
    unittest.main()
