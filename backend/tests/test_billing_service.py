from app.services import billing_service


def test_nothing_is_owed_when_no_games_were_played() -> None:
    """Checked in, hurt before the first game: the club doesn't charge."""
    assert billing_service.compute_amount_calc(0, 80.0, 29.0) == 0.0


def test_one_game_pays_the_court_fee_and_one_shuttlecock() -> None:
    assert billing_service.compute_amount_calc(1, 80.0, 29.0) == 109.0


def test_adds_flat_shuttlecock_cost_per_game_not_split() -> None:
    assert billing_service.compute_amount_calc(3, 80.0, 29.0) == 80.0 + 3 * 29.0


def test_effective_amount_prefers_adjustment() -> None:
    assert billing_service.effective_amount(100.0, 80.0) == 80.0
    assert billing_service.effective_amount(100.0, None) == 100.0


def test_a_buffet_night_is_one_price_however_many_games() -> None:
    assert billing_service.compute_amount_calc(1, 80.0, 29.0, 250.0) == 250.0
    assert billing_service.compute_amount_calc(9, 80.0, 29.0, 250.0) == 250.0


def test_no_game_on_a_buffet_night_owes_nothing() -> None:
    assert billing_service.compute_amount_calc(0, 80.0, 29.0, 250.0) == 0.0


def test_night_amount_reads_the_session() -> None:
    per_game = {"court_fee_per_person": 80, "shuttlecock_price_per_game": 29, "buffet_price": None}
    buffet = {**per_game, "buffet_price": 250}
    assert billing_service.night_amount(3, per_game) == 167.0
    assert billing_service.night_amount(3, buffet) == 250.0
    # a session read before 0053 has no buffet_price at all
    assert billing_service.night_amount(3, {"court_fee_per_person": 80, "shuttlecock_price_per_game": 29}) == 167.0
