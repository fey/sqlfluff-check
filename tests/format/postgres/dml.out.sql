   insert into users (id, name)
   values (1, 'Анна'),
          (2, 'Пётр')
       on conflict (id) do update set name = excluded.name
returning id;
insert into archive (id, name)
select id,
       name
  from users
 where created_at < '2020-01-01';
update users u
   set name = 'x',
       updated_at = now()
  from orders as o
 where o.user_id = u.id
   and o.id = 5;
delete from users
 where id in (
           select user_id
             from blocked
       );
