select "from",
       "select",
       extract(year from d) as year,
       trim(both ' ' from s) as s,
       'select a from b' as text
  from "order"
 where "group" = 1;
