"""Billing math: per-game cost derivation and effective-amount resolution.

Pure functions — no Supabase I/O — so the formula can be unit-tested
directly. Each player who plays pays a flat court fee once, plus a flat
shuttlecock cost per game they actually played (not split between
teammates/opponents). On a buffet night (sessions.buffet_price) they pay
that one price instead, however many games. Someone who checked in and never played a game —
hurt in the warm-up, came to watch — owes nothing. Check-in/checkout times are still recorded
for attendance and the matchmaking queue, but no longer feed into billing.
"""


def compute_amount_calc(
    game_count: int,
    court_fee_per_person: float,
    shuttlecock_price_per_game: float,
    buffet_price: float | None = None,
) -> float:
    if game_count <= 0:
        return 0.0
    if buffet_price is not None:
        return round(float(buffet_price), 2)
    return round(court_fee_per_person + game_count * shuttlecock_price_per_game, 2)


def night_amount(game_count: int, session: dict[str, object]) -> float:
    """What `game_count` games come to on this night, per game or buffet."""
    buffet = session.get("buffet_price")
    return compute_amount_calc(
        game_count,
        float(str(session["court_fee_per_person"])),
        float(str(session["shuttlecock_price_per_game"])),
        float(str(buffet)) if buffet is not None else None,
    )


def count_games_played(player_id: str, matches: list[dict[str, list[str]]]) -> int:
    """Counts completed matches (singles or doubles) `player_id` appears in."""
    return sum(
        1
        for match in matches
        if player_id in [*match["team1_player_ids"], *match["team2_player_ids"]]
    )


def effective_amount(amount_calc: float, amount_adjusted: float | None) -> float:
    return amount_adjusted if amount_adjusted is not None else amount_calc
