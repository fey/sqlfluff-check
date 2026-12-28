create table if not exists t (
    id bigint, -- ключ
    -- сумма
    amount numeric(10, 2) not null default 0,
    primary key (id),
    constraint positive check (amount > 0 and amount < 100)
);
create table part partition of t for values from (1) to (10);
create table copy as
select id,
       null as empty,
       true as flag
  from t
 where amount is not null;
alter table t add column name text;
