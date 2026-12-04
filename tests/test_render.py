"""Layout: the parts that decide how a report looks, tested without a terminal."""

import unittest

from schism.ink import Ink
from schism.render import WIDTH, columns, conflict_lines, plural, rule, tree_lines, witness_text
from schism.verdict import classify
from schism.witness import all_witnesses
from support import DANGLING, EXPR, GAP, grammar
from schism.parse import Parser
from schism.pipeline import Project

INK = Ink("never")


class TextTest(unittest.TestCase):
    def test_plural(self):
        self.assertEqual(plural(1, "conflict"), "1 conflict")
        self.assertEqual(plural(2, "conflict"), "2 conflicts")
        self.assertEqual(plural(2, "match", "matches"), "2 matches")

    def test_columns_pad_before_the_last_column(self):
        rows = columns([["a", "bb"], ["ccc", "d"]])
        self.assertEqual(rows, ["a    bb", "ccc  d"])

    def test_columns_with_headers(self):
        rows = columns([["1", "x"]], headers=["state", "action"])
        self.assertEqual(rows[0], "state  action")

    def test_a_rule_is_the_width_it_says(self):
        line = rule("demo", INK)
        self.assertEqual(len(line), WIDTH)
        self.assertTrue(line.startswith("── demo"))
        self.assertTrue(line.endswith("─"))


class TreeTest(unittest.TestCase):
    def setUp(self):
        g = grammar(EXPR)
        self.node = Parser(g, Project.from_grammar(g).table).parse("1 + 2 * 3")

    def test_the_root_comes_first(self):
        lines = tree_lines(self.node, INK)
        self.assertEqual(lines[0], "expr")
        self.assertTrue(lines[1].startswith("├─ "))
        self.assertTrue(lines[-1].startswith("   ") or lines[-1].startswith("│"))

    def test_every_child_but_the_last_uses_a_tee(self):
        lines = tree_lines(self.node, INK)
        top = [line for line in lines if line.startswith("├─") or line.startswith("└─")]
        self.assertEqual(len(top), 3)
        self.assertTrue(top[-1].startswith("└─"))

    def test_literals_can_be_hidden(self):
        lines = tree_lines(self.node, INK, hide={"+"})
        self.assertFalse(any("'+'" in line for line in lines))
        self.assertTrue(any("'*'" in line for line in lines))

    def test_a_terminal_shows_its_text(self):
        lines = tree_lines(self.node, INK)
        self.assertTrue(any("NUM '1'" in line for line in lines))


class ConflictTextTest(unittest.TestCase):
    def test_the_witness_marks_the_token(self):
        g = grammar(GAP)
        project = Project.from_grammar(g)
        _, witness = all_witnesses(g, project.lr1, project.lalr, project.table)[0]
        self.assertEqual(witness_text(witness, INK), "a c · d")

    def test_an_ambiguous_conflict_reads_well(self):
        g = grammar(DANGLING)
        project = Project.from_grammar(g)
        verdict = classify(g, project.lr1, project.lalr, project.table)[0]
        lines = "\n".join(
            conflict_lines(g, verdict.conflict, verdict.witness, verdict, INK)
        )
        self.assertIn("state 7", lines)
        self.assertIn("witness", lines)
        self.assertIn("replay", lines)
        self.assertIn("ambiguous", lines)
        self.assertIn("2 parses", lines)

    def test_a_merge_artifact_reads_well(self):
        g = grammar(GAP)
        project = Project.from_grammar(g)
        verdict = classify(g, project.lr1, project.lalr, project.table)[0]
        lines = "\n".join(conflict_lines(g, verdict.conflict, verdict.witness, verdict, INK))
        self.assertIn("merge artifact", lines)
        self.assertIn("canonical", lines)

    def test_a_resolved_conflict_names_the_winner(self):
        g = grammar(EXPR)
        project = Project.from_grammar(g)
        verdict = classify(g, project.lr1, project.lalr, project.table)[0]
        lines = "\n".join(conflict_lines(g, verdict.conflict, verdict.witness, verdict, INK))
        self.assertIn("resolved", lines)
        self.assertIn("✓", lines)


if __name__ == "__main__":
    unittest.main()
