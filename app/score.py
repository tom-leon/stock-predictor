"""Works out, from daily prices, whether a saved prediction was right."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
LATE_AFTER = timedelta(minutes=30)
WEEK = 5  # trading days

CONFIDENCE_GROUPS = [
    ("50 to 59% sure", 0, 59),
    ("60 to 69% sure", 60, 69),
    ("70 to 79% sure", 70, 79),
    ("80 to 89% sure", 80, 89),
    ("90% sure or more", 90, 100),
]


def opens_at(day):
    return datetime.combine(day, time(9, 30), NEW_YORK)


def closes_at(day):
    # Days the market shuts early (1 pm, a few a year) are treated as normal days.
    return datetime.combine(day, time(16, 0), NEW_YORK)


def percent(start, end):
    return round((end - start) / start * 100, 2)


def result(direction, stock, market, news_at):
    """stock and market map a trading day to (opening price, closing price)."""
    days = sorted(day for day in stock if day in market)
    before_days = [day for day in days if closes_at(day) <= news_at]
    if not before_days:
        return {"before": None, "first_close": None, "week": None}
    start = len(before_days) - 1
    before = days[start]

    def check(day):
        stock_pct = percent(stock[before][1], stock[day][1])
        market_pct = percent(market[before][1], market[day][1])
        vs_market = round(stock_pct - market_pct, 2)
        return {
            "day": day,
            "price": stock[day][1],
            "stock_pct": stock_pct,
            "market_pct": market_pct,
            "vs_market": vs_market,
            "right": vs_market > 0 if direction == "up" else vs_market < 0,
        }

    first_close = check(days[start + 1]) if len(days) > start + 1 else None
    week = None
    if len(days) > start + WEEK:
        week_day = days[start + WEEK]
        week = check(week_day)
        open_day = next(day for day in days if opens_at(day) > news_at)
        week["open_day"] = open_day
        week["open_price"] = stock[open_day][0]
        week["from_open_vs_market"] = round(
            percent(stock[open_day][0], stock[week_day][1]) - percent(market[open_day][0], market[week_day][1]), 2
        )
    return {
        "before": {"day": before, "price": stock[before][1]},
        "first_close": first_close,
        "week": week,
    }


def is_late(news_at, predicted_at):
    return predicted_at - news_at > LATE_AFTER


def scoreboard(cards):
    on_time = [card for card in cards if not card["late"]]

    def count(group, check):
        checked = [card["result"][check] for card in group if card["result"][check]]
        return {"right": sum(1 for c in checked if c["right"]), "total": len(checked)}

    return {
        "first_close": count(on_time, "first_close"),
        "week": count(on_time, "week"),
        "late": len(cards) - len(on_time),
        "by_confidence": [
            {
                "label": label,
                "first_close": count([c for c in on_time if low <= c["confidence"] <= high], "first_close"),
                "week": count([c for c in on_time if low <= c["confidence"] <= high], "week"),
            }
            for label, low, high in CONFIDENCE_GROUPS
        ],
    }
