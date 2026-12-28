"""Примеры форматирования из tests/format/<диалект>/: <имя>.in.sql это запрос, <имя>.out.sql ожидаемый вид."""

import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor

from test_check_sql import TESTS
from test_format import COMMAND


def run(source, dialect):
    # Сравниваем байты: в Windows git может выдать файлы с CRLF, форматтер их сохраняет.
    result = subprocess.run(
        [*COMMAND, "--format", "--dialect", dialect], input=source, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    return result.returncode, result.stdout


class FormatFilesTest(unittest.TestCase):
    maxDiff = None

    def test_examples(self):
        sources = sorted((TESTS / "format").glob("*/*.in.sql"))
        self.assertTrue(sources)
        # Каждый пример проверяется дважды: готовый вид при повторном форматировании не меняется.
        cases = []
        for source in sources:
            expected = source.with_name(source.name.replace(".in.sql", ".out.sql"))
            cases += [(source, expected), (expected, expected)]
        with ThreadPoolExecutor(4) as pool:
            results = pool.map(lambda case: run(case[0].read_bytes(), case[0].parent.name), cases)
            for (source, expected), (code, result) in zip(cases, results):
                with self.subTest(f"{source.parent.name}/{source.name}"):
                    self.assertEqual(result.decode(), expected.read_bytes().decode())
                    self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
