"""The three verdicts, and the bound on the third one."""

import unittest

from schism.automaton import build_lr1, build_lalr
from schism.table import Table, canonical_conflicts
from schism.verdict import ambiguous_sentences, classify, signature, unique, visited_cells
from support import DANGLING, EXPR, GAP, grammar


def project(text):
    g = grammar(text)
    lr1 = build_lr1(g)
    lalr = build_lalr(g)
    return g, lr1, lalr, Table(g, lalr)


class VerdictTest(unittest.TestCase):
    def test_dangling_else_is_proved_ambiguous(self):
        g, lr1, lalr, table = project(DANGLING)
        verdicts = classify(g, lr1, lalr, table)
        self.assertEqual(len(verdicts), 1)
        verdict = verdicts[0]
        self.assertEqual(verdict.kind, "ambiguous")
        self.assertEqual(verdict.sentence, ("IF", "OTHER", "THEN", "IF", "OTHER", "THEN", "OTHER", "ELSE", "OTHER"))
        self.assertEqual(len(verdict.parses), 2)
        self.assertNotEqual(signature(verdict.parses[0]), signature(verdict.parses[1]))
        self.assertTrue(verdict.witness.replayed)

    def test_the_sentence_really_visits_the_cell(self):
        g, lr1, lalr, table = project(DANGLING)
        verdict = classify(g, lr1, lalr, table)[0]
        cells = visited_cells(g, table, verdict.sentence)
        self.assertIn((verdict.conflict.state, verdict.conflict.token), cells)

    def test_the_gap_conflicts_are_merge_artifacts(self):
        g, lr1, lalr, table = project(GAP)
        verdicts = classify(g, lr1, lalr, table)
        self.assertEqual([v.kind for v in verdicts], ["merge", "merge"])
        for verdict in verdicts:
            self.assertIn("canonical", verdict.note)
            self.assertFalse(verdict.parses)
        self.assertEqual(canonical_conflicts(g, lr1), [])

    def test_resolved_conflicts_are_reported_but_not_classified(self):
        g, lr1, lalr, table = project(EXPR)
        verdicts = classify(g, lr1, lalr, table)
        self.assertEqual(len(verdicts), 25)
        self.assertTrue(all(v.kind == "resolved" for v in verdicts))
        self.assertTrue(all(v.note for v in verdicts))

    def test_a_grammar_that_is_not_lr1_and_not_ambiguous(self):
        text = "%start s\n%token a = \"a\"\ns : a s a | a ;"
        g, lr1, lalr, table = project(text)
        verdicts = classify(g, lr1, lalr, table)
        self.assertTrue(verdicts)
        self.assertEqual(verdicts[0].kind, "not-lr1")
        self.assertIn("no ambiguous sentence", verdicts[0].note)

    def test_the_ambiguity_search_is_bounded(self):
        g, lr1, lalr, table = project(DANGLING)
        verdicts = classify(g, lr1, lalr, table, max_len=6)
        self.assertEqual(verdicts[0].kind, "not-lr1")
        self.assertIn("up to 6 tokens", verdicts[0].note)

    def test_the_search_returns_sentences_in_order_and_stops(self):
        g = grammar(DANGLING)
        search = ambiguous_sentences(g, max_len=9, limit=1)
        self.assertEqual(len(search.sentences), 1)
        self.assertFalse(search.truncated)
        self.assertGreater(search.visited, 0)

    def test_unique_removes_repeated_trees(self):
        g = grammar(GAP)
        from schism.forest import token_stream, trees

        found = trees(g, token_stream(["a", "c", "d"]), cap=4).trees
        self.assertEqual(len(found), 1)
        self.assertEqual(len(unique(found + found)), 1)


if __name__ == "__main__":
    unittest.main()
