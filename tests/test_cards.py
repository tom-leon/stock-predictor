import sqlite3
from datetime import date, datetime, timedelta

import pytest

from app import db
from app.cards import build
from app.predict import Answer, Call, Repeat, run_ai
from app.score import NEW_YORK

NEWS_AT = datetime(2026, 12, 8, 16, 5, 12, tzinfo=NEW_YORK)
WATCHLIST = ["NVDA", "AAPL"]


@pytest.fixture
def conn():
    return db.connect(":memory:")


def report(guid, published_at=NEWS_AT, ticker="NVDA", title="Nvidia chief executive resigns"):
    return {
        "ticker": ticker,
        "guid": guid,
        "title": title,
        "summary": "The company said he will leave at the end of the month.",
        "url": f"https://example.com/{guid}",
        "published_at": published_at,
    }


def call(headline_ids, ticker="NVDA", confidence=85):
    return Call(
        headline_ids=headline_ids,
        ticker=ticker,
        title="Nvidia chief executive resigns",
        direction="down",
        confidence=confidence,
        reason="Founder-led company, no successor named.",
    )


class FakeAi:
    """Stands in for Claude: gives back the answers it was loaded with and remembers what it was sent."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.sent = []

    def __call__(self, headlines, recent_events, tickers):
        self.sent.append([h["guid"] for h in headlines])
        return self.answers.pop(0)


def one_card(conn, now=NEWS_AT):
    cards = build(conn, now)["cards"]
    assert len(cards) == 1
    return cards[0]


def test_the_same_news_item_is_only_saved_once(conn):
    db.save_headlines(conn, [report("a")], NEWS_AT)
    db.save_headlines(conn, [report("a")], NEWS_AT)
    assert build(conn, NEWS_AT)["headlines"] == 1


def test_big_news_gets_a_card_with_the_ais_prediction(conn):
    db.save_headlines(conn, [report("a")], NEWS_AT)
    run_ai(conn, WATCHLIST, NEWS_AT + timedelta(minutes=1), FakeAi(Answer(events=[call([1])], repeats=[])))
    card = one_card(conn)
    assert card["ticker"] == "NVDA"
    assert card["direction"] == "down"
    assert card["confidence"] == 85
    assert card["reason"] == "Founder-led company, no successor named."
    assert card["predicted_at"] == NEWS_AT + timedelta(minutes=1)


def test_news_the_ai_calls_small_gets_no_card(conn):
    db.save_headlines(conn, [report("a")], NEWS_AT)
    run_ai(conn, WATCHLIST, NEWS_AT, FakeAi(Answer(events=[], repeats=[])))
    assert build(conn, NEWS_AT)["cards"] == []


def test_a_saved_prediction_cannot_be_changed(conn):
    db.save_headlines(conn, [report("a")], NEWS_AT)
    run_ai(conn, WATCHLIST, NEWS_AT, FakeAi(Answer(events=[call([1])], repeats=[])))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE events SET direction = 'up'")


def test_the_news_time_on_a_card_is_the_earliest_report_of_it(conn):
    db.save_headlines(conn, [report("late", NEWS_AT + timedelta(minutes=9)), report("early", NEWS_AT)], NEWS_AT)
    run_ai(conn, WATCHLIST, NEWS_AT + timedelta(minutes=10), FakeAi(Answer(events=[call([1, 2])], repeats=[])))
    card = one_card(conn)
    assert card["first_out_at"] == NEWS_AT
    assert card["first_url"] == "https://example.com/early"
    assert card["reports"] == 2


def test_a_later_report_of_the_same_news_joins_the_card_it_belongs_to(conn):
    ai = FakeAi(
        Answer(events=[call([1])], repeats=[]),
        Answer(events=[], repeats=[Repeat(headline_id=2, event_id=1)]),
    )
    db.save_headlines(conn, [report("a")], NEWS_AT)
    run_ai(conn, WATCHLIST, NEWS_AT, ai)
    db.save_headlines(conn, [report("b", NEWS_AT + timedelta(hours=1))], NEWS_AT)
    run_ai(conn, WATCHLIST, NEWS_AT + timedelta(hours=1), ai)
    assert one_card(conn)["reports"] == 2


def test_an_older_report_found_later_moves_the_news_time_earlier(conn):
    ai = FakeAi(
        Answer(events=[call([1])], repeats=[]),
        Answer(events=[], repeats=[Repeat(headline_id=2, event_id=1)]),
    )
    db.save_headlines(conn, [report("a")], NEWS_AT)
    run_ai(conn, WATCHLIST, NEWS_AT, ai)
    db.save_headlines(conn, [report("older", NEWS_AT - timedelta(minutes=4))], NEWS_AT)
    run_ai(conn, WATCHLIST, NEWS_AT + timedelta(minutes=5), ai)
    assert one_card(conn)["first_out_at"] == NEWS_AT - timedelta(minutes=4)


def test_news_the_ai_has_already_looked_at_is_not_sent_again(conn):
    ai = FakeAi(Answer(events=[], repeats=[]), Answer(events=[], repeats=[]))
    db.save_headlines(conn, [report("a")], NEWS_AT)
    run_ai(conn, WATCHLIST, NEWS_AT, ai)
    db.save_headlines(conn, [report("b")], NEWS_AT)
    run_ai(conn, WATCHLIST, NEWS_AT, ai)
    assert ai.sent == [["a"], ["b"]]


def test_the_ai_is_not_asked_when_there_is_no_new_news(conn):
    ai = FakeAi()
    run_ai(conn, WATCHLIST, NEWS_AT, ai)
    assert ai.sent == []


def test_news_more_than_a_day_old_is_never_sent_to_the_ai(conn):
    ai = FakeAi(Answer(events=[], repeats=[]))
    db.save_headlines(conn, [report("old", NEWS_AT - timedelta(hours=25)), report("fresh")], NEWS_AT)
    run_ai(conn, WATCHLIST, NEWS_AT, ai)
    assert ai.sent == [["fresh"]]
    assert build(conn, NEWS_AT)["waiting"] == 0


def test_a_prediction_for_a_company_off_the_watchlist_is_dropped(conn):
    db.save_headlines(conn, [report("a")], NEWS_AT)
    run_ai(conn, WATCHLIST, NEWS_AT, FakeAi(Answer(events=[call([1], ticker="XYZ")], repeats=[])))
    assert build(conn, NEWS_AT)["cards"] == []


def test_a_prediction_that_points_at_no_real_news_item_is_dropped(conn):
    db.save_headlines(conn, [report("a")], NEWS_AT)
    run_ai(conn, WATCHLIST, NEWS_AT, FakeAi(Answer(events=[call([99])], repeats=[])))
    assert build(conn, NEWS_AT)["cards"] == []


def test_how_sure_the_ai_is_always_lands_between_50_and_99(conn):
    db.save_headlines(conn, [report("a"), report("b", ticker="AAPL")], NEWS_AT)
    answer = Answer(events=[call([1], confidence=140), call([2], ticker="AAPL", confidence=10)], repeats=[])
    run_ai(conn, WATCHLIST, NEWS_AT, FakeAi(answer))
    assert sorted(card["confidence"] for card in build(conn, NEWS_AT)["cards"]) == [50, 99]


def test_a_card_is_marked_late_when_the_prediction_came_long_after_the_news(conn):
    db.save_headlines(conn, [report("a")], NEWS_AT)
    run_ai(conn, WATCHLIST, NEWS_AT + timedelta(hours=3), FakeAi(Answer(events=[call([1])], repeats=[])))
    assert one_card(conn)["late"] is True


def test_a_card_shows_right_once_the_first_closing_price_after_the_news_is_in(conn):
    db.save_headlines(conn, [report("a")], NEWS_AT)
    run_ai(conn, WATCHLIST, NEWS_AT, FakeAi(Answer(events=[call([1])], repeats=[])))
    db.save_bars(conn, "NVDA", {date(2026, 12, 8): (141.0, 140.0), date(2026, 12, 9): (128.0, 126.0)})
    db.save_bars(conn, "^GSPC", {date(2026, 12, 8): (6000.0, 6000.0), date(2026, 12, 9): (6000.0, 5982.0)})
    found = build(conn, NEWS_AT + timedelta(days=2))
    first = found["cards"][0]["result"]["first_close"]
    assert first["price"] == 126.0
    assert first["stock_pct"] == -10.0
    assert first["market_pct"] == -0.3
    assert first["right"] is True
    assert found["scoreboard"]["first_close"] == {"right": 1, "total": 1}


def test_the_newest_news_is_the_first_card(conn):
    db.save_headlines(conn, [report("a"), report("b", NEWS_AT + timedelta(hours=1), ticker="AAPL")], NEWS_AT)
    run_ai(conn, WATCHLIST, NEWS_AT, FakeAi(Answer(events=[call([1]), call([2], ticker="AAPL")], repeats=[])))
    assert [card["ticker"] for card in build(conn, NEWS_AT)["cards"]] == ["AAPL", "NVDA"]
