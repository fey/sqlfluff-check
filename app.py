"""Точка входа собранной программы, собирает её build.py.

    sql-check sql/     проверить файлы, параметры как у check_sql.py
    sql-check serve    открыть страницу, параметры как у serve.py
    sql-check          то же, что serve, на свободном порту: удобно для двойного щелчка
"""

import os
import sys
from pathlib import Path

import check_sql
import serve


def restore_library_path():
    # PyInstaller подменяет путь к библиотекам, и системный браузер с ним может не запуститься.
    original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
    if original is not None:
        os.environ["LD_LIBRARY_PATH"] = original
    else:
        os.environ.pop("LD_LIBRARY_PATH", None)


def main():
    # В Windows вывод в конвейер идёт в cp1252 или cp1251, и SQLFluff падает на имени файла с другими буквами.
    # Кодировку меняем до импорта SQLFluff, он запоминает потоки вывода.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    # check_sql.py запускает SQLFluff как «python -m sqlfluff», здесь вместо python сама программа.
    if sys.argv[1:3] == ["-m", "sqlfluff"]:
        from sqlfluff.cli.commands import cli

        del sys.argv[1:3]
        return cli()
    if len(sys.argv) == 1:
        sys.argv += ["serve", "--port", "0"]
    if sys.argv[1] == "serve":
        del sys.argv[1]
        restore_library_path()
        return serve.main(Path(__file__).resolve().parent / "page")
    return check_sql.main()


if __name__ == "__main__":
    sys.exit(main())
