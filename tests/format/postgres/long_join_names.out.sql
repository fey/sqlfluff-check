    select a.id
      from a
      left outer join b
        on a.id = b.id
      full outer join c
        on c.id = b.id
   natural join d
right join e using (id)
