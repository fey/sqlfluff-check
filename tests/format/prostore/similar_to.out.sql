select case
           when LOWER(article) similar to '%ст\.[0-9]%' then 1
           else 2
       end as article
  from sales.docs
 limit 100;
