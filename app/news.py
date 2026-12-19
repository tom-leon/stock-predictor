"""Reads Yahoo Finance's news feed for one company."""

import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

FEED = "https://feeds.finance.yahoo.com/rss/2.0/headline?s={ticker}&region=US&lang=en-US"


def parse_feed(text, ticker):
    items = []
    for item in ET.fromstring(text).iter("item"):
        guid, title, published = item.findtext("guid"), item.findtext("title"), item.findtext("pubDate")
        if not (guid and title and published):
            continue
        items.append(
            {
                "ticker": ticker,
                "guid": guid,
                "title": title.strip(),
                "summary": (item.findtext("description") or "").strip(),
                "url": item.findtext("link") or "",
                "published_at": parsedate_to_datetime(published),
            }
        )
    return items


def fetch(ticker):
    request = urllib.request.Request(FEED.format(ticker=ticker), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return parse_feed(response.read().decode(), ticker)
