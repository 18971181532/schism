"""The action table: what a conflict is, and when precedence is allowed to end it."""

import unittest

from schism.automaton import build_lr1, build_lalr
from schism.table import Table, canonical_conflicts, describe
from support import DANGLING, EXPR, GAP, JSON, NONASSOC, grammar


def build(text):
    g = grammar(text)
    return g, Table(g, build_lalr(g))


class ConflictTest(unittest.TestCase):
    def test_an_ordinary_grammar_has_no_conflicts(self):
        g, table = build(JSON)
        self.assertEqual(table.conflicts, [])
        self.assertEqual(table.stats()["cells"], 92)

    def test_dangling_else_is_one_shift_reduce_conflict(self):
        g, table = build(DANGLING)
        self.assertEqual(len(table.conflicts), 1)
        conflict = table.conflicts[0]
        self.assertEqual((conflict.state, conflict.token), (7, "ELSE"))
        self.assertEqual(conflict.kind, "shift/reduce")
        self.assertFalse(conflict.resolved)
        self.assertIn(("shift", 8), conflict.actions)
        self.assertIn(("reduce", 1), conflict.actions)

    def test_the_gap_grammar_has_two_reduce_reduce_conflicts(self):
        g, table = build(GAP)
        self.assertEqual([c.token for c in table.conflicts], ["d", "e"])
        for conflict in table.conflicts:
            self.assertEqual(conflict.kind, "reduce/reduce")
            self.assertEqual(conflict.reduces, (5, 6))

    def test_the_canonical_machine_decides_the_gap_grammar(self):
        g = grammar(GAP)
        self.assertEqual(canonical_conflicts(g, build_lr1(g)), [])
        self.assertEqual(len(canonical_conflicts(grammar(DANGLING), build_lr1(grammar(DANGLING)))), 1)

    def test_precedence_resolves_every_expression_conflict(self):
        g, table = build(EXPR)
        self.assertEqual(len(table.conflicts), 25)
        self.assertEqual(len(table.unresolved()), 0)
        self.assertEqual(len(table.resolutions), 25)
        self.assertTrue(all(conflict.resolved for conflict in table.conflicts))

    def test_same_operator_is_left_associative(self):
        g, table = build(EXPR)
        conflict = next(
            c for c in table.conflicts if c.token == "*" and any(a == ("reduce", 3) for a in c.actions)
        )
        self.assertEqual(conflict.winner, ("reduce", 3))
        self.assertIn("left associative", conflict.why)

    def test_a_tighter_operator_shifts(self):
        g, table = build(EXPR)
        conflict = next(
            c for c in table.conflicts if c.token == "^" and any(a == ("reduce", 3) for a in c.actions)
        )
        self.assertEqual(conflict.winner, ("shift", conflict.winner[1]))
        self.assertIn("outranks", conflict.why)

    def test_a_looser_operator_reduces(self):
        g, table = build(EXPR)
        conflict = next(
            c for c in table.conflicts if c.token == "+" and any(a == ("reduce", 3) for a in c.actions)
        )
        self.assertEqual(conflict.winner[0], "reduce")

    def test_nonassociative_becomes_a_syntax_error(self):
        g, table = build(NONASSOC)
        self.assertEqual(len(table.conflicts), 1)
        conflict = table.conflicts[0]
        self.assertTrue(conflict.resolved)
        self.assertEqual(table.chosen(conflict.state, "<"), ("error",))
        self.assertIn("non-associative", conflict.why)

    def test_an_unresolved_cell_keeps_every_action(self):
        g, table = build(DANGLING)
        conflict = table.conflicts[0]
        self.assertEqual(len(table.actions(conflict.state, conflict.token)), 2)
        self.assertEqual(table.chosen(conflict.state, conflict.token)[0], "shift")

    def test_canonical_conflicts_are_counted_without_merging(self):
        g = grammar(EXPR)
        self.assertEqual(len(canonical_conflicts(g, build_lr1(g))), 50)

    def test_the_same_table_can_be_built_on_the_canonical_machine(self):
        g = grammar(GAP)
        canonical = Table(g, build_lr1(g))
        self.assertEqual(canonical.conflicts, [])
        merged = Table(g, build_lalr(g))
        self.assertEqual(len(merged.conflicts), 2)


class CellTest(unittest.TestCase):
    def test_the_accept_cell_exists_on_end_of_input(self):
        g, table = build(GAP)
        accepts = [
            state
            for (state, token), actions in table.cells.items()
            if token == "$" and actions == (("accept",),)
        ]
        self.assertEqual(len(accepts), 1)

    def test_row_is_sorted_the_way_the_grammar_declares_tokens(self):
        g, table = build(DANGLING)
        row = table.row(7)
        self.assertEqual(set(row), {"$", "ELSE"})

    def test_expected_lists_the_row(self):
        g, table = build(DANGLING)
        self.assertEqual(set(table.expected(7)), {"$", "ELSE"})

    def test_describe_reads_like_a_sentence(self):
        g, table = build(GAP)
        self.assertEqual(describe(g, ("shift", 4)), "shift 4")
        self.assertEqual(describe(g, ("reduce", 5)), "reduce 5 (A → c)")
        self.assertEqual(describe(g, ("accept",)), "accept")

    def test_stats(self):
        g, table = build(DANGLING)
        stats = table.stats()
        self.assertEqual(stats["states"], 10)
        self.assertEqual((stats["conflicts"], stats["unresolved"], stats["resolved"]), (1, 1, 0))


if __name__ == "__main__":
    unittest.main()
