-- Members record their own match result in LINE.
--
-- Whoever in the match presses first counts, at once, with no confirmation
-- step: the admin can correct a wrong result later with แก้ผล, which
-- reverses the ELO it moved. Members cannot change a result once it is in.
--
-- reported_by / reported_at say which member pressed it, so the admin's
-- list can show "📱 บันทึกโดย Ball 21:42". Both stay null for a result the
-- admin recorded, and for every match before this migration.
--
-- on delete set null: players are deactivated rather than deleted, but if
-- one ever is, the match and its result must outlive who reported it.
alter table matches
    add column reported_by uuid references players (id) on delete set null,
    add column reported_at timestamptz;

-- "ผลไม่ถูก? แจ้งแอดมิน": a player in the match says the recorded result is
-- wrong. Only a flag for the admin to look at — it changes nothing by
-- itself. One flag per player per match; the admin clears them by
-- correcting the result or by marking it as right.
create table match_result_flags (
    match_id uuid not null references matches (id) on delete cascade,
    player_id uuid not null references players (id) on delete cascade,
    created_at timestamptz not null default now(),
    primary key (match_id, player_id)
);

alter table match_result_flags enable row level security;

-- matches_numbered selects m.*, and Postgres expands that star once, when the
-- view is created — the two new columns would never show through it. It
-- has to be rebuilt; `create or replace` cannot, because it only allows new
-- columns after the existing ones and match_no is last. Same definition and
-- the same fence as 0025.
drop view matches_numbered;

create view matches_numbered
with (security_invoker = true) as
select
    m.*,
    row_number() over (order by m.created_at, m.id) as match_no
from matches m;

revoke all on matches_numbered from anon, authenticated;
grant select on matches_numbered to service_role;
