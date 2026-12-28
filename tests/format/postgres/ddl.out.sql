create table users (
    id bigint primary key,
    name text not null,
    created_at timestamp default now()
);
create view active_users as
select id,
       name
  from users
 where active;
create index users_name on users (name);
