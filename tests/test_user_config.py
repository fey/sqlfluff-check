"""Файл sql-check.cfg рядом с программой дополняет встроенные правила."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_check_sql import BINARY, SCRIPT


class UserConfigTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.sql = self.folder / "a.sql"
        self.sql.write_text("select * from orders o;\n", encoding="utf-8")
        if BINARY:
            self.command = [BINARY]
            self.config = Path(BINARY).resolve().parent / "sql-check.cfg"
            self.assertFalse(self.config.exists(), "рядом с программой уже есть sql-check.cfg")
            self.addCleanup(self.config.unlink, missing_ok=True)
        else:
            script = shutil.copy(SCRIPT, self.folder)
            self.command = ["uv", "run", "--quiet", "--script", str(script)]
            self.config = self.folder / "sql-check.cfg"

    def run_program(self, *args, sql=None):
        return subprocess.run([*self.command, *map(str, args)], input=sql, capture_output=True, encoding="utf-8")

    def test_check_uses_file(self):
        self.config.write_text("# мои правила\n[sqlfluff]\nrules = AL01\n", encoding="utf-8-sig")
        result = self.run_program(self.sql)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("sql-check.cfg", result.stdout)
        self.assertIn("AL01", result.stdout)
        self.assertNotIn("CP01", result.stdout)
        self.assertNotIn("AM04", result.stdout)

    def test_format_uses_file_and_keeps_other_rules(self):
        self.config.write_text(
            "[sqlfluff:rules:capitalisation.keywords]\ncapitalisation_policy = upper\n", encoding="utf-8"
        )
        result = self.run_program("--format", sql="select  id from orders o")
        self.assertEqual((result.returncode, result.stdout), (0, "SELECT id\n  FROM orders AS o"))

    def test_prostore_warning_survives(self):
        self.config.write_text("[sqlfluff]\nwarnings = CP01\n", encoding="utf-8")
        self.sql.write_text("create logical table t (id int);\n", encoding="utf-8")
        result = self.run_program("--dialect", "prostore", self.sql)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_broken_file(self):
        for content in ("rules = AL01\n".encode(), "[sqlfluff]\n# правила\n".encode("cp1251")):
            with self.subTest(content):
                self.config.write_bytes(content)
                result = self.run_program(self.sql)
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertIn("sql-check.cfg", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                result = self.run_program("--format", sql="select 1")
                self.assertEqual((result.stdout, result.stderr), ("select 1", ""))


if __name__ == "__main__":
    unittest.main()
