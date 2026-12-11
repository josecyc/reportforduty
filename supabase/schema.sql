-- Comments for reportforduty.si: the discussion under each page (site/app.js, updateTalk); and,
-- further down, tracks with points (site/tracks.json, pageTrack) and prize pools for tasks
-- (site/tasks.json, pageTask).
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

-- Tracks (site/tracks.json, site/app.js pageTrack): step-by-step things a person can do, with points.
-- Signed-in people record the steps they did; the database gives the points, never the page. Records
-- are on each person's honor, and moderators delete any that look made up. Who someone wrote to stays
-- private (only they and the moderators read their records); anyone can read the board: display
-- names, points, how many letters and whether they finished.
--
--   anyone            reads the steps and the board
--   signed-in people  with a display name record their own steps (each only as many times as it
--                     counts) and remove their own records
--   moderators        remove any record

create table if not exists public.tracks (
  id text primary key check (id ~ '^[a-z0-9-]{1,40}$'),
  bonus integer not null check (bonus between 0 and 1000),   -- for doing every required step
  count_step text not null                                   -- the step the board counts (letters)
);

create table if not exists public.track_steps (
  track text not null references public.tracks (id) on delete cascade,
  step text not null check (step ~ '^[a-z0-9-]{1,40}$'),
  points integer not null check (points between 0 and 1000),
  max_count integer not null check (max_count between 1 and 50),
  needs_item boolean not null default false,                 -- says who or what (a representative)
  after_step text,                                           -- needs that step for the same item first
  required boolean not null default false,                   -- needed to finish the track
  primary key (track, step)
);

-- The steps as site/tracks.json lists them (tests/test_tracks.py checks they agree). Run this file
-- again after changing them.
insert into public.tracks (id, bonus, count_step) values
  ('pressure', 50, 'letter')
  on conflict (id) do update set bonus = excluded.bonus, count_step = excluded.count_step;
insert into public.track_steps (track, step, points, max_count, needs_item, after_step, required) values
  ('pressure', 'join', 10, 1, false, null, true),
  ('pressure', 'ask', 10, 1, true, null, true),
  ('pressure', 'find', 10, 1, false, null, true),
  ('pressure', 'letter', 30, 8, true, null, true),
  ('pressure', 'reply', 20, 8, true, 'letter', false),
  ('pressure', 'meet', 50, 3, true, null, false)
  on conflict (track, step) do update set points = excluded.points, max_count = excluded.max_count,
    needs_item = excluded.needs_item, after_step = excluded.after_step, required = excluded.required;

create table if not exists public.track_progress (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  track text not null,
  step text not null,
  item text not null default '' check (char_length(item) <= 120),
  note text not null default '' check (char_length(note) <= 300),
  points integer not null default 0,
  created_at timestamptz not null default now(),
  foreign key (track, step) references public.track_steps (track, step) on delete cascade
);
create unique index if not exists track_progress_once on public.track_progress (user_id, track, step, lower(item));
create index if not exists track_progress_by_track on public.track_progress (track, user_id);

-- A record is always its maker's, dated now, worth what its step is worth; a step counts only as many
-- times as it says (so no one holds more than a few dozen records), and a reply only after a letter
-- to the same person.
create or replace function public.before_track_progress() returns trigger
language plpgsql security definer set search_path = public as $$
declare
  s public.track_steps%rowtype;
begin
  if auth.uid() is null then
    raise exception 'sign in to record your progress';
  end if;
  new.user_id := auth.uid();
  new.created_at := now();
  new.item := btrim(new.item);
  new.note := btrim(new.note);
  if not exists (select 1 from public.profiles where id = new.user_id) then
    raise exception 'choose a display name first';
  end if;
  select * into s from public.track_steps where track = new.track and step = new.step;
  if not found then
    raise exception 'no such step';
  end if;
  if s.needs_item and new.item = '' then
    raise exception 'say who or what this step was for';
  end if;
  if not s.needs_item then
    new.item := '';
  end if;
  if (select count(*) from public.track_progress where user_id = new.user_id and track = new.track and step = new.step) >= s.max_count then
    raise exception 'this step is already recorded as many times as it counts';
  end if;
  if s.after_step is not null and not exists (select 1 from public.track_progress where user_id = new.user_id
      and track = new.track and step = s.after_step and lower(item) = lower(new.item)) then
    raise exception 'record the % to % first', s.after_step, new.item;
  end if;
  new.points := s.points;
  return new;
