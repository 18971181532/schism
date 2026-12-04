"""Witnesses: the shortest input that reaches a cell, and the replay that checks it."""

import unittest

from schism.automaton import build_lr1, build_lalr
from schism.table import Table
from schism.witness import all_witnesses, check_lengths, shortest_witness
from support import DANGLING, EXPR, GAP, grammar


def build(text):
    g = grammar(text)
    lr1 = build_lr1(g)
    lalr = build_lalr(g)
    return g, lr1, lalr, Table(g, lalr)


class WitnessTest(unittest.TestCase):
    def test_dangling_else_has_a_five_token_witness(self):
        g, lr1, lalr, table = build(DANGLING)
        conflict = table.conflicts[0]
        witness = shortest_witness(g, lr1, lalr, table, conflict)
        self.assertIsNotNone(witness)
        self.assertEqual(witness.tokens, ("IF", "OTHER", "THEN", "OTHER", "ELSE"))
        self.assertTrue(witness.replayed)
        self.assertIn("state 7", witness.note)
        self.assertIn("4 token", witness.note)

    def test_the_witness_is_a_viable_prefix(self):
        from schism.forest import viable_prefix

        g, lr1, lalr, table = build(DANGLING)
        witness = all_witnesses(g, lr1, lalr, table)[0][1]
        self.assertTrue(viable_prefix(g, witness.prefix))

    def test_every_conflict_gets_one(self):
        for text, count in ((DANGLING, 1), (GAP, 2), (EXPR, 25)):
            g, lr1, lalr, table = build(text)
            pairs = all_witnesses(g, lr1, lalr, table)
            self.assertEqual(len(pairs), count)
            for conflict, witness in pairs:
                self.assertIsNotNone(witness)
                self.assertTrue(witness.replayed, witness.note)

    def test_the_gap_witness_leads_with_the_shortest_context(self):
        g, lr1, lalr, table = build(GAP)
        pairs = all_witnesses(g, lr1, lalr, table)
        self.assertEqual([w.tokens for _, w in pairs], [("a", "c", "d"), ("a", "c", "e")])
        self.assertTrue(all(w.length() == 3 for _, w in pairs))

    def test_a_resolved_conflict_also_has_a_witness(self):
        g, lr1, lalr, table = build(EXPR)
        conflict = next(c for c in table.conflicts if c.token == "*")
        witness = shortest_witness(g, lr1, lalr, table, conflict)
        self.assertIsNotNone(witness)
        self.assertTrue(witness.replayed)
        self.assertEqual(witness.tokens[-1], "*")

    def test_the_witness_names_the_token_and_the_prefix(self):
        g, lr1, lalr, table = build(GAP)
        witness = all_witnesses(g, lr1, lalr, table)[0][1]
        self.assertEqual(witness.token, "d")
        self.assertEqual(witness.prefix, ("a", "c"))
        self.assertEqual(witness.shown(), "a c d")

    def test_check_lengths_picks_the_shortest(self):
        g, lr1, lalr, table = build(GAP)
        witnesses = [w for _, w in all_witnesses(g, lr1, lalr, table)]
        self.assertEqual(check_lengths(witnesses).length(), 3)
        self.assertIsNone(check_lengths([]))


if __name__ == "__main__":
    unittest.main()
