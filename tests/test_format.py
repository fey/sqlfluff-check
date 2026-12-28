"""Форматтер проверяется так, как его вызывает DBeaver: stderr смешан с результатом."""

import subprocess
import unittest

from test_check_sql import BINARY, SCRIPT

COMMAND = [BINARY] if BINARY else ["uv", "run", "--quiet", "--script", str(SCRIPT)]


def run(sql, *args):
    result = subprocess.run(
        [*COMMAND, "--format", *args], input=sql.encode(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    return result.returncode, result.stdout.decode()


class FormatTest(unittest.TestCase):
    def test_query_is_formatted(self):
        source = "select a.id,b.name from orders a join users b on a.id=b.id where b.name='Имя' and a.id=:id"
        expected = (
            "    select a.id,\n           b.name\n      from orders as a\ninner join users as b\n        on a.id = b.id\n"
            "     where b.name = 'Имя'\n       and a.id = :id"
        )
        self.assertEqual(run(source), (0, expected))
        self.assertEqual(run(expected), (0, expected))

    def test_line_endings_are_kept(self):
        self.assertEqual(run("select 1;\r\nselect 2;\r\n"), (0, "select 1;\r\nselect 2;\r\n"))

    def test_broken_query_is_returned_as_is(self):
        for source in ("select from from\r\n", "select 1 where ((", "привет ${x"):
            with self.subTest(source):
                self.assertEqual(run(source), (1, source))

    def test_empty_input(self):
        self.assertEqual(run("\n"), (0, "\n"))

    def test_dialect(self):
        for dialect in ("flink", "prostore"):
            with self.subTest(dialect):
                self.assertEqual(run("SELECT 1", "--dialect", dialect), (0, "select 1"))

    def check(self, source, expected, *args):
        self.assertEqual(run(source, *args), (0, expected))
        self.assertEqual(run(expected, *args), (0, expected))

    def test_case_with_similar_to_in_all_dialects(self):
        source = r"SELECT CASE WHEN LOWER(a) SIMILAR TO '%ст\. [0-9]%' THEN 1 ELSE 2 END AS a FROM s.t LIMIT 100;"
        expected = r"""select case
           when LOWER(a) similar to '%ст\. [0-9]%' then 1
           else 2
       end as a
  from s.t
 limit 100;"""
        for dialect in ("postgres", "flink", "prostore"):
            with self.subTest(dialect):
                self.check(source, expected, "--dialect", dialect)

    def test_nested_queries(self):
        self.check(
            "with a as (select id from t where x between 1 and 2), b as (select 1 as id union all select 2) "
            "select a.id from a left join b on b.id=a.id and b.id>0 "
            "where (a.id=1 or a.id=2) and exists (select 1 from c group by c.id)",
            """\
     with a as (
              select id
                from t
               where x between 1 and 2
          ),
          b as (
                 select 1 as id
              union all
                 select 2
          )
   select a.id
     from a
left join b
       on b.id = a.id
      and b.id > 0
    where (a.id = 1 or a.id = 2)
      and exists (
                select 1
                  from c
              group by c.id
          )""",
        )

    def test_comments_stay_in_place(self):
        self.check(
            "-- шапка\n\nselect a, -- первое\n  -- своё\n  b /* блок */, c from t -- из\nwhere a = 1; -- хвост\nselect 2;",
            """\
-- шапка

select a, -- первое
       -- своё
       b /* блок */,
       c
  from t -- из
 where a = 1; -- хвост
select 2;""",
        )

    def test_comment_after_long_line_stays_in_place(self):
        fields = ", ".join(f"field_{number}" for number in range(20))
        code, result = run(f"select {fields} from t; -- хвост")
        self.assertEqual(code, 0)
        self.assertTrue(result.endswith("from t; -- хвост"), result)

    def test_keywords_in_other_roles(self):
        self.check(
            'select "from", extract(year from d) as y from t where a is distinct from b',
            'select "from",\n       extract(year from d) as y\n  from t\n where a is distinct from b',
        )

    def test_insert_and_update(self):
        self.check("insert into t (a,b) values (1,2),(3,4)", "insert into t (a, b)\nvalues (1, 2),\n       (3, 4)")
        self.check("update t set a=1,b=2 where c=3", "update t\n   set a = 1,\n       b = 2\n where c = 3")

    def test_long_list_is_split(self):
        numbers = [str(10**9 + number) for number in range(12)]
        expected = "select a\n  from t\n where a in (\n           " + ",\n           ".join(numbers) + "\n       )"
        self.check(f"select a from t where a in ({','.join(numbers)})", expected)


if __name__ == "__main__":
    unittest.main()