end $$;
drop trigger if exists before_track_progress on public.track_progress;
create trigger before_track_progress before insert on public.track_progress
  for each row execute function public.before_track_progress();

-- Each person's points on a track: their steps, plus the bonus once every required step is recorded.
-- Not callable from the page (it names accounts); the board below shows display names only.
create or replace function public.track_scores(p_track text)
returns table (user_id uuid, points integer, counted integer, complete boolean)
language sql stable security definer set search_path = public as $$
  with need as (select count(*) as n from public.track_steps where track = p_track and required),
  per as (
    select p.user_id, sum(p.points) as pts,
           count(*) filter (where p.step = t.count_step) as counted,
           count(distinct p.step) filter (where s.required) as req,
           max(t.bonus) as bonus
    from public.track_progress p
    join public.track_steps s on s.track = p.track and s.step = p.step
    join public.tracks t on t.id = p.track
    where p.track = p_track
    group by p.user_id
  )
  select per.user_id,
         (per.pts + case when per.req = need.n then per.bonus else 0 end)::integer,
         per.counted::integer,
         per.req = need.n
  from per, need
$$;

create or replace function public.track_board(p_track text, p_limit integer default 50)
returns table (name text, points integer, counted integer, complete boolean)
language sql stable security definer set search_path = public as $$
  select pr.name, sc.points, sc.counted, sc.complete
  from public.track_scores(p_track) sc
  join public.profiles pr on pr.id = sc.user_id
  order by sc.points desc, pr.name
  limit least(greatest(coalesce(p_limit, 50), 1), 200)
$$;

create or replace function public.track_totals(p_track text)
returns table (people integer, counted integer, complete integer)
language sql stable security definer set search_path = public as $$
  select count(*)::integer, coalesce(sum(sc.counted), 0)::integer, (count(*) filter (where sc.complete))::integer
  from public.track_scores(p_track) sc
$$;

alter table public.tracks enable row level security;
alter table public.track_steps enable row level security;
alter table public.track_progress enable row level security;

drop policy if exists "tracks are public" on public.tracks;
create policy "tracks are public" on public.tracks for select using (true);
drop policy if exists "steps are public" on public.track_steps;
create policy "steps are public" on public.track_steps for select using (true);
drop policy if exists "read your own records" on public.track_progress;
create policy "read your own records" on public.track_progress for select to authenticated
  using (user_id = auth.uid() or public.is_moderator());
drop policy if exists "record your own steps" on public.track_progress;
create policy "record your own steps" on public.track_progress for insert to authenticated
  with check (user_id = auth.uid());
drop policy if exists "remove your own or moderate" on public.track_progress;
create policy "remove your own or moderate" on public.track_progress for delete to authenticated
  using (user_id = auth.uid() or public.is_moderator());

revoke all on public.tracks, public.track_steps, public.track_progress from anon, authenticated;
grant select on public.tracks, public.track_steps to anon, authenticated;
grant select, insert, delete on public.track_progress to authenticated;
revoke execute on function public.track_scores(text) from public, anon, authenticated;
grant execute on function public.track_board(text, integer), public.track_totals(text) to anon, authenticated;

