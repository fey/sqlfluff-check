-- Отчёт по заказам
/* несколько
строк */
select o.id, -- номер
       -- сумма без скидки
       o.amount /* руб */,
       o.status
  from orders as o -- все заказы
       -- только новые
 where o.status = 'new' -- статус
       -- and o.amount > 10
   and o.id > 5; -- конец

-- второй запрос
select 1;
