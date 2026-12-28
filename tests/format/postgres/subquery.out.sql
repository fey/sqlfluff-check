select q.id,
       (
           select max(p.paid_at)
             from payments as p
            where p.order_id = q.id
       ) as last_paid
  from (
           select o.id
             from orders as o
            where o.id in (
                      select order_id
                        from refunds
                       where amount > (
                                 select avg(amount)
                                   from refunds
                             )
                  )
       ) as q
 where not exists (
           select 1
             from blocked as b
            where b.id = q.id
       );
