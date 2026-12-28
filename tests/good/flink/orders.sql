create table orders (
    id BIGINT,
    ts TIMESTAMP(3),
    watermark for ts as ts - interval '5' second
) with ('connector' = 'kafka', 'topic' = 'orders');

  select window_start,
         SUM(id) as total
    from TABLE(TUMBLE(table orders, descriptor (ts), interval '5' MINUTES))
group by window_start;
