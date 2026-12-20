"""The web app: checks news and prices every few minutes and serves the page."""

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app import db, news, prices
from app.cards import build
from app.predict import run_ai

ROOT = Path(__file__).parent.parent
DATABASE = ROOT / "data.db"
WATCHLIST = ROOT / "watchlist.txt"
EVERY = 900  # seconds between checks
PRICES_FOR = timedelta(days=21)  # keep fetching a company's prices this long after its latest prediction

log = logging.getLogger("uvicorn.error")
last_check = {"at": None, "problems": []}


def has_key():
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def check():
    """One round: read news, ask the AI about anything new, fetch prices that are due."""
    conn = db.connect(DATABASE)
    tickers = WATCHLIST.read_text().split()
    problems = []

    def attempt(what, step):
        try:
            step()
        except Exception as error:
            log.exception("%s failed", what)
            problems.append(f"{what} failed: {error}")

    now = datetime.now(timezone.utc)
    for ticker in tickers:
        attempt(f"Reading news for {ticker}", lambda: db.save_headlines(conn, news.fetch(ticker), now))
    if has_key():
        attempt("Asking the AI", lambda: run_ai(conn, tickers, datetime.now(timezone.utc)))

    recent = conn.execute(
        "SELECT DISTINCT ticker FROM events WHERE predicted_at >= ?", (db.iso(now - PRICES_FOR),)
    ).fetchall()
    for symbol in [prices.MARKET] + [row["ticker"] for row in recent]:
        if prices.newest_day_due(now) not in db.load_bars(conn, symbol):
            attempt(f"Reading prices for {symbol}", lambda: db.save_bars(conn, symbol, prices.fetch(symbol, now)))

    conn.close()
    last_check.update(at=now, problems=problems)


@asynccontextmanager
async def lifespan(app):
    async def loop():
        while True:
            await asyncio.to_thread(check)
            await asyncio.sleep(EVERY)

    task = asyncio.create_task(loop())
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan)


@app.get("/")
def page():
    return FileResponse(ROOT / "app" / "static" / "index.html")


@app.get("/api/cards")
def cards():
    conn = db.connect(DATABASE)
    found = build(conn, datetime.now(timezone.utc))
    conn.close()
    return {**found, "has_key": has_key(), "last_check": last_check}
