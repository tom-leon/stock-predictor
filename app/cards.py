"""Builds what the page shows: one card per big news item, plus the scoreboard."""

from app.db import iso, load_bars, parse_time
from app.predict import MAX_AGE
from app.prices import MARKET
from app.score import is_late, result, scoreboard


def build(conn, now):
    market = load_bars(conn, MARKET)
    stocks = {}
    cards = []
    # SQLite fills url from the same row that holds the earliest published_at.
    rows = conn.execute(
        "SELECT e.*, MIN(h.published_at) AS first_out_at, h.url AS first_url, COUNT(h.id) AS reports"
        " FROM events e JOIN headlines h ON h.event_id = e.id"
        " GROUP BY e.id ORDER BY first_out_at DESC"
    )
    for row in rows:
        ticker = row["ticker"]
        if ticker not in stocks:
            stocks[ticker] = load_bars(conn, ticker)
        first_out_at, predicted_at = parse_time(row["first_out_at"]), parse_time(row["predicted_at"])
        cards.append(
            {
                "id": row["id"],
                "ticker": ticker,
                "title": row["title"],
                "first_out_at": first_out_at,
                "first_url": row["first_url"],
                "reports": row["reports"],
                "direction": row["direction"],
                "confidence": row["confidence"],
                "reason": row["reason"],
                "predicted_at": predicted_at,
                "late": is_late(first_out_at, predicted_at),
                "result": result(row["direction"], stocks[ticker], market, first_out_at),
            }
        )
    count = lambda sql, *args: conn.execute(sql, args).fetchone()[0]
    return {
        "scoreboard": scoreboard(cards),
        "cards": cards,
        "headlines": count("SELECT COUNT(*) FROM headlines"),
        "waiting": count("SELECT COUNT(*) FROM headlines WHERE checked = 0 AND published_at >= ?", iso(now - MAX_AGE)),
    }
