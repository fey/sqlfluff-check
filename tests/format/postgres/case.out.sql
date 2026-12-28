  select id,
         case status
             when 'new' then 'Новый'
             when 'paid' then 'Оплачен'
             else 'Другое'
         end as status_name,
         sum(case when amount > 0 then amount else 0 end) as income,
         case
             when a = 1 then case
                                 when b = 2 then 'x'
                                 else 'y'
                             end
         end as nested
    from orders
group by id, status;
