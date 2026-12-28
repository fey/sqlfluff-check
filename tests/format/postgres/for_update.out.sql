  select id
    from jobs
   where status = 'new'
order by id
   limit 1 for update skip locked;
