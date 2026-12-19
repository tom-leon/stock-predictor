"""Reads daily opening and closing prices from Yahoo Finance."""

import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from app.score import NEW_YORK, closes_at

MARKET = "^GSPC"  # the S&P 500
CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=3mo&interval=1d"
SETTLE = timedelta(minutes=20)  # Yahoo's closing price can still move for a few minutes after the close


def parse_bars(text, now):
    chart = json.loads(text)["chart"]["result"][0]
    quote = chart["indicators"]["quote"][0]
    bars = {}
    for stamp, open_, close in zip(chart["timestamp"], quote["open"], quote["close"]):
        day = datetime.fromtimestamp(stamp, NEW_YORK).date()
        if open_ is None or close is None or closes_at(day) + SETTLE > now:
            continue
        bars[day] = (round(open_, 2), round(close, 2))
    return bars


def newest_day_due(now):
    """The latest weekday whose closing price Yahoo should already have."""
    day = now.astimezone(NEW_YORK).date()
    while day.weekday() > 4 or closes_at(day) + SETTLE > now:
        day -= timedelta(days=1)
    return day


def fetch(symbol, now):
    url = CHART.format(symbol=urllib.parse.quote(symbol))
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return parse_bars(response.read().decode(), now)
