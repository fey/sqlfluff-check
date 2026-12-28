    select o.id,
           u.name,
           p.title
      from shop.orders as o
inner join shop.users as u
        on o.user_id = u.id
       and u.active
 left join shop.products as p
        on p.id = o.product_id
cross join shop.settings as s
     where o.created_at >= '2026-01-01'
       and (o.status = 'new' or o.status = 'paid')
  order by o.id desc
     limit 10
    offset 20;
