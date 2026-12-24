SELECT
    u.id,
    count(*) AS orders_count
FROM orders AS o
INNER JOIN users AS u ON o.user_id = u.id
GROUP BY u.id;
