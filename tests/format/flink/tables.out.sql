create table orders (
    id bigint,
    amount decimal(10, 2),
    ts timestamp(3),
    watermark for ts as ts - interval '5' second
) with ('connector' = 'kafka', 'topic' = 'orders');
create view paid as
select id,
       amount
  from orders
 where amount > 0;
  insert into sink
  select id,
         sum(amount) as total
    from paid
group by id;
