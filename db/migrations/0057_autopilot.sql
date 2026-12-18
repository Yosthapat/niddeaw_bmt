-- Autopilot: the night runs its own courts while the admin plays.
--
-- The admin turns it on for a night and picks which courts are in use.
-- From then on, every time a result is recorded (a member in LINE, or the
-- admin) the freed court gets the next match: the first queued one whose
-- players are all free, or else a fresh pairing from the players waiting.
-- It also keeps a pairing or two queued ahead, so players see they're next.
--
-- auto_courts: the courts in use tonight, in the order to fill them.
--   null = autopilot off. Changing it mid-night is fine: a court taken out
--   keeps its running match until that match ends, then gets no new one.
-- auto_lookahead: how many pairings to keep queued ahead (0-3).
alter table sessions
    add column auto_courts text[],
    add column auto_lookahead int not null default 1
        check (auto_lookahead between 0 and 3);

-- A match the autopilot started or paired, for the 🤖 tag on the admin's
-- screen. Matches the admin starts keep false, as do all before this.
alter table matches
    add column autopilot boolean not null default false;

-- matches_numbered selects m.*, which Postgres expands once, when the view
-- is created (see 0056). Rebuilt so the new column shows through it — same
-- definition and the same fence as 0025.
drop view matches_numbered;

create view matches_numbered
with (security_invoker = true) as
select
    m.*,
    row_number() over (order by m.created_at, m.id) as match_no
from matches m;

revoke all on matches_numbered from anon, authenticated;
grant select on matches_numbered to service_role;
