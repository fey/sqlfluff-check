#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["sqlfluff==4.6.1"]
# ///
"""Проверка SQL по общим правилам команды.

    uv run check_sql.py sql/                    каталог, рекурсивно
    uv run check_sql.py a.sql b.sql             отдельные файлы
    uv run check_sql.py --dialect flink jobs/   диалект задан вручную
    uv run check_sql.py --format < a.sql        отформатировать запрос для редактора

Код выхода: 0 всё чисто, 1 есть нарушения, 2 проверять нечего или ошибка запуска.
"""

import argparse
import configparser
import io
import logging
import os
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

# В Windows команда не бывает длиннее 32767 символов, файлы передаются частями.
MAX_COMMAND = 30000

SKIP_DIRS = {".git", ".venv", ".deps", "node_modules"}

# CP01 ключевые слова в верхнем регистре
# AL01 псевдоним таблицы через AS
# AM04 без SELECT *
# AM05 тип соединения указан явно: INNER JOIN, LEFT JOIN
CONFIG = """\
[sqlfluff]
rules = CP01,AL01,AM04,AM05
templater = raw
large_file_skip_byte_limit = 0

[sqlfluff:rules:capitalisation.keywords]
capitalisation_policy = upper

[sqlfluff:rules:aliasing.table]
aliasing = explicit

[sqlfluff:rules:ambiguous.join]
fully_qualify_join_types = inner
"""


# Необязательный файл с правилами рядом с программой. Его настройки заменяют встроенные.
USER_CONFIG = "sql-check.cfg"


def user_config_path():
    program = sys.executable if getattr(sys, "frozen", False) else __file__
    path = Path(program).resolve().parent / USER_CONFIG
    return path if path.is_file() else None


def make_config(name, layout=False):
    """Собирает настройки SQLFluff: встроенные, поверх них файл пользователя, поверх диалект."""
    parser = configparser.ConfigParser(delimiters="=", interpolation=None)
    parser.optionxform = str
    parser.read_string(CONFIG)
    path = user_config_path()
    if path:
        try:
            parser.read_string(path.read_text(encoding="utf-8-sig"), source=str(path))
        except UnicodeDecodeError:
            raise ValueError(f"Файл {path} нужно сохранить в UTF-8") from None
        except configparser.Error as error:
            raise ValueError(f"Ошибка в файле правил. {error}") from None
    main_section = parser["sqlfluff"]
    main_section["dialect"] = DIALECTS[name]
    if name in PARSE_ERRORS_AS_WARNINGS:
        main_section["warnings"] = ",".join(filter(None, [main_section.get("warnings"), "PRS"]))
    if layout:
        main_section["rules"] += ",layout"  # форматтер ещё расставляет отступы и переносы
    result = io.StringIO()
    parser.write(result)
    return result.getvalue()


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


def split(files):
    batch, length = [], 0
    for file in map(str, files):
        if batch and length + len(file) + 3 > MAX_COMMAND:
            yield batch
            batch, length = [], 0
        batch.append(file)
        length += len(file) + 3  # пробел и кавычки
    yield batch


def lint(name, files):
    with tempfile.TemporaryDirectory() as tmp:
        config = Path(tmp) / "sqlfluff.cfg"
        config.write_text(make_config(name), encoding="utf-8")
        command = [
            sys.executable, "-m", "sqlfluff", "lint",
            "--ignore-local-config", "--config", str(config),
            "--disable-progress-bar",
            "--",
        ]
        env = {**os.environ, "PYTHONUTF8": "1"}
        return max(subprocess.run(command + batch, env=env).returncode for batch in split(files))


def format_sql(sql, name):
    """Возвращает отформатированный запрос или None, если он не разобран."""
    from sqlfluff.core import FluffConfig, Linter

    config = FluffConfig.from_string(make_config(name, layout=True))
    linted = Linter(config=config).lint_string(sql.rstrip() + "\n", fix=True)
    if any(v.rule_code() in ("PRS", "LXR", "TMP") for v in linted.get_violations(filter_warning=False)):
        return None
    tail = sql[len(sql.rstrip()):]
    return linted.fix_string()[0].rstrip() + tail


def format_stdin(name):
    # DBeaver подставляет в запрос всё, что программа напечатала, включая stderr, и не смотрит на код выхода.
    # Поэтому при любой неудаче возвращаем исходный текст, а причину пишем только человеку в терминал.
    logging.disable(logging.CRITICAL)
    source = sys.stdin.buffer.read()
    result, problem = None, "запрос не разобран"
    try:
        text = source.decode("utf-8")
        if not text.strip():
            result = text
        else:
            result = format_sql(text.replace("\r\n", "\n"), name)
            if result is not None and "\r\n" in text:
                result = result.replace("\n", "\r\n")
    except Exception as error:
        problem = str(error)
    sys.stdout.buffer.write(source if result is None else result.encode("utf-8"))
    sys.stdout.buffer.flush()
    if result is None:
        if sys.stderr.isatty():
            print(f"Не отформатировано: {problem}", file=sys.stderr)
        return 1
    return 0


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # в Windows вывод в файл или конвейер идёт в другой кодировке
    parser = argparse.ArgumentParser(description="Проверка SQL по общим правилам команды")
    parser.add_argument("paths", nargs="*", type=Path, help="файлы и каталоги")
    parser.add_argument("--dialect", choices=DIALECTS, help="не определять диалект по пути")
    parser.add_argument("--format", action="store_true", help="отформатировать запрос из stdin в stdout")
    args = parser.parse_args()
    if args.format == bool(args.paths):
        parser.error("укажите файлы и каталоги или один параметр --format")
    if args.format:
        return format_stdin(args.dialect or DEFAULT)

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

    if user_config_path():
        print(f"Правила дополнены из {user_config_path()}", flush=True)
    codes = []
    for name, group in groups.items():
        print(f"\n### {name}, файлов: {len(group)}", flush=True)
        try:
            codes.append(lint(name, group))
        except ValueError as error:
            print(error, file=sys.stderr)
            return 2
    return max(codes)


if __name__ == "__main__":
    sys.exit(main())
