select case
           when LOWER(article) similar to '%ст\. [0-9][0-9]%'
               then SUBSTRING(article, POSITION('ст.' in LOWER(article)) + 4, 2)
           when LOWER(article) similar to '%ст\.[0-9][0-9]%'
               then SUBSTRING(article, POSITION('ст.' in LOWER(article)) + 3, 2)
           else null
       end as article
  from schema_name.table_name
 limit 100;
