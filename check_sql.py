#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["sqlfluff==4.6.1"]
# ///
"""Проверка SQL по общим правилам команды.

    uv run check_sql.py sql/                    каталог, рекурсивно
    uv run check_sql.py a.sql b.sql             отдельные файлы
    uv run check_sql.py --dialect flink jobs/   диалект задан вручную

Код выхода: 0 всё чисто, 1 есть нарушения, 2 проверять нечего или ошибка запуска.
"""

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

# Диалект выбирается по имени файла или каталога, ближайшее к файлу совпадение важнее.
# Слева часть имени, справа ключ из DIALECTS.
PATH_HINTS = {
    "postgres": "postgres",
    "flink": "flink",
    "prostor": "prostore",
}
DEFAULT = "postgres"

# Наше имя -> диалект SQLFluff. Своего диалекта у Prostore нет, берём общий.
DIALECTS = {"postgres": "postgres", "flink": "flink", "prostore": "ansi"}

# Для этих диалектов неразобранный синтаксис даёт предупреждение и не роняет проверку.
PARSE_ERRORS_AS_WARNINGS = {"prostore"}

SKIP_DIRS = {".git", ".venv", "node_modules"}

# CP01 ключевые слова в верхнем регистре
# AL01 псевдоним таблицы через AS
# AM04 без SELECT *
# AM05 тип соединения указан явно: INNER JOIN, LEFT JOIN
CONFIG = """\
[sqlfluff]
rules = CP01,AL01,AM04,AM05
templater = raw
large_file_skip_byte_limit = 0
{extra}
[sqlfluff:rules:capitalisation.keywords]
capitalisation_policy = upper

[sqlfluff:rules:aliasing.table]
aliasing = explicit

[sqlfluff:rules:ambiguous.join]
fully_qualify_join_types = inner
"""


def find_files(paths):
    files = set()
    for path in paths:
        if not path.exists():
            raise FileNotFoundError(path)
        if path.is_file():
            files.add(path)
            continue
        for file in path.rglob("*"):
            inside = file.relative_to(path).parts
            if file.is_file() and file.suffix.lower() == ".sql" and not SKIP_DIRS & set(inside):
                files.add(file)
    return sorted(files)


def detect_dialect(file):
    for part in reversed(file.resolve().parts):
        for hint, dialect in PATH_HINTS.items():
            if hint in part.lower():
                return dialect
    return DEFAULT


def lint(name, files):
    extra = "warnings = PRS\n" if name in PARSE_ERRORS_AS_WARNINGS else ""
    with tempfile.TemporaryDirectory() as tmp:
        config = Path(tmp) / "sqlfluff.cfg"
        config.write_text(CONFIG.format(extra=extra), encoding="utf-8")
        command = [
            sys.executable, "-m", "sqlfluff", "lint",
            "--ignore-local-config", "--config", str(config),
            "--dialect", DIALECTS[name], "--disable-progress-bar",
            "--", *map(str, files),
        ]
        return subprocess.run(command).returncode


def main():
    parser = argparse.ArgumentParser(description="Проверка SQL по общим правилам команды")
    parser.add_argument("paths", nargs="+", type=Path, help="файлы и каталоги")
    parser.add_argument("--dialect", choices=DIALECTS, help="не определять диалект по пути")
    args = parser.parse_args()

    try:
        files = find_files(args.paths)
    except FileNotFoundError as error:
        print(f"Нет такого пути: {error}", file=sys.stderr)
        return 2
    if not files:
        print("Файлы .sql не найдены", file=sys.stderr)
        return 2

    groups = {}
    for file in files:
        groups.setdefault(args.dialect or detect_dialect(file), []).append(file)

    codes = []
    for name, group in groups.items():
        print(f"\n### {name}, файлов: {len(group)}", flush=True)
        codes.append(lint(name, group))
    return max(codes)


if __name__ == "__main__":
    sys.exit(main())
