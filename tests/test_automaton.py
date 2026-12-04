"""LR(1) construction and the merge that turns it into LALR(1)."""

import unittest

from schism.automaton import build_lalr, build_lr1, core_text, item_text, lookaheads
from schism.grammar import AUGMENTED
from support import DANGLING, EXPR, GAP, JSON, grammar


class ConstructionTest(unittest.TestCase):
    def test_state_counts_for_the_four_example_grammars(self):
        expected = {
            EXPR: (32, 17),
            DANGLING: (17, 10),
            GAP: (14, 13),
            JSON: (56, 26),
        }
        for text, (canonical, merged) in expected.items():
            with self.subTest(start=grammar(text).start):
                g = grammar(text)
                self.assertEqual(len(build_lr1(g).states), canonical)
                self.assertEqual(len(build_lalr(g).states), merged)

    def test_merging_never_creates_states(self):
        for text in (EXPR, DANGLING, GAP, JSON):
            g = grammar(text)
            self.assertLessEqual(len(build_lalr(g).states), len(build_lr1(g).states))

    def test_the_start_state_contains_every_start_production(self):
        g = grammar(GAP)
        lr1 = build_lr1(g)
        items = lr1.items_of(0)
        self.assertIn((0, 0, "$"), items)
        for index in g.by_lhs[g.start]:
            self.assertTrue(any(item[0] == index and item[1] == 0 for item in items))

    def test_every_canonical_state_belongs_to_exactly_one_merged_state(self):
        g = grammar(GAP)
        lr1 = build_lr1(g)
        lalr = build_lalr(g)
        seen = [state for members in lalr.members for state in members]
        self.assertEqual(sorted(seen), list(range(len(lr1.states))))
        self.assertEqual(len(seen), len(set(seen)))

    def test_a_merged_state_has_the_core_of_its_members(self):
        g = grammar(GAP)
        lr1 = build_lr1(g)
        lalr = build_lalr(g)
        for state, members in enumerate(lalr.members):
            for member in members:
                self.assertEqual(lalr.core(state), lr1.core(member))

    def test_lookaheads_are_the_union_of_the_merged_states(self):
        g = grammar(GAP)
        lalr = build_lalr(g)
        state = next(
            number
            for number in range(len(lalr.states))
            if any(prod == 5 and dot == 1 for prod, dot, _ in lalr.items_of(number))
        )
        sets = lookaheads(lalr, state)
        self.assertEqual(sets[(5, 1)], {"d", "e"})
        self.assertEqual(sets[(6, 1)], {"d", "e"})

    def test_transitions_survive_the_merge(self):
        g = grammar(GAP)
        lr1 = build_lr1(g)
        lalr = build_lalr(g)
        where = {}
        for state, members in enumerate(lalr.members):
            for member in members:
                where[member] = state
        for (state, symbol), target in lr1.transitions.items():
            self.assertEqual(lalr.transitions[(where[state], symbol)], where[target])

    def test_item_text_puts_the_dot_where_it_belongs(self):
        g = grammar("s : 'a' 'b' ;")
        lr1 = build_lr1(g)
        texts = [item_text(g, item) for state in range(len(lr1.states)) for item in lr1.items_of(state)]
        self.assertIn("s → a · b, $", texts)
        self.assertIn("s → a b ·, $", texts)
        self.assertEqual(core_text(g, (1, 1)), "s → a · b")

    def test_the_augmented_start_is_the_only_production_with_index_zero(self):
        g = grammar(GAP)
        self.assertEqual(g.productions[0].lhs, AUGMENTED)
        self.assertTrue(all(p.lhs != AUGMENTED for p in g.productions[1:]))


if __name__ == "__main__":
    unittest.main()
