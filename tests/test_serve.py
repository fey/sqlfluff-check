import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from urllib.request import urlopen

SCRIPT = Path(__file__).parent.parent / "serve.py"
sys.path.insert(0, str(SCRIPT.parent))

from serve import Handler  # noqa: E402

BINARY = os.environ.get("SQL_CHECK_BIN")
COMMAND = [BINARY, "serve"] if BINARY else ["uv", "run", "--script", str(SCRIPT)]


class ServeTest(unittest.TestCase):
    def test_page_files_are_served(self):
        command = [*COMMAND, "--port", "0", "--no-open"]
        with subprocess.Popen(command, stdout=subprocess.PIPE, encoding="utf-8") as server:
            try:
                url = re.search(r"http://\S+/", server.stdout.readline()).group()
                self.assertIn("Проверка SQL", urlopen(url).read().decode())
                self.assertIn("CONFIG", urlopen(url + "check_sql.py").read().decode())
                worker = urlopen(url + "worker.js")
                self.assertEqual(worker.headers.get_content_type(), "text/javascript")
                self.assertEqual(worker.headers["Cache-Control"], "no-cache")
                self.assertIn("CDN = ", worker.read().decode())
            finally:
                server.terminate()

    def test_pyodide_types_do_not_depend_on_system(self):
        self.assertEqual(Handler.extensions_map[".mjs"], "text/javascript")
        self.assertEqual(Handler.extensions_map[".wasm"], "application/wasm")


if __name__ == "__main__":
    unittest.main()
