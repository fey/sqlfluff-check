create logical table sales (id BIGINT not null, amount INT, primary key (id)) distributed by (id);