-- Prize pools for tasks (site/tasks.json, site/app.js pageTask): people pledge money to a task's pool,
-- makers send entries, and signed-in people vote for the winner. No money passes through the site: a
-- pledge is a promise to pay the winner directly. A moderator approves every pledge (after confirming
-- the pledger by email, from Supabase's auth tables) and every entry before anyone else sees it.
--
--   anyone            reads approved entries, the pool (approved pledges: the pledger's display name or
--                     "Anonymous", the amount, whether it was paid), the totals, and the count of votes
--                     for each entry once voting has closed
--   signed-in people  with a display name pledge until voting closes, withdraw a pledge until it is
--                     approved, send one entry per task until entries close (and remove it until
--                     then), and vote while voting is
--                     open (from entries closing to votes closing) if their account was made before
--                     entries closed; never for their own entry. A vote can be changed until the close.
--   moderators        approve or remove pledges and entries, mark pledges paid, and void votes

create table if not exists public.tasks (
  id text primary key check (id ~ '^[a-z0-9-]{1,40}$'),
  entries_close timestamptz not null,
  votes_close timestamptz not null,
  check (votes_close > entries_close)
);

-- The closing times as site/tasks.json gives them (the end of each day, UTC); tests/test_tasks.py checks
-- they agree. Run this file again after changing them.
insert into public.tasks (id, entries_close, votes_close) values
  ('ai2040-video', '2027-03-31 23:59:59+00', '2027-04-14 23:59:59+00')
  on conflict (id) do update set entries_close = excluded.entries_close, votes_close = excluded.votes_close;

create table if not exists public.task_pledges (
  id uuid primary key default gen_random_uuid(),
  task text not null references public.tasks (id) on delete cascade,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  amount integer not null check (amount between 5 and 100000),   -- whole US dollars
  named boolean not null default true,                            -- false: shown as Anonymous
  approved boolean not null default false,
  paid boolean not null default false,
  created_at timestamptz not null default now()
);
create index if not exists task_pledges_by_task on public.task_pledges (task, approved);

create table if not exists public.task_entries (
  id uuid primary key default gen_random_uuid(),
  task text not null references public.tasks (id) on delete cascade,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  maker text not null default '',
  title text not null check (char_length(btrim(title)) between 1 and 120),
  url text not null check (url ~ '^https://[^[:space:]<>"]+$' and char_length(url) between 12 and 300),
  note text not null default '' check (char_length(note) <= 500),
  ai_generated boolean not null default false,
  approved boolean not null default false,
  created_at timestamptz not null default now()
);
create unique index if not exists task_entries_one_each on public.task_entries (task, user_id);

create table if not exists public.task_votes (
  task text not null references public.tasks (id) on delete cascade,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  entry uuid not null references public.task_entries (id) on delete cascade,
  voided boolean not null default false,
  updated_at timestamptz not null default now(),
  primary key (task, user_id)
);

-- A pledge is always its maker's, unapproved, unpaid and dated now; at most 5 per person per task.
create or replace function public.before_task_pledge() returns trigger
language plpgsql security definer set search_path = public as $$
declare
  t public.tasks%rowtype;
begin
  if auth.uid() is null then
    raise exception 'sign in to pledge';
  end if;
  if not exists (select 1 from public.profiles where id = auth.uid()) then
    raise exception 'choose a display name first';
  end if;
  select * into t from public.tasks where id = new.task;
  if not found then
    raise exception 'no such task';
  end if;
  if now() > t.votes_close then
    raise exception 'this task has closed';
  end if;
  if (select count(*) from public.task_pledges where user_id = auth.uid() and task = new.task) >= 5 then
    raise exception 'you have already pledged 5 times to this task';
  end if;
  new.user_id := auth.uid();
  new.approved := false;
  new.paid := false;
  new.created_at := now();
  return new;
end $$;
drop trigger if exists before_task_pledge on public.task_pledges;
create trigger before_task_pledge before insert on public.task_pledges
  for each row execute function public.before_task_pledge();

-- An entry is always its maker's, under their current display name, unapproved and dated now, and only
-- while entries are open.
create or replace function public.before_task_entry() returns trigger
language plpgsql security definer set search_path = public as $$
declare
  t public.tasks%rowtype;
  who text;
begin
  if auth.uid() is null then
    raise exception 'sign in to enter';
  end if;
  select name into who from public.profiles where id = auth.uid();
  if who is null then
    raise exception 'choose a display name first';
  end if;
  select * into t from public.tasks where id = new.task;
  if not found then
    raise exception 'no such task';
  end if;
  if now() > t.entries_close then
    raise exception 'entries have closed';
  end if;
  new.user_id := auth.uid();
  new.maker := who;
  new.title := btrim(new.title);
  new.note := btrim(new.note);
  new.approved := false;
  new.created_at := now();
  return new;
end $$;
drop trigger if exists before_task_entry on public.task_entries;
create trigger before_task_entry before insert on public.task_entries
  for each row execute function public.before_task_entry();

-- A vote is the voter's own, for an approved entry of the same task that is not theirs, cast while
-- voting is open, from an account made before entries closed. A moderator may only void or restore it;
-- a voter changing their vote cannot undo a void.
create or replace function public.before_task_vote() returns trigger
language plpgsql security definer set search_path = public as $$
declare
  t public.tasks%rowtype;
  e public.task_entries%rowtype;
begin
  if tg_op = 'UPDATE' then
    if old.user_id is distinct from auth.uid() then
      if not public.is_moderator() then
        raise exception 'that is not your vote';
      end if;
      if new.entry <> old.entry or new.task <> old.task or new.user_id <> old.user_id then
        raise exception 'a moderator may only void or restore a vote';
      end if;
      return new;
    end if;
  end if;
  if auth.uid() is null then
    raise exception 'sign in to vote';
  end if;
  if not exists (select 1 from public.profiles where id = auth.uid()) then
    raise exception 'choose a display name first';
  end if;
  select * into t from public.tasks where id = new.task;
  if not found then
    raise exception 'no such task';
  end if;
  if now() <= t.entries_close then
    raise exception 'voting opens when entries close';
  end if;
  if now() > t.votes_close then
    raise exception 'voting has closed';
  end if;
  if (select created_at from auth.users where id = auth.uid()) > t.entries_close then
    raise exception 'only accounts made before entries closed can vote';
  end if;
  select * into e from public.task_entries where id = new.entry;
  if not found or e.task <> new.task or not e.approved then
    raise exception 'no such entry';
  end if;
  if e.user_id = auth.uid() then
    raise exception 'you cannot vote for your own entry';
  end if;
  new.user_id := auth.uid();
  if tg_op = 'UPDATE' then
    new.voided := old.voided;
  else
    new.voided := false;
  end if;
  new.updated_at := now();
  return new;
end $$;
drop trigger if exists before_task_vote on public.task_votes;
create trigger before_task_vote before insert or update on public.task_votes
  for each row execute function public.before_task_vote();

-- The pool, the totals and the result, without naming accounts. The count of votes for each entry stays
-- hidden until voting closes.
create or replace function public.task_pool(p_task text)
returns table (name text, amount integer, paid boolean, created_at timestamptz)
language sql stable security definer set search_path = public as $$
  select case when p.named then coalesce(pr.name, 'Anonymous') else 'Anonymous' end, p.amount, p.paid, p.created_at
  from public.task_pledges p left join public.profiles pr on pr.id = p.user_id
  where p.task = p_task and p.approved
  order by p.amount desc, p.created_at
$$;

create or replace function public.task_totals(p_task text)
returns table (pledged integer, pledgers integer, paid integer, entries integer, voters integer, voided integer)
language sql stable security definer set search_path = public as $$
  select
    (select coalesce(sum(amount), 0)::integer from public.task_pledges where task = p_task and approved),
    (select count(distinct user_id)::integer from public.task_pledges where task = p_task and approved),
    (select coalesce(sum(amount), 0)::integer from public.task_pledges where task = p_task and approved and paid),
    (select count(*)::integer from public.task_entries where task = p_task and approved),
    (select count(*)::integer from public.task_votes where task = p_task and not voided),
    (select count(*)::integer from public.task_votes where task = p_task and voided)
$$;

create or replace function public.task_tally(p_task text)
returns table (entry uuid, votes integer)
language sql stable security definer set search_path = public as $$
  select e.id, (count(v.user_id) filter (where not v.voided))::integer
  from public.task_entries e
  join public.tasks t on t.id = e.task
  left join public.task_votes v on v.entry = e.id
  where e.task = p_task and e.approved and now() > t.votes_close
  group by e.id
  order by 2 desc
$$;

alter table public.tasks enable row level security;
alter table public.task_pledges enable row level security;
alter table public.task_entries enable row level security;
alter table public.task_votes enable row level security;

drop policy if exists "tasks are public" on public.tasks;
create policy "tasks are public" on public.tasks for select using (true);

drop policy if exists "read your own pledges or moderate" on public.task_pledges;
create policy "read your own pledges or moderate" on public.task_pledges for select to authenticated
  using (user_id = auth.uid() or public.is_moderator());
drop policy if exists "pledge as yourself" on public.task_pledges;
create policy "pledge as yourself" on public.task_pledges for insert to authenticated with check (user_id = auth.uid());
drop policy if exists "withdraw before approval or moderate" on public.task_pledges;
create policy "withdraw before approval or moderate" on public.task_pledges for delete to authenticated
  using ((user_id = auth.uid() and not approved) or public.is_moderator());
drop policy if exists "moderators approve and mark paid" on public.task_pledges;
create policy "moderators approve and mark paid" on public.task_pledges for update to authenticated
  using (public.is_moderator()) with check (public.is_moderator());

drop policy if exists "read approved entries" on public.task_entries;
create policy "read approved entries" on public.task_entries for select
  using (approved or user_id = auth.uid() or public.is_moderator());
drop policy if exists "enter as yourself" on public.task_entries;
create policy "enter as yourself" on public.task_entries for insert to authenticated with check (user_id = auth.uid());
drop policy if exists "remove your own or moderate" on public.task_entries;
create policy "remove your own or moderate" on public.task_entries for delete to authenticated
  using ((user_id = auth.uid() and now() <= (select t.entries_close from public.tasks t where t.id = task))
         or public.is_moderator());
drop policy if exists "moderators approve entries" on public.task_entries;
create policy "moderators approve entries" on public.task_entries for update to authenticated
  using (public.is_moderator()) with check (public.is_moderator());

drop policy if exists "read your own vote or moderate" on public.task_votes;
create policy "read your own vote or moderate" on public.task_votes for select to authenticated
  using (user_id = auth.uid() or public.is_moderator());
drop policy if exists "vote as yourself" on public.task_votes;
create policy "vote as yourself" on public.task_votes for insert to authenticated with check (user_id = auth.uid());
drop policy if exists "change your vote or moderate" on public.task_votes;
create policy "change your vote or moderate" on public.task_votes for update to authenticated
  using (user_id = auth.uid() or public.is_moderator()) with check (user_id = auth.uid() or public.is_moderator());

revoke all on public.tasks, public.task_pledges, public.task_entries, public.task_votes from anon, authenticated;
grant select on public.tasks to anon, authenticated;
grant select (id, task, maker, title, url, note, ai_generated, approved, created_at) on public.task_entries to anon;
grant select, insert, delete on public.task_entries to authenticated;
grant update (approved) on public.task_entries to authenticated;
grant select, insert, delete on public.task_pledges to authenticated;
grant update (approved, paid) on public.task_pledges to authenticated;
grant select, insert on public.task_votes to authenticated;
grant update (task, entry, voided, updated_at) on public.task_votes to authenticated;
grant execute on function public.task_pool(text), public.task_totals(text), public.task_tally(text) to anon, authenticated;
