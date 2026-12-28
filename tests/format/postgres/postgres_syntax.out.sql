select distinct on (user_id) user_id,
       data ->> 'name' as name,
       tags[1] as tag,
       created_at::date as day,
       interval '1 day' as step,
       array[1, 2] as list,
       'it''s' as quoted
  from events as e,
       lateral jsonb_array_elements(e.items) as i
 where e.data @> '{"a": 1}'
   and e.name ilike '%x%'
   and e.id = any(array[1, 2, 3])
   and e.day between '2026-01-01' and '2026-02-01'
   and e.a is distinct from e.b;
