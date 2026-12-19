from datetime import date, datetime, timedelta

from app.score import NEW_YORK, is_late, result, scoreboard

# Two trading weeks around a made-up piece of news. (open, close) per day.
DAYS = [date(2026, 12, d) for d in (7, 8, 9, 10, 11, 14, 15, 16, 17, 18)]
STOCK = {d: (100.0, 100.0) for d in DAYS}
MARKET = {d: (500.0, 500.0) for d in DAYS}


def new_york(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=NEW_YORK)


def prices(base, changes):
    return {**base, **{date(2026, 12, d): p for d, p in changes.items()}}


def test_news_after_the_market_closes_starts_from_that_days_closing_price():
    r = result("down", STOCK, MARKET, new_york(8, 16, 5))
    assert r["before"]["day"] == date(2026, 12, 8)


def test_news_while_the_market_is_open_starts_from_the_closing_price_of_the_day_before():
    r = result("down", STOCK, MARKET, new_york(8, 10))
    assert r["before"]["day"] == date(2026, 12, 7)


def test_news_on_a_weekend_starts_from_fridays_closing_price():
    r = result("down", STOCK, MARKET, new_york(13, 12))
    assert r["before"]["day"] == date(2026, 12, 11)


def test_the_first_check_is_the_first_closing_price_after_the_news():
    r = result("down", STOCK, MARKET, new_york(8, 16, 5))
    assert r["first_close"]["day"] == date(2026, 12, 9)


def test_the_second_check_is_one_trading_week_after_the_starting_price():
    r = result("down", STOCK, MARKET, new_york(8, 16, 5))
    assert r["week"]["day"] == date(2026, 12, 15)


def test_a_check_stays_empty_until_its_day_has_a_price():
    first_three_days = {d: STOCK[d] for d in DAYS[:3]}
    r = result("down", first_three_days, MARKET, new_york(8, 16, 5))
    assert r["first_close"] is not None
    assert r["week"] is None


def test_nothing_is_checked_when_there_is_no_price_from_before_the_news():
    r = result("down", {}, MARKET, new_york(8, 16, 5))
    assert r == {"before": None, "first_close": None, "week": None}


def test_saying_down_is_right_when_the_stock_falls_more_than_the_market():
    stock = prices(STOCK, {9: (95.0, 90.0)})
    market = prices(MARKET, {9: (500.0, 495.0)})
    first = result("down", stock, market, new_york(8, 16, 5))["first_close"]
    assert first["stock_pct"] == -10.0
    assert first["market_pct"] == -1.0
    assert first["vs_market"] == -9.0
    assert first["right"] is True


def test_saying_up_is_wrong_when_the_stock_rises_less_than_the_market():
    stock = prices(STOCK, {9: (100.0, 101.0)})
    market = prices(MARKET, {9: (500.0, 515.0)})
    first = result("up", stock, market, new_york(8, 16, 5))["first_close"]
    assert first["vs_market"] == -2.0
    assert first["right"] is False


def test_saying_down_is_right_when_the_stock_rises_but_the_market_rises_more():
    stock = prices(STOCK, {9: (100.0, 101.0)})
    market = prices(MARKET, {9: (500.0, 515.0)})
    assert result("down", stock, market, new_york(8, 16, 5))["first_close"]["right"] is True


def test_the_week_check_also_shows_the_move_from_the_first_opening_price_after_the_news():
    stock = prices(STOCK, {9: (80.0, 90.0), 15: (100.0, 88.0)})
    week = result("down", stock, MARKET, new_york(8, 16, 5))["week"]
    assert week["open_day"] == date(2026, 12, 9)
    assert week["open_price"] == 80.0
    assert week["from_open_vs_market"] == 10.0


def test_a_prediction_saved_within_half_an_hour_of_the_news_is_on_time():
    assert is_late(new_york(8, 16, 5), new_york(8, 16, 35)) is False


def test_a_prediction_saved_more_than_half_an_hour_after_the_news_is_late():
    assert is_late(new_york(8, 16, 5), new_york(8, 16, 36)) is True


def card(right_first, right_week=None, confidence=70, late=False):
    return {
        "late": late,
        "confidence": confidence,
        "result": {
            "first_close": None if right_first is None else {"right": right_first},
            "week": None if right_week is None else {"right": right_week},
        },
    }


def test_the_scoreboard_counts_right_answers_out_of_the_ones_already_checked():
    board = scoreboard([card(True, True), card(True, False), card(False), card(None)])
    assert board["first_close"] == {"right": 2, "total": 3}
    assert board["week"] == {"right": 1, "total": 2}


def test_late_predictions_are_left_out_of_the_scoreboard_and_counted_apart():
    board = scoreboard([card(True), card(True, late=True)])
    assert board["first_close"] == {"right": 1, "total": 1}
    assert board["late"] == 1


def test_the_scoreboard_splits_answers_by_how_sure_the_ai_was():
    board = scoreboard([card(True, confidence=85), card(False, confidence=88), card(True, confidence=55)])
    by_label = {row["label"]: row for row in board["by_confidence"]}
    assert by_label["80 to 89% sure"]["first_close"] == {"right": 1, "total": 2}
    assert by_label["50 to 59% sure"]["first_close"] == {"right": 1, "total": 1}
    assert by_label["90% sure or more"]["first_close"] == {"right": 0, "total": 0}
