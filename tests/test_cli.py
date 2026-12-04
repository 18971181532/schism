"""The command line, exercised as a subprocess.

Every assertion here goes through the same path a user does: argv in, bytes
out, exit code.  That is the only way to catch the bugs that live between the
parts — a `--color` that is only accepted in one position, a JSON stream with a
progress line mixed into it, a Windows newline that makes a diff noisy.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(*args, stdin=None, cwd=None):
    return subprocess.run(
        [sys.executable, "-m", "schism", *args],
        cwd=str(cwd or ROOT),
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "NO_COLOR": "", "PYTHONIOENCODING": "utf-8"},
    )


class CheckTest(unittest.TestCase):
    def test_a_clean_grammar_exits_zero(self):
        result = run("--color", "never", "check", "grammars/expr.g")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("all conflicts resolved", result.stdout)
        self.assertIn("the table decides every cell", result.stdout)

    def test_dangling_else_exits_one_and_says_ambiguous(self):
        result = run("--color", "never", "check", "grammars/dangling.g")
        self.assertEqual(result.returncode, 1)
        self.assertIn("ambiguous", result.stdout)
        self.assertIn("witness", result.stdout)
        self.assertIn("IF OTHER THEN OTHER", result.stdout)

    def test_the_gap_grammar_says_merge_artifact(self):
        result = run("--color", "never", "check", "grammars/lalr-gap.g")
        self.assertEqual(result.returncode, 1)
        self.assertIn("merge artifact", result.stdout)
        self.assertEqual(result.stdout.count("merge artifact"), 2)

    def test_json_is_json_and_nothing_else(self):
        result = run("check", "grammars/lalr-gap.g", "--json")
        payload = json.loads(result.stdout)
        self.assertEqual(payload["unresolved"], 2)
        self.assertEqual(payload["states"], {"canonical": 14, "lalr": 13})
        self.assertEqual([c["token"] for c in payload["conflicts"]], ["d", "e"])
        self.assertEqual(payload["conflicts"][0]["verdict"], "merge")
        self.assertTrue(payload["conflicts"][0]["replayed"])

    def test_all_shows_the_resolutions(self):
        result = run("--color", "never", "check", "grammars/expr.g", "--all")
        self.assertEqual(result.returncode, 0)
        self.assertIn("resolved", result.stdout)
        self.assertIn("left associative", result.stdout)

    def test_a_missing_file_is_a_usage_error(self):
        result = run("check", "grammars/nope.g")
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot read", result.stderr)


class ParseTest(unittest.TestCase):
    def test_an_expression_prints_a_tree(self):
        result = run("--color", "never", "parse", "grammars/expr.g", "-e", "1 + 2 * 3")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("── tree", result.stdout)
        self.assertIn("├─", result.stdout)
        self.assertIn("NUM '1'", result.stdout)

    def test_stdin_works(self):
        result = run("--color", "never", "parse", "grammars/json.g", stdin='{"a": 1}')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("STRING", result.stdout)

    def test_an_error_prints_the_line_and_a_caret(self):
        result = run("--color", "never", "parse", "grammars/expr.g", "-e", "1 + * 2")
        self.assertEqual(result.returncode, 1)
        self.assertIn("unexpected", result.stderr)
        self.assertIn("1 + * 2", result.stderr)
        self.assertIn("^", result.stderr)

    def test_trace_is_printed_before_the_tree(self):
        result = run("--color", "never", "parse", "grammars/expr.g", "-e", "1+2", "--trace")
        self.assertEqual(result.returncode, 0)
        self.assertIn("── trace", result.stdout)
        self.assertIn("shift", result.stdout)
        self.assertIn("── tree", result.stdout)

    def test_a_bad_grammar_does_not_crash(self):
        result = run("parse", "grammars/expr.g", "-e", "1 @ 2")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no token starts", result.stderr)


class TableTest(unittest.TestCase):
    def test_one_state_can_be_printed(self):
        result = run("--color", "never", "table", "grammars/dangling.g", "--state", "7")
        self.assertEqual(result.returncode, 0)
        self.assertIn("state 7", result.stdout)
        self.assertIn("shift 8", result.stdout)
        self.assertIn("reduce 1", result.stdout)

    def test_a_state_that_does_not_exist_is_refused(self):
        result = run("table", "grammars/dangling.g", "--state", "999")
        self.assertEqual(result.returncode, 2)
        self.assertIn("no state", result.stderr)

    def test_table_json_has_items_and_actions(self):
        result = run("table", "grammars/dangling.g", "--state", "7", "--json")
        payload = json.loads(result.stdout)
        self.assertIn("items", payload["7"])
        self.assertIn("ELSE", payload["7"]["actions"])


class EmitTest(unittest.TestCase):
    def test_an_unresolved_grammar_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "out.py"
            result = run("emit", "grammars/dangling.g", "-o", str(target))
            self.assertEqual(result.returncode, 1)
            self.assertIn("unresolved", result.stderr)
            self.assertFalse(target.exists())

    def test_force_writes_a_parser_that_runs(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "out.py"
            result = run("emit", "grammars/dangling.g", "-o", str(target), "--force")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(target.exists())
            run_parser = subprocess.run(
                [sys.executable, str(target)],
                input="if x then if y then z else w",
                capture_output=True,
                text=True,
                encoding="utf-8",
                cwd=directory,
            )
            self.assertEqual(run_parser.returncode, 0, run_parser.stderr)
            self.assertIn("stmt", run_parser.stdout)

    def test_the_written_file_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "math.py"
            result = run("--color", "never", "emit", "grammars/expr.g", "-o", str(target))
            self.assertIn("wrote", result.stdout)
            self.assertIn("states", result.stdout)


class OutputTest(unittest.TestCase):
    def test_version_is_available_twice(self):
        self.assertIn("schism 1.0.0", run("--version").stdout)
        self.assertIn("schism 1.0.0", run("version").stdout)

    def test_color_never_has_no_escape_codes(self):
        result = run("--color", "never", "check", "grammars/dangling.g")
        self.assertNotIn("\x1b[", result.stdout)

    def test_color_always_has_them(self):
        result = run("--color", "always", "check", "grammars/dangling.g")
        self.assertIn("\x1b[", result.stdout)

    def test_color_is_accepted_after_the_command_too(self):
        result = run("check", "grammars/dangling.g", "--color", "never")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("\x1b[", result.stdout)

    def test_explain_defaults_to_the_first_unresolved_conflict(self):
        result = run("--color", "never", "explain", "grammars/dangling.g")
        self.assertEqual(result.returncode, 0)
        self.assertIn("the two parses", result.stdout)
        self.assertIn("tree 1", result.stdout)
        self.assertIn("tree 2", result.stdout)

    def test_demo_runs(self):
        result = run("--color", "never", "demo")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("4/4 claims hold", result.stdout)


if __name__ == "__main__":
    unittest.main()
