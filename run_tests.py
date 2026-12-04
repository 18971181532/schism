#!/usr/bin/env python3
"""Run the whole suite without needing pytest.

    python run_tests.py            # all of it
    python run_tests.py -q         # quieter
    python run_tests.py test_table # one module

The tests import each other's fixtures through ``support``, so ``tests/`` is
both the discovery root and a path entry; that is the same arrangement
``python -m unittest discover -s tests -t tests`` uses.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main(argv: list[str]) -> int:
    quiet = "-q" in argv
    words = [word for word in argv if not word.startswith("-")]
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "tests"))
    loader = unittest.defaultTestLoader
    if words:
        names = [f"test_{word}" if not word.startswith("test_") else word for word in words]
        suite = loader.loadTestsFromNames(names)
    else:
        suite = loader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT / "tests"))
    result = unittest.TextTestRunner(verbosity=1 if quiet else 2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
