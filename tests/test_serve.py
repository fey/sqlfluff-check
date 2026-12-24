import re
import subprocess
import unittest
from pathlib import Path
from urllib.request import urlopen

SCRIPT = Path(__file__).parent.parent / "serve.py"


class ServeTest(unittest.TestCase):
    def test_page_files_are_served(self):
        command = ["uv", "run", "--script", str(SCRIPT), "--port", "0", "--no-open"]
        with subprocess.Popen(command, stdout=subprocess.PIPE, text=True) as server:
            try:
                url = re.search(r"http://\S+/", server.stdout.readline()).group()
                self.assertIn("Проверка SQL", urlopen(url).read().decode())
                self.assertIn("CONFIG", urlopen(url + "check_sql.py").read().decode())
                worker = urlopen(url + "worker.js")
                self.assertEqual(worker.headers.get_content_type(), "text/javascript")
                self.assertEqual(worker.headers["Cache-Control"], "no-cache")
            finally:
                server.terminate()


if __name__ == "__main__":
    unittest.main()
