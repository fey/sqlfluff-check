select id,
       coalesce(
           first_very_long_column_name,
           second_very_long_column_name,
           third_very_long_column_name,
           fourth_long_column_name
       ) as value
  from orders
 where (
           status = 'очень длинный статус номер один'
           or status = 'очень длинный статус номер два'
           or status = 'очень длинный статус три'
       )
   and id in (
           1000000001,
           1000000002,
           1000000003,
           1000000004,
           1000000005,
           1000000006,
           1000000007,
           1000000008,
           1000000009,
           1000000010
       );
