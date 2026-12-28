select id
  from orders
 where name similar to '%ст\.[0-9]%'
   and amount > 1;
