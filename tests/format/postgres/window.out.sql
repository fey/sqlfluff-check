select id,
       row_number() over (partition by user_id order by created_at desc) as rn,
       sum(amount) over w as total,
       count(*) filter (where amount > 0) as positive
  from orders
window w as (partition by user_id);
