-- Buffet nights: some nights the club charges one price however many
-- games a player plays (250 baht, play all night), instead of the court
-- fee plus a price per game. Chosen for the whole night when it is opened.
--
-- sessions.buffet_price: null is the usual per-game night; a number is a
-- buffet night at that price. A player who checked in and played no game
-- still owes nothing, as on any night.
--
-- club_settings.default_buffet_price: what the "buffet" switch fills in
-- when an admin opens a night.
--
-- Run once, after 0052. Every night already in the table stays per-game.

alter table sessions
    add column buffet_price numeric(10, 2)
        check (buffet_price is null or buffet_price >= 0);

alter table club_settings
    add column default_buffet_price numeric(10, 2) not null default 250
        check (default_buffet_price >= 0);
