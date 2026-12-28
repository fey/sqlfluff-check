select id
  from orders
 where user_id = :user_id
   and status = :status
   and id > $1;
