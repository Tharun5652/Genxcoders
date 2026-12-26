-- Run once, after supabase/migrations/*.sql. Accounts now live in Cognito, so
-- profiles no longer depend on Supabase's auth and storage tables.
alter table public.profiles drop constraint profiles_id_fkey;
drop table auth.users cascade;
drop schema storage cascade;
drop function public.handle_new_user();
drop function public.sync_email_verified();

-- People must not be able to raise their own role. The API saves profile names itself.
drop policy update_own_profile on public.profiles;

grant usage on schema public to anon, authenticated, service_role;
grant usage on schema auth to authenticated, service_role;
grant select, insert, update, delete on all tables in schema public to authenticated, service_role;
grant usage, select on all sequences in schema public to authenticated, service_role;
grant execute on all functions in schema public to authenticated, service_role;
