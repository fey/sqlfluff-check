   select o.`user`,
          o.amount * r.rate as total
     from `shop`.`orders` as o
left join rates for system_time as of o.ts as r
       on o.currency = r.currency
    where o.amount > 10;
