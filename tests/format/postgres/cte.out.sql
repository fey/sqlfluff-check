    with recursive tree as (
                 select id,
                        parent_id,
                        1 as level
                   from nodes
                  where parent_id is null
              union all
                 select n.id,
                        n.parent_id,
                        t.level + 1
                   from nodes as n
             inner join tree as t
                     on t.id = n.parent_id
         ),
         top as (
             select *
               from tree
              where level < 3
         )
  select t.id,
         count(*)
    from top as t
group by t.id
  having count(*) > 1;
