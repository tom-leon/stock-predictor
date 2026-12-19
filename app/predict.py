"""Asks Claude which new headlines are big news and what the stock will do, and saves its answer."""

from datetime import timedelta
from typing import Literal

import anthropic
from pydantic import BaseModel

from app.db import iso

MODEL = "claude-opus-5-5"
MAX_AGE = timedelta(hours=24)  # older news is never sent: the price has long since reacted
REMEMBER = timedelta(days=3)  # how far back the AI is shown events it already recorded

SYSTEM = """\
You watch company news for a private investor who wants to learn how well an AI can predict \
stock moves. You get a batch of new headlines about companies on their watchlist, each with \
the time it was published, and a list of news events already recorded.

Pick out the big news: something that happened to a company and that a reasonable investor \
would expect to move its share price. For example a chief executive leaving or returning, \
results or guidance that surprised, a merger or acquisition, a regulator's decision, a major \
product failure or recall, a large contract won or lost, fraud, or a lawsuit with real money \
at stake. Most headlines are not this. Opinion pieces, "is it a buy" articles, analyst \
price-target changes, market round-ups, and reports that only describe a price move with no \
new cause are not events. When in doubt, leave it out; an empty answer is normal.

For each big event give one prediction: will the company's shares do better ("up") or worse \
("down") than the S&P 500, measured from the last closing price before the news to the first \
close after it and to the close one trading week later? Say how sure you are as a whole \
number from 50 to 99, where 50 is a coin flip. These numbers get checked against what really \
happens, so say 60 when you mean 60. Give the reason in one or two plain sentences. Predict \
from the event itself: you are judging how the market will react, not repeating a reaction a \
headline already describes.

Group headlines about the same event into one event and list all their ids. Write the title \
as a plain statement of what happened. Use the company's ticker from the watchlist. If a \
headline is another report of an event in the already-recorded list, do not create a new \
event: put it under repeats with that event's id.
"""


class Call(BaseModel):
    headline_ids: list[int]
    ticker: str
    title: str
    direction: Literal["up", "down"]
    confidence: int
    reason: str


class Repeat(BaseModel):
    headline_id: int
    event_id: int


class Answer(BaseModel):
    events: list[Call]
    repeats: list[Repeat]


def ask_claude(headlines, recent_events, tickers):
    lines = [f"Watchlist: {', '.join(tickers)}", "", "Already recorded events:"]
    lines += [f"(id {e['id']}) {e['ticker']}: {e['title']}" for e in recent_events] or ["none"]
    lines += ["", "New headlines:"]
    for h in headlines:
        lines += [
            f"(id {h['id']}) {h['ticker']} | published {h['published_at']}",
            f"Title: {h['title']}",
            f"Summary: {h['summary']}",
            "",
        ]
    response = anthropic.Anthropic().messages.parse(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM,
        messages=[{"role": "user", "content": "\n".join(lines)}],
        output_format=Answer,
    )
    if response.parsed_output is None:
        raise RuntimeError(f"Claude gave no usable answer (stopped because: {response.stop_reason})")
    return response.parsed_output


def run_ai(conn, tickers, now, ask=ask_claude):
    conn.execute("UPDATE headlines SET checked = 1 WHERE checked = 0 AND published_at < ?", (iso(now - MAX_AGE),))
    conn.commit()
    headlines = conn.execute("SELECT * FROM headlines WHERE checked = 0 ORDER BY published_at").fetchall()
    if not headlines:
        return
    recent = conn.execute("SELECT id, ticker, title FROM events WHERE predicted_at >= ?", (iso(now - REMEMBER),))
    answer = ask(headlines, recent.fetchall(), tickers)

    sent = {h["id"] for h in headlines}
    for call in answer.events:
        linked = [i for i in call.headline_ids if i in sent]
        if call.ticker not in tickers or not linked:
            continue
        event_id = conn.execute(
            "INSERT INTO events (ticker, title, direction, confidence, reason, predicted_at, model)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (call.ticker, call.title, call.direction, min(99, max(50, call.confidence)), call.reason, iso(now), MODEL),
        ).lastrowid
        conn.executemany("UPDATE headlines SET event_id = ? WHERE id = ?", [(event_id, i) for i in linked])
    for repeat in answer.repeats:
        known = conn.execute("SELECT 1 FROM events WHERE id = ?", (repeat.event_id,)).fetchone()
        if repeat.headline_id in sent and known:
            conn.execute("UPDATE headlines SET event_id = ? WHERE id = ?", (repeat.event_id, repeat.headline_id))
    conn.executemany("UPDATE headlines SET checked = 1 WHERE id = ?", [(i,) for i in sent])
    conn.commit()
