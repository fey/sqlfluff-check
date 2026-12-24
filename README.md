# sqlfluff-check

Скрипт проверяет файлы `.sql` по общим правилам команды. Внутри работает [SQLFluff](https://docs.sqlfluff.com/), нужен только [uv](https://docs.astral.sh/uv/), остальное он поставит сам.

## В браузере

На странице https://fey.github.io/sqlfluff-check/ можно вставить запрос, проверить его и исправить то, что исправляется автоматически. SQLFluff работает в самом браузере, запрос никуда не отправляется. Первая загрузка занимает до минуты, следующие несколько секунд, потому что распакованный SQLFluff хранится в кеше браузера. Для первой загрузки нужен доступ к `cdn.jsdelivr.net`, `pypi.org` и `files.pythonhosted.org`.

Страница читает правила из `check_sql.py`, поэтому отдельно их менять не нужно. Локально она открывается через `python3 -m http.server`.

## Запуск

```sh
uv run check_sql.py sql/                    # каталог, рекурсивно
uv run check_sql.py a.sql b.sql             # отдельные файлы
uv run check_sql.py --dialect flink jobs/   # диалект задан вручную
```

Код выхода 0 означает, что всё чисто. При нарушениях скрипт вернёт 1, а если проверять нечего или путь указан неверно, вернёт 2.

### Без клонирования

`uv` умеет запускать скрипт прямо по ссылке. Команду выполняют в каталоге своего проекта, `sql/` заменяют на каталог с запросами.

```sh
uv run https://raw.githubusercontent.com/fey/sqlfluff-check/main/check_sql.py sql/
```

Ссылка ведёт на последнюю версию из `main`. Чтобы правила не менялись сами, подставьте вместо `main` хеш коммита.

## Правила

| Код | Что требует |
| --- | --- |
| `CP01` | Ключевые слова в верхнем регистре |
| `AL01` | Псевдоним таблицы через `AS` |
| `AM04` | Явный список колонок вместо `SELECT *` |
| `AM05` | Явный тип соединения, `INNER JOIN` вместо `JOIN` |
| `PRS` | Файл разбирается как SQL выбранного диалекта |

Набор правил лежит в `CONFIG` внутри `check_sql.py`. Файлы `.sqlfluff` из проекта и домашнего каталога скрипт не читает, поэтому результат у всех одинаковый. [Полный список правил](https://docs.sqlfluff.com/en/stable/reference/rules.html) есть в документации.

Отдельную строку можно исключить комментарием `-- noqa: AM04`.

## Диалекты

Скрипт смотрит на имена файла и каталогов. Если в имени есть `flink`, берётся диалект Flink, если `prostor`, то Prostore, в остальных случаях PostgreSQL. Соответствия задаёт `PATH_HINTS`.

У Prostore нет своего диалекта в SQLFluff, поэтому его файлы проверяются по общему ANSI. Конструкции вроде `CREATE LOGICAL TABLE` скрипт не разбирает, показывает предупреждение `PRS` и проверку не роняет. Неразобранный участок правилами не проверен.

SQL внутри строк Java и Python скрипт не видит.

## GitLab CI

Скопируйте `check_sql.py` в свой репозиторий и добавьте задачу.

```yaml
check-sql:
  image: ghcr.io/astral-sh/uv:python3.12-bookworm-slim
  script:
    - uv run check_sql.py sql/
```

## GitHub Actions

Скопируйте `check_sql.py` в свой репозиторий и добавьте шаги в задачу.

```yaml
steps:
  - uses: actions/checkout@v7.0.1
  - uses: astral-sh/setup-uv@v10.4.2
  - run: uv run check_sql.py sql/
```

## pre-commit

Подставьте хеш коммита или тег.

```yaml
repos:
  - repo: https://github.com/fey/sqlfluff-check
    rev: <тег или хеш>
    hooks:
      - id: check-sql
```

## Тесты

```sh
uv run python -m unittest discover tests
```
