  select id
    from a
   union
  select id
    from b
  except
  select id
    from c
order by id;
