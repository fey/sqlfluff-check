  select window_start,
         window_end,
         sum(amount) as total
    from table(tumble(table orders, descriptor (ts), interval '10' minutes))
group by window_start, window_end;
