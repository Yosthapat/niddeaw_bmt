-- NIDDEAW ID: a Pass holder's player card (backend app/services/court_id.py).
--
-- What they say about themselves — the hand they play with, height, a
-- social handle, six 0–10 ratings of their own game — and the gear they
-- use. The card also shows numbers the club works out (rank, win rate,
-- games, best run of wins); those are never stored here.
--
-- Only a holder can write it (the API checks the pass). Once the pass
-- runs out the card stays, read-only, and the profile shows it greyed.
--
-- Run once, after 0054. Nothing already written changes.

create table player_court_ids (
    player_id uuid primary key references players (id) on delete cascade,
    hand text check (hand in ('right', 'left')),
    height_cm smallint check (height_cm between 100 and 230),
    handle text check (handle is null or char_length(handle) between 1 and 30),
    -- {"power": 0-10, "defense": …, "speed": …, "control": …,
    --  "footwork": …, "tactics": …}
    ratings jsonb not null default '{}'::jsonb,
    -- {"racket": {"brand", "model", "custom", "photo_url"},
    --  "shoe": …, "string": {…, "tension"}, "grip": …}
    -- custom: typed by the member rather than picked from the catalogue;
    -- photo_url: their own picture of it (avatars bucket), custom only.
    gear jsonb not null default '{}'::jsonb,
    updated_at timestamptz not null default now()
);

alter table player_court_ids enable row level security;
