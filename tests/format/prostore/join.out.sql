   select s.id,
          c.name
     from sales.orders as s
left join sales.clients as c
       on c.id = s.client_id
    where s.amount > 100
      and c.id is not null;
