    select u.id,
           count(*) as orders_count
      from orders as o
inner join users as u
        on o.user_id = u.id
  group by u.id;
