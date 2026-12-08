"""Run the Hexlang test suite: ``python -m hexlang.selfcheck``."""

from __future__ import annotations

import unittest


def main() -> int:
    loader = unittest.defaultTestLoader
    suite = unittest.TestSuite(
        [
            loader.loadTestsFromName("hexlang.test_hexlang"),
            loader.loadTestsFromName("hexlang.test_server"),
            loader.loadTestsFromName("hexlang.tests.test_compat"),
            loader.loadTestsFromName("hexlang.tests.test_great"),
            loader.loadTestsFromName("hexlang.tests.test_studio"),
            loader.loadTestsFromName("hexlang.tests.test_book"),
        ]
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
