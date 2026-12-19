from datetime import date, datetime, timezone
from pathlib import Path

from app.news import parse_feed
from app.prices import newest_day_due, parse_bars
from app.score import NEW_YORK

FIXTURES = Path(__file__).parent / "fixtures"
NEWS = (FIXTURES / "yahoo_news_nvda.xml").read_text()
PRICES = (FIXTURES / "yahoo_prices_nvda.json").read_text()


def test_every_news_item_in_the_feed_is_read():
    assert len(parse_feed(NEWS, "NVDA")) == 19


def test_a_news_item_keeps_the_exact_second_it_came_out():
    newest = parse_feed(NEWS, "NVDA")[0]
    assert newest["published_at"] == datetime(2026, 12, 19, 17, 53, 1, tzinfo=timezone.utc)
    assert newest["title"].startswith("Is Nvidia Stock a Steal at $137")
    assert newest["url"].startswith("https://www.fool.com/")
    assert newest["ticker"] == "NVDA"


def test_a_news_item_with_no_time_on_it_is_skipped():
    feed = "<rss><channel><item><guid>a</guid><title>No time</title><link>https://example.com</link></item></channel></rss>"
    assert parse_feed(feed, "NVDA") == []


def test_each_trading_day_has_its_opening_and_closing_price():
    bars = parse_bars(PRICES, now=datetime(2026, 12, 20, 12, 0, tzinfo=NEW_YORK))
    assert bars[date(2026, 12, 18)] == (137.69, 141.22)
    assert len(bars) == 21


def test_a_day_that_is_still_being_traded_is_left_out():
    bars = parse_bars(PRICES, now=datetime(2026, 12, 18, 12, 0, tzinfo=NEW_YORK))
    assert date(2026, 12, 18) not in bars
    assert date(2026, 12, 17) in bars


def test_a_day_is_left_out_until_twenty_minutes_after_the_market_closes():
    just_closed = parse_bars(PRICES, now=datetime(2026, 12, 18, 16, 10, tzinfo=NEW_YORK))
    settled = parse_bars(PRICES, now=datetime(2026, 12, 18, 16, 20, tzinfo=NEW_YORK))
    assert date(2026, 12, 18) not in just_closed
    assert date(2026, 12, 18) in settled


def test_on_a_saturday_the_newest_price_to_expect_is_fridays():
    assert newest_day_due(datetime(2026, 12, 19, 11, 0, tzinfo=NEW_YORK)) == date(2026, 12, 18)


def test_on_a_monday_morning_the_newest_price_to_expect_is_still_fridays():
    assert newest_day_due(datetime(2026, 12, 21, 9, 0, tzinfo=NEW_YORK)) == date(2026, 12, 18)


def test_right_after_the_close_the_newest_price_to_expect_is_the_day_befores():
    assert newest_day_due(datetime(2026, 12, 17, 16, 5, tzinfo=NEW_YORK)) == date(2026, 12, 16)


def test_once_the_close_has_settled_the_newest_price_to_expect_is_todays():
    assert newest_day_due(datetime(2026, 12, 17, 16, 20, tzinfo=NEW_YORK)) == date(2026, 12, 17)
