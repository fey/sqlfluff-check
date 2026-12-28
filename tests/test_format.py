"""Форматтер проверяется так, как его вызывает DBeaver: stderr смешан с результатом."""

import subprocess
import unittest

from test_check_sql import BINARY, SCRIPT

COMMAND = [BINARY] if BINARY else ["uv", "run", "--quiet", "--script", str(SCRIPT)]


def run(sql, *args):
    result = subprocess.run(
        [*COMMAND, "--format", *args], input=sql.encode(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    return result.returncode, result.stdout.decode()


class FormatTest(unittest.TestCase):
    def test_query_is_formatted(self):
        source = "select a.id,b.name from orders a join users b on a.id=b.id where b.name='Имя' and a.id=:id"
        expected = (
            "SELECT\n    a.id,\n    b.name\nFROM orders AS a\nINNER JOIN users AS b ON a.id = b.id\n"
            "WHERE b.name = 'Имя' AND a.id = :id"
        )
        self.assertEqual(run(source), (0, expected))
        self.assertEqual(run(expected), (0, expected))

    def test_line_endings_are_kept(self):
        self.assertEqual(run("select 1;\r\nselect 2;\r\n"), (0, "SELECT 1;\r\nSELECT 2;\r\n"))

    def test_broken_query_is_returned_as_is(self):
        for source in ("select from from\r\n", "select 1 where ((", "привет ${x"):
            with self.subTest(source):
                self.assertEqual(run(source), (1, source))

    def test_empty_input(self):
        self.assertEqual(run("\n"), (0, "\n"))

    def test_dialect(self):
        for dialect in ("flink", "prostore"):
            with self.subTest(dialect):
                self.assertEqual(run("select 1", "--dialect", dialect), (0, "SELECT 1"))


if __name__ == "__main__":
    unittest.main()
