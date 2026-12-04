"""Recognition and tree enumeration: the independent second opinion."""

import unittest

from schism.forest import completions, recognize, token_stream, trees, viable_prefix
from support import DANGLING, EXPR, GAP, JSON, NULLABLE, grammar


def forest(text, kinds, cap=4):
    return trees(grammar(text), token_stream(kinds), cap=cap)


class RecognitionTest(unittest.TestCase):
    def test_a_sentence_is_recognised(self):
        self.assertTrue(recognize(grammar(DANGLING), ["IF", "OTHER", "THEN", "OTHER"]))
        self.assertTrue(recognize(grammar(JSON), ["{", "STRING", ":", "NUMBER", "}"]))

    def test_a_non_sentence_is_not(self):
        g = grammar(DANGLING)
        self.assertFalse(recognize(g, ["IF", "THEN"]))
        self.assertFalse(recognize(g, ["OTHER", "OTHER"]))

    def test_a_prefix_is_viable_until_it_is_not(self):
        g = grammar(DANGLING)
        self.assertTrue(viable_prefix(g, ["IF", "OTHER", "THEN"]))
        self.assertFalse(viable_prefix(g, ["IF", "IF"]))
        self.assertTrue(viable_prefix(g, []))

    def test_completions_lists_what_can_come_next_in_declaration_order(self):
        g = grammar(DANGLING)
        self.assertEqual(completions(g, ["IF", "OTHER", "THEN"]), ["IF", "OTHER"])
        self.assertEqual(completions(g, ["IF", "IF"]), [])

    def test_the_empty_string_is_a_sentence_of_a_nullable_grammar(self):
        g = grammar(NULLABLE)
        self.assertTrue(recognize(g, []))
        self.assertEqual(len(trees(g, [], cap=4).trees), 1)


class TreeTest(unittest.TestCase):
    def test_the_flat_expression_grammar_is_ambiguous(self):
        self.assertEqual(len(forest(EXPR, ["NUM", "+", "NUM", "*", "NUM"]).trees), 2)

    def test_parentheses_leave_one_parse(self):
        kinds = ["(", "NUM", "+", "NUM", ")", "*", "NUM"]
        self.assertEqual(len(forest(EXPR, kinds).trees), 1)

    def test_dangling_else_has_two_parses(self):
        kinds = ["IF", "OTHER", "THEN", "IF", "OTHER", "THEN", "OTHER", "ELSE", "OTHER"]
        found = forest(DANGLING, kinds)
        self.assertEqual(len(found.trees), 2)
        self.assertFalse(found.truncated)
        self.assertNotEqual(found.trees[0], found.trees[1])

    def test_the_gap_grammar_is_unambiguous(self):
        self.assertEqual(len(forest(GAP, ["a", "c", "d"]).trees), 1)
        self.assertEqual(len(forest(GAP, ["a", "c", "e"]).trees), 1)

    def test_every_tree_covers_the_input(self):
        kinds = ["IF", "OTHER", "THEN", "OTHER"]
        tree = forest(DANGLING, kinds).trees[0]
        self.assertEqual([token.kind for token in tree.leaves()], kinds)
        self.assertEqual(tree.symbol, "stmt")

    def test_a_cap_stops_the_enumeration(self):
        kinds = ["NUM", "+", "NUM", "+", "NUM"]
        found = forest(EXPR, kinds, cap=1)
        self.assertEqual(len(found.trees), 1)
        self.assertTrue(found.truncated)

    def test_synthetic_tokens_carry_their_kind(self):
        tokens = token_stream(["NUM", "+"])
        self.assertEqual([token.kind for token in tokens], ["NUM", "+"])
        self.assertEqual(tokens[0].text, "NUM")


if __name__ == "__main__":
    unittest.main()
