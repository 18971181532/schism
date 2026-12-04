"""The demo is a claim, so it is tested like one."""

import contextlib
import io
import unittest
from pathlib import Path

from schism.demo import TEXTS, run
from schism.dsl import parse_text
from schism.ink import Ink

ROOT = Path(__file__).resolve().parent.parent


class DemoTest(unittest.TestCase):
    def test_every_claim_holds(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = run(Ink("never"))
        output = buffer.getvalue()
        self.assertEqual(code, 0, output)
        self.assertIn("4/4 claims hold", output)
        self.assertIn("ambiguous", output)
        self.assertIn("merge artifact", output)

    def test_the_output_is_deterministic(self):
        first, second = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(first):
            run(Ink("never"))
        with contextlib.redirect_stdout(second):
            run(Ink("never"))
        self.assertEqual(first.getvalue(), second.getvalue())

    def test_the_embedded_grammars_match_the_files(self):
        for name, text in TEXTS.items():
            with self.subTest(grammar=name):
                embedded = parse_text(text, f"demo:{name}")
                on_disk = parse_text((ROOT / "grammars" / f"{name}.g").read_text(encoding="utf-8"), name)
                self.assertEqual(
                    [(p.lhs, p.rhs, p.prec, p.assoc) for p in embedded.productions],
                    [(p.lhs, p.rhs, p.prec, p.assoc) for p in on_disk.productions],
                )
                self.assertEqual(
                    [(spec.name, spec.pattern) for spec in embedded.tokens.values()],
                    [(spec.name, spec.pattern) for spec in on_disk.tokens.values()],
                )

    def test_the_demo_shows_three_different_verdicts(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            run(Ink("never"))
        output = buffer.getvalue()
        self.assertIn("canonical LR(1)   4/4", output)
        self.assertIn("merged LALR       2/4", output)
        self.assertIn("lost a c e, b c d", output)


if __name__ == "__main__":
    unittest.main()
