create table t (
    id int,
    detail row <name string, age int>,
    items array <row <a int, b decimal(10, 2)>>,
    tags map <string, int>
) with ('connector' = 'kafka');
