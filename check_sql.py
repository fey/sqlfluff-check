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

# CP01 ключевые слова в нижнем регистре
# AL01 псевдоним таблицы через AS
# AM04 без SELECT *
# AM05 тип соединения указан явно: INNER JOIN, LEFT JOIN
CONFIG = """\
[sqlfluff]
rules = CP01,AL01,AM04,AM05
templater = raw
large_file_skip_byte_limit = 0

[sqlfluff:rules:capitalisation.keywords]
capitalisation_policy = lower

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
        main_section["rules"] += ",layout,CP04"  # форматтер ещё расставляет пробелы и меняет регистр NULL и TRUE
        keywords, literals = "sqlfluff:rules:capitalisation.keywords", "sqlfluff:rules:capitalisation.literals"
        if literals not in parser:
            parser[literals] = {"capitalisation_policy": parser[keywords]["capitalisation_policy"]}
        # Строки запроса разбивает align(), а эти правила при переносе уводят комментарии на другое место.
        main_section["exclude_rules"] = ",".join(filter(None, [main_section.get("exclude_rules"), "LT05,LT09"]))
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


# Раскладка запроса. Ключевые слова прижаты вправо, поля и условия стоят колонкой:
#
#    select a.id,
#           b.name
#      from orders as a
# left join users as b
#        on a.id = b.id
#     where a.id = 1
#       and b.name = 'x'
#
# Самое длинное ключевое слово запроса начинается с левого края. Пробелы внутри строк уже расставил SQLFluff.
MAX_LINE = 120
MAX_KEYWORD = 10  # у более длинных (left outer join) выравнивается только первое слово
CLAUSES = [
    phrase.split() for phrase in (
        "insert into", "delete from", "on conflict", "group by", "order by", "union all", "except all",
        "intersect all", "select", "from", "where", "having", "qualify", "window", "limit", "offset",
        "fetch", "returning", "union", "except", "intersect", "minus",
    )
]
JOIN_WORDS = {"natural", "inner", "cross", "left", "right", "full", "outer", "semi", "anti", "asof"}
LISTS = {"select", "from", "set", "values", "with"}
CONDITIONS = {"where", "having", "qualify", "on"}
QUERY_STARTS = {"select", "with"}
PAIRS = {"(": ")", "[": "]", "case": "end"}


class Token:
    def __init__(self, segment, gap):
        self.text = segment.raw
        self.gap = gap  # пробелы и переносы перед словом
        self.comment = segment.is_type("comment")
        word = self.text.lower()
        # У имён и строк ключ пустой, поэтому колонку offset не спутать с ключевым словом.
        self.key = word if segment.is_type("keyword") or word in {"and", "or", "(", ")", "[", "]", ",", ";"} else ""


def closing(tokens, start):
    """Номер скобки или END, которые закрывают скобку или CASE."""
    opened = tokens[start].key
    closed = PAIRS[opened]
    depth = 0
    for index in range(start, len(tokens)):
        depth += (tokens[index].key == opened) - (tokens[index].key == closed)
        if not depth:
            return index
    raise ValueError("нет закрывающей скобки")


def top_level(tokens):
    """Номера слов вне скобок и CASE. От скобок и CASE виден только номер начала."""
    index = 0
    while index < len(tokens):
        yield index
        index = closing(tokens, index) + 1 if tokens[index].key in PAIRS else index + 1


def first_key(tokens):
    return next((token.key for token in tokens if not token.comment), "")


def cut(tokens, starts):
    return [tokens[start:end] for start, end in zip(starts, [*starts[1:], len(tokens)]) if start < end]


def split_commas(tokens):
    """Запятая и комментарий на той же строке остаются у предыдущего элемента."""
    starts = [0]
    for index in top_level(tokens):
        if tokens[index].key == ",":
            index += 1
            while index < len(tokens) and tokens[index].comment and "\n" not in tokens[index].gap:
                index += 1
            starts.append(index)
    return cut(tokens, starts)


def split_conditions(tokens):
    starts, between = [0], 0
    for index in top_level(tokens):
        key = tokens[index].key
        if key == "between":
            between += 1
        elif key == "and" and between:
            between -= 1
        elif key in {"and", "or"}:
            starts.append(index)
    return cut(tokens, starts)


def phrase_size(tokens, index, names):
    """Сколько слов в ключевой фразе, которая начинается здесь. 0, если это не она."""
    keys = [token.key for token in tokens[index:index + 4]]
    last = names[-1] if names else ""
    if last == "on conflict" and keys[0] != "returning":
        return 0
    if keys[0] in JOIN_WORDS or keys[0] == "join":
        size = next((number for number, key in enumerate(keys) if key not in JOIN_WORDS), 0)
        return size + 1 if keys[size] == "join" else 0
    if keys[0] == "from" and index and tokens[index - 1].key == "distinct":
        return 0  # IS DISTINCT FROM
    if keys[0] == "on" and last.endswith("join"):
        return 1
    if keys[0] in {"with", "values"} and set(names) <= {"insert into"}:
        return 1
    if keys[0] == "update" and not names or keys[0] == "set" and names == ["update"]:
        return 1
    return next((len(phrase) for phrase in CLAUSES if keys[:len(phrase)] == phrase), 0)


def split_clauses(tokens):
    """Делит запрос на пары: слова ключевой фразы и всё, что идёт после неё. AND и OR тоже начинают пару."""
    clauses, names, skip = [([], [])], [], 0
    for index in top_level(tokens):
        if index < skip:
            continue
        size = phrase_size(tokens, index, names)
        if size:
            skip = index + size
            clauses.append((tokens[index:skip], []))
            names.append(" ".join(token.key for token in tokens[index:skip]))
        else:
            end = closing(tokens, index) if tokens[index].key in PAIRS else index
            clauses[-1][1].extend(tokens[index:end + 1])
    result = []
    for phrase, body in clauses:
        if phrase and body and phrase[-1].key in CONDITIONS:
            first, *rest = split_conditions(body)
            result.append((phrase, first))
            result.extend(([part[0]], part[1:]) for part in rest)
        elif phrase or body:
            result.append((phrase, body))
    return result


def is_glued(previous, token):
    """Перенос после «(» и перед «)» ставил SQLFluff, в одной строке пробел там не нужен."""
    inside = previous.text in {"(", "["} or token.text in {")", "]", ",", ";"}
    return not token.gap and not token.comment or "\n" in token.gap and inside


def flat(tokens):
    text = tokens[0].text if tokens else ""
    for previous, token in zip(tokens, tokens[1:]):
        text += ("" if is_glued(previous, token) else " ") + token.text
    return text


def is_flat(tokens):
    """Можно ли писать в одну строку: внутри нет комментариев и вложенных запросов."""
    return not any(token.comment or token.key in QUERY_STARTS or "\n" in token.text for token in tokens)


class Layout:
    def __init__(self):
        self.text = ""
        self.previous = None

    @property
    def column(self):
        return len(self.text) - self.text.rfind("\n") - 1

    def newline(self, indent):
        self.text = self.text.rstrip(" ")
        if self.text and not self.text.endswith("\n"):
            self.text += "\n"
        self.text += " " * indent

    def put(self, token, indent):
        line = self.text[self.text.rfind("\n") + 1:].strip()
        # Комментарий на своей строке там и остаётся, а после «--» перенос обязателен.
        if line and "\n" in token.gap and (token.comment or self.previous.comment):
            self.newline(indent)
        elif line and not is_glued(self.previous, token):
            self.text += " "
        self.text += token.text
        self.previous = token

    def fits(self, tokens):
        return is_flat(tokens) and self.column + len(flat(tokens)) < MAX_LINE

    def expression(self, tokens, indent):
        index = 0
        while index < len(tokens):
            end = index
            if tokens[index].key in PAIRS:
                end = closing(tokens, index)
                write = self.case if tokens[index].key == "case" else self.brackets
                write(tokens[index:end + 1], indent)
            else:
                self.put(tokens[index], indent)
            index = end + 1

    def brackets(self, tokens, indent):
        if self.fits(tokens):
            for token in tokens:
                self.put(token, indent)
            return
        inner = tokens[1:-1]
        self.put(tokens[0], indent)
        if first_key(inner) in QUERY_STARTS:
            self.newline(indent + 4)
            self.query(inner, indent + 4)
        elif is_flat(inner):
            parts = split_commas(inner)
            for part in parts if len(parts) > 1 else split_conditions(inner):
                self.newline(indent + 4)
                self.expression(part, indent + 4)
        else:
            self.expression(inner, indent)
            self.put(tokens[-1], indent)
            return
        self.newline(indent)
        self.put(tokens[-1], indent)

    def case(self, tokens, indent):
        self.put(tokens[0], indent)
        left = self.column - len("case")
        inner = tokens[1:-1]
        starts = [index for index in top_level(inner) if inner[index].key in {"when", "else"}]
        self.expression(inner[:starts[0]], left + 8)
        for part in cut(inner, starts):
            self.newline(left + 4)
            then = next((index for index in top_level(part) if part[index].key == "then"), None)
            if then is None or self.fits(part):
                self.expression(part, left + 8)
                continue
            self.expression(part[:then], left + 8)
            self.newline(left + 8)
            self.expression(part[then:], left + 8)
        self.newline(left)
        self.put(tokens[-1], left)

    def table(self, tokens):
        """CREATE TABLE: каждая колонка на своей строке."""
        start = next(index for index in top_level(tokens) if tokens[index].key == "(")
        end = closing(tokens, start)
        self.expression(tokens[:start], 0)
        self.put(tokens[start], 0)
        nested = 0  # запятая внутри типа ROW<a INT, b STRING> колонки не разделяет
        for part in split_commas(tokens[start + 1:end]):
            if not nested:
                self.newline(4)
            self.expression(part, 4)
            text = "".join(part[index].text for index in top_level(part) if set(part[index].text) <= set("<>"))
            nested += text.count("<") - text.count(">")
        self.newline(0)
        self.put(tokens[end], 0)
        self.expression(tokens[end + 1:], 0)

    def query(self, tokens, left):
        clauses = split_clauses(tokens)
        sizes = []
        for phrase, _ in clauses:
            size = len(" ".join(token.text for token in phrase))
            sizes.append(size if size <= MAX_KEYWORD else len(phrase[0].text))
        edge = left + max(len("select"), *sizes)
        for (phrase, body), size in zip(clauses, sizes):
            self.newline(edge - size if phrase else left)
            for token in phrase:
                self.put(token, left)
            name = " ".join(token.key for token in phrase)
            by_line = name in LISTS or name in {"group by", "order by"} and not self.fits(body)
            for number, part in enumerate(split_commas(body) if by_line else [body]):
                if number:
                    self.newline(edge + 1)
                self.expression(part, edge + 1 if phrase else left)


def split_statements(tree):
    """Делит дерево SQLFluff на запросы. Комментарий на строке с «;» остаётся у своего запроса."""
    statements, gap, ended = [[]], "", False
    for segment in tree.raw_segments:
        if segment.is_type("whitespace", "newline"):
            gap += segment.raw
        elif segment.raw:
            token, gap = Token(segment, gap), ""
            if ended and not (token.comment and "\n" not in token.gap):
                statements.append([])
                ended = False
            statements[-1].append(token)
            ended = ended or token.key == ";"
    return [tokens for tokens in statements if tokens]


def query_start(tokens):
    """С какого слова начинается запрос, который надо выровнять. CREATE TABLE остаётся в виде от SQLFluff."""
    if any(token.key == "match_recognize" for token in tokens):
        return len(tokens)
    if first_key(tokens) in QUERY_STARTS | {"insert", "update", "delete", "values", "("}:
        return 0
    if first_key(tokens) == "create":
        for index in top_level(tokens):
            if tokens[index].key == "as" and first_key(tokens[index + 1:]) in QUERY_STARTS:
                return index + 1
    return len(tokens)


def has_columns(tokens):
    """Есть ли в CREATE TABLE список колонок. У PARTITION OF и CREATE TABLE AS первые скобки означают другое."""
    keys = [token.key for token in tokens]
    head = keys[:keys.index("(")] if "(" in keys else []
    return keys[:1] == ["create"] and "table" in head and not {"partition", "as", "values"} & set(head)


def align(tree):
    layout = Layout()
    for tokens in split_statements(tree):
        if layout.text:
            layout.text += "\n\n" if tokens[0].gap.count("\n") > 1 else "\n"
        while tokens and tokens[0].comment:
            layout.text += tokens[0].text
            layout.previous = tokens.pop(0)
            if tokens:
                layout.text += "\n" * min(tokens[0].gap.count("\n"), 2) or " "
        end = next((index for index, token in enumerate(tokens) if token.key == ";"), len(tokens))
        body = tokens[:end]
        start = query_start(body)
        if start == end and has_columns(body):
            layout.table(body)
            body, start = [], 0
        for number, token in enumerate(body[:start]):
            layout.text += (token.gap if number else "") + token.text
            layout.previous = token
        if body[start:]:
            layout.query(body[start:], 0)
        for token in tokens[end:]:
            layout.put(token, 0)
    # Раскладка меняет только пробелы. Если изменилось что-то ещё, остаётся вариант SQLFluff.
    same = "".join(layout.text.split()) == "".join(tree.raw.split())
    return layout.text if same else tree.raw


def format_sql(sql, name):
    """Возвращает отформатированный запрос или None, если он не разобран."""
    from sqlfluff.core import FluffConfig, Linter

    tail = sql[len(sql.rstrip()):]
    # Prostore и Flink понимают больше, чем их диалекты в SQLFluff, например SIMILAR TO. Тогда выручает PostgreSQL.
    for dialect in dict.fromkeys((name, "postgres")):
        config = FluffConfig.from_string(make_config(dialect, layout=True))
        linted = Linter(config=config).lint_string(sql.strip() + "\n", fix=True)
        if not any(v.rule_code() in ("PRS", "LXR", "TMP") for v in linted.get_violations(filter_warning=False)):
            return align(linted.tree).rstrip() + tail
    return None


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
