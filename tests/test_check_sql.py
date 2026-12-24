"""Запуск: uv run python -m unittest discover tests"""

import subprocess
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).parent
SCRIPT = TESTS.parent / "check_sql.py"


def check(*args):
    return subprocess.run(
        ["uv", "run", "--script", str(SCRIPT), *map(str, args)],
        capture_output=True, text=True,
    )


class CheckSqlTest(unittest.TestCase):
    def test_good_files_pass(self):
        result = check(TESTS / "good")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for dialect in ("postgres", "flink", "prostore"):
            self.assertIn(f"### {dialect}, файлов: 1", result.stdout)

    def test_all_rules_are_reported(self):
        for dialect in ("postgres", "prostore"):
            with self.subTest(dialect):
                result = check(TESTS / "bad" / dialect)
                self.assertEqual(result.returncode, 1)
                for rule in ("CP01", "AL01", "AM04", "AM05"):
                    self.assertIn(rule, result.stdout)

    def test_flink_violation_fails(self):
        result = check(TESTS / "bad" / "flink")
        self.assertEqual(result.returncode, 1)
        self.assertIn("### flink", result.stdout)

    def test_syntax_error_fails(self):
        result = check("--dialect", "postgres", TESTS / "bad" / "syntax")
        self.assertEqual(result.returncode, 1)
        self.assertIn("PRS", result.stdout)

    def test_unparsed_prostore_is_visible(self):
        result = check(TESTS / "good" / "prostore")
        self.assertEqual(result.returncode, 0)
        self.assertIn("PRS", result.stdout)

    def test_nothing_to_check(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(check(empty).returncode, 2)
            self.assertEqual(check(Path(empty) / "nope").returncode, 2)


if __name__ == "__main__":
    unittest.main()
