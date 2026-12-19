"""The one database file: news items, the AI's predictions, daily prices."""

import sqlite3
from datetime import date, datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    ticker TEXT NOT NULL,
    title TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('up', 'down')),
    confidence INTEGER NOT NULL,
    reason TEXT NOT NULL,
    predicted_at TEXT NOT NULL,
    model TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS headlines (
    id INTEGER PRIMARY KEY,
    ticker TEXT NOT NULL,
    guid TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    url TEXT NOT NULL,
    published_at TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    checked INTEGER NOT NULL DEFAULT 0,
    event_id INTEGER REFERENCES events (id)
);
CREATE TABLE IF NOT EXISTS bars (
    symbol TEXT NOT NULL,
    day TEXT NOT NULL,
    open REAL NOT NULL,
    close REAL NOT NULL,
    PRIMARY KEY (symbol, day)
);
CREATE TRIGGER IF NOT EXISTS prediction_is_locked
BEFORE UPDATE ON events
BEGIN
    SELECT RAISE(ABORT, 'a saved prediction cannot be changed');
END;
"""


def connect(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def iso(moment):
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def save_headlines(conn, items, now):
    conn.executemany(
        "INSERT OR IGNORE INTO headlines (ticker, guid, title, summary, url, published_at, fetched_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (i["ticker"], i["guid"], i["title"], i["summary"], i["url"], iso(i["published_at"]), iso(now))
            for i in items
        ],
    )
    conn.commit()


def save_bars(conn, symbol, bars):
    conn.executemany(
        "INSERT OR REPLACE INTO bars (symbol, day, open, close) VALUES (?, ?, ?, ?)",
        [(symbol, day.isoformat(), open_, close) for day, (open_, close) in bars.items()],
    )
    conn.commit()


def load_bars(conn, symbol):
    rows = conn.execute("SELECT day, open, close FROM bars WHERE symbol = ?", (symbol,))
    return {date.fromisoformat(r["day"]): (r["open"], r["close"]) for r in rows}


def parse_time(text):
    return datetime.fromisoformat(text)
