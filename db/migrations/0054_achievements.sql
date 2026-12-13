-- Achievements: what club members won at tournaments outside the club,
-- shown on the Hall of Fame page — who went, which event, which level
-- (มือ), and which place. e.g. Moree & Ballmu, 2nd place, มือ BGO, MUNDEE CUP.
--
-- player_ids are club members, so the card can show their face and link
-- to their profile; guest_names are partners from outside the club, typed
-- in by name. At least one of the two, four people at most (a team event).
--
-- place: 1 is the winner, 2 the runner-up, and so on. Two teams sharing
-- third (as most Thai brackets have) are two rows with place 3.
--
-- photo_url is a file the backend uploaded to the public `achievements`
-- bucket, or — for the first one, added with this migration — a file
-- shipped with the frontend under /achievements/.
--
-- Run once, after 0053.

create table achievements (
    id uuid primary key default gen_random_uuid(),
    event_name text not null check (char_length(btrim(event_name)) between 1 and 120),
    event_date date not null,
    level text check (level is null or char_length(btrim(level)) between 1 and 40),
    place smallint not null check (place between 1 and 16),
    player_ids uuid[] not null default '{}',
    guest_names text[] not null default '{}',
    photo_url text,
    created_at timestamptz not null default now(),
    check (cardinality(player_ids) + cardinality(guest_names) between 1 and 4)
);

create index idx_achievements_date on achievements (event_date desc, place);

alter table achievements enable row level security;
-- No policies — same deny-by-default posture as every other table (see
-- 0004_rls_policies.sql). Only the backend's service-role key touches this.

insert into storage.buckets (id, name, public)
values ('achievements', 'achievements', true)
on conflict (id) do nothing;

-- The first one: MUNDEE CUP, 12 Dec 2026 — 2nd place, มือ BGO.
-- Found by nickname, so this runs the same on any copy of the database;
-- a nickname that is not there is simply left out.
insert into achievements (event_name, event_date, level, place, player_ids, photo_url)
select
    'MUNDEE CUP',
    date '2026-12-12',
    'BGO',
    2,
    coalesce(
        array(
            select id from players
            where lower(nickname) in ('moree', 'ballmu')
            order by array_position(array['moree', 'ballmu'], lower(nickname))
        ),
        '{}'
    ),
    '/achievements/mundee-cup-2026-bgo.webp'
where exists (select 1 from players where lower(nickname) in ('moree', 'ballmu'));
