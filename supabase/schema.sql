-- Comments for reportforduty.si: the discussion under each page (site/app.js, updateTalk).
--
-- Set up once: in the Supabase project, open SQL Editor, paste this whole file and press Run. It is
-- safe to run again. The page talks to the project with its public (anon) key, so every rule about
-- who may read or write lives here, in row-level security, never in the page:
--
--   anyone            reads comments that are not hidden, and display names
--   signed-in people  set their own display name, post as themselves (5 per 10 minutes, 50 a day),
--                     and delete their own comments
--   moderators        hide or delete any comment
--
-- Emails stay in Supabase's auth tables, which this file never exposes. After signing in on the
-- site once, make yourself a moderator (SQL Editor, with your own email):
--
--   insert into public.moderators (user_id) select id from auth.users where email = 'you@example.com';

create table if not exists public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  name text not null check (char_length(btrim(name)) between 1 and 60),
  created_at timestamptz not null default now()
);

create table if not exists public.comments (
  id uuid primary key default gen_random_uuid(),
  page text not null check (page ~ '^[A-Za-z0-9/._-]{1,120}$'),
  body text not null check (char_length(btrim(body)) between 1 and 4000),
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  author text not null default '',
  hidden boolean not null default false,
  created_at timestamptz not null default now()
);
create index if not exists comments_page_created on public.comments (page, created_at);

create table if not exists public.moderators (
  user_id uuid primary key references auth.users (id) on delete cascade
);

create or replace function public.is_moderator() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.moderators where user_id = auth.uid());
$$;

-- A new comment is always its poster's, shown under their current name, visible, dated now; and no one
-- posts more than 5 comments in 10 minutes or 50 in a day.
create or replace function public.before_comment() returns trigger
language plpgsql security definer set search_path = public as $$
declare
  who text;
begin
  if auth.uid() is null then
    raise exception 'sign in to comment';
  end if;
  new.user_id := auth.uid();
  new.hidden := false;
  new.created_at := now();
  select name into who from public.profiles where id = new.user_id;
  if who is null then
    raise exception 'choose a display name first';
  end if;
  new.author := who;
  if (select count(*) from public.comments where user_id = new.user_id and created_at > now() - interval '10 minutes') >= 5
     or (select count(*) from public.comments where user_id = new.user_id and created_at > now() - interval '1 day') >= 50 then
    raise exception 'too many comments for now; try again later';
  end if;
  return new;
end $$;
drop trigger if exists before_comment on public.comments;
create trigger before_comment before insert on public.comments
  for each row execute function public.before_comment();

-- Moderators may hide a comment, nothing else changes after posting.
create or replace function public.before_comment_update() returns trigger
language plpgsql as $$
begin
  if new.body <> old.body or new.page <> old.page or new.user_id <> old.user_id
     or new.author <> old.author or new.created_at <> old.created_at then
    raise exception 'a comment cannot be edited; delete it and post again';
  end if;
  return new;
end $$;
drop trigger if exists before_comment_update on public.comments;
create trigger before_comment_update before update on public.comments
  for each row execute function public.before_comment_update();

alter table public.profiles enable row level security;
alter table public.comments enable row level security;
alter table public.moderators enable row level security;

drop policy if exists "names are public" on public.profiles;
create policy "names are public" on public.profiles for select using (true);
drop policy if exists "set your own name" on public.profiles;
create policy "set your own name" on public.profiles for insert to authenticated with check (id = auth.uid());
drop policy if exists "change your own name" on public.profiles;
create policy "change your own name" on public.profiles for update to authenticated
  using (id = auth.uid()) with check (id = auth.uid());

drop policy if exists "read visible comments" on public.comments;
create policy "read visible comments" on public.comments for select
  using (not hidden or user_id = auth.uid() or public.is_moderator());
drop policy if exists "post as yourself" on public.comments;
create policy "post as yourself" on public.comments for insert to authenticated with check (user_id = auth.uid());
drop policy if exists "delete your own or moderate" on public.comments;
create policy "delete your own or moderate" on public.comments for delete to authenticated
  using (user_id = auth.uid() or public.is_moderator());
drop policy if exists "moderators hide" on public.comments;
create policy "moderators hide" on public.comments for update to authenticated
  using (public.is_moderator()) with check (public.is_moderator());

drop policy if exists "see whether you moderate" on public.moderators;
create policy "see whether you moderate" on public.moderators for select to authenticated using (user_id = auth.uid());

-- The public key may read and write only through the rules above: start from nothing, then grant
-- what the rules need (a moderator's update can touch only "hidden").
revoke all on public.profiles, public.comments, public.moderators from anon, authenticated;
grant select on public.profiles, public.comments to anon, authenticated;
grant insert, update on public.profiles to authenticated;
grant insert, delete on public.comments to authenticated;
grant update (hidden) on public.comments to authenticated;
grant select on public.moderators to authenticated;
