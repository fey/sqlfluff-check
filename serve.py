#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Открывает страницу проверки SQL локально: uv run serve.py [--port 8000] [--no-open]"""

import argparse
import sys
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import check_sql


class Handler(SimpleHTTPRequestHandler):
    # В Windows типы берутся из реестра и бывают неверными, тогда браузер не запустит worker.js и Pyodide.
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript",
        ".mjs": "text/javascript",
        ".wasm": "application/wasm",
    }

    def do_GET(self):
        if self.path.split("?")[0] != f"/{check_sql.USER_CONFIG}":
            return super().do_GET()
        # Файл правил лежит рядом с программой, а не в каталоге страницы. Нет файла, значит пустой ответ.
        path = check_sql.user_config_path()
        data = path.read_bytes() if path else b""
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def end_headers(self):
        # Правка правил в check_sql.py видна сразу после обновления страницы.
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *args):
        pass


def main(root=Path(__file__).resolve().parent):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # в Windows вывод в файл или конвейер идёт в другой кодировке
    parser = argparse.ArgumentParser(description="Страница проверки SQL на своём компьютере")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-open", action="store_true", help="не открывать браузер")
    args = parser.parse_args()

    handler = partial(Handler, directory=str(root))
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    except OSError as error:
        print(f"Порт {args.port} не открылся ({error}). Укажите другой: --port 8001", file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"Страница открыта на {url}, остановить: Ctrl+C", flush=True)
    if not args.no_open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
