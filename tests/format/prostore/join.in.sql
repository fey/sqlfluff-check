SELECT s.id, c.name FROM sales.orders s LEFT JOIN sales.clients c ON c.id=s.client_id WHERE s.amount>100 AND c.id IS NOT NULL;
