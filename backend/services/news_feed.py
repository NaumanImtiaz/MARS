from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
    import feedparser
except ImportError:  # pragma: no cover
    feedparser = None


class NewsFeedService:
    """Fetch and normalize market/news headlines from RSS feeds and optional provider APIs."""

    DEFAULT_FEEDS = [
        "https://feeds.finance.yahoo.com/rss/2.0/headline?s=AAPL,TSLA,BTC-USD&region=US&lang=en-US",
        "https://feeds.marketwatch.com/marketwatch/marketpulse?format=rss",
        "https://www.reutersagency.com/feed/?best-topics=business-finance&post_type=best",
    ]

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.getenv("ALPHAVANTAGE_API_KEY")

    def fetch_market_headlines(self, symbols: list[str] | None = None, limit: int = 6) -> list[dict[str, Any]]:
        symbols = symbols or ["AAPL", "TSLA", "BTC"]
        headlines: list[dict[str, Any]] = []

        if self.api_key:
            headlines.extend(self._fetch_alpha_vantage_headlines(symbols, limit))

        rss_headlines = self._fetch_rss_headlines(limit)
        headlines.extend(rss_headlines)

        deduped: dict[str, dict[str, Any]] = {}
        for item in headlines:
            title = item.get("headline") or item.get("title") or ""
            if title and title not in deduped:
                deduped[title] = item

        return list(deduped.values())[:limit]

    def _fetch_rss_headlines(self, limit: int) -> list[dict[str, Any]]:
        if feedparser is None:
            return []

        items: list[dict[str, Any]] = []
        for feed_url in self.DEFAULT_FEEDS:
            try:
                parsed = feedparser.parse(feed_url)
                for entry in parsed.entries[:limit]:
                    title = getattr(entry, "title", "") or ""
                    summary = getattr(entry, "summary", "") or ""
                    if not title:
                        continue
                    items.append(
                        {
                            "headline": title.strip(),
                            "summary": summary.strip(),
                            "source": getattr(entry, "source", {}).get("title", "Market Wire"),
                            "category": "macro",
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                        }
                    )
            except Exception:
                continue
        return items

    def _fetch_alpha_vantage_headlines(self, symbols: list[str], limit: int) -> list[dict[str, Any]]:
        if not self.api_key:
            return []

        symbols_param = ",".join(symbols)
        params = {
            "function": "NEWS_SENTIMENT",
            "tickers": symbols_param,
            "apikey": self.api_key,
            "limit": str(limit),
        }

        url = f"https://www.alphavantage.co/query?{urlencode(params)}"
        req = Request(url, headers={"User-Agent": "TREX/1.0"})

        try:
            with urlopen(req, timeout=12) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (URLError, ValueError, json.JSONDecodeError):
            return []

        feed = payload.get("feed") or []
        items: list[dict[str, Any]] = []
        for entry in feed[:limit]:
            title = entry.get("title") or ""
            summary = entry.get("summary") or ""
            if not title:
                continue
            items.append(
                {
                    "headline": title.strip(),
                    "summary": summary.strip(),
                    "source": entry.get("source") or "Alpha Vantage",
                    "category": "macro",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )
        return items

    def default_headlines(self, symbols: list[str] | None = None) -> list[dict[str, Any]]:
        fallback = [
            {
                "headline": "Fed signals larger rate-cut path as inflation cools below expectations",
                "summary": "Policy makers are signaling a slower inflation path, lifting growth expectations.",
                "source": "Reuters",
                "category": "macro",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            {
                "headline": "Chipmaker earnings surprise lifts AI infrastructure spending outlook",
                "summary": "Semiconductor and infrastructure names continue to lead risk appetite.",
                "source": "Bloomberg",
                "category": "earnings",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            {
                "headline": "Bitcoin ETF inflows accelerate after institutional custody expansion",
                "summary": "Institutional demand and reserve expansion are supporting crypto flows.",
                "source": "CoinDesk",
                "category": "crypto",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        ]
        if not symbols:
            return fallback
        filtered = []
        for item in fallback:
            if any(symbol in item["headline"].upper() for symbol in symbols):
                filtered.append(item)
        if filtered:
            return filtered
        return fallback
