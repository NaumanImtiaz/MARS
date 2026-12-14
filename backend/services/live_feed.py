"""Free live market data, no API keys.

  * Crypto (BTC)  -> Binance public WebSocket (real-time, push).
  * Stocks (AAPL, TSLA) -> yfinance polling (Yahoo; unofficial, may lag ~15 min,
                           and only moves during US market hours).
If nothing can be fetched (offline), callers fall back to the simulated feed.
"""
from __future__ import annotations

import asyncio
import json
import time
import urllib.request
from datetime import datetime, timezone

from services.market_feed import normalize_market_symbol

try:
    import websockets
except ImportError:  # pragma: no cover
    websockets = None

try:
    import yfinance as yf
except ImportError:  # pragma: no cover
    yf = None

CRYPTO = {"BTC": "BTCUSDT"}          # our symbol -> Binance pair
STOCKS = {"AAPL": "AAPL", "TSLA": "TSLA"}  # our symbol -> Yahoo ticker
BINANCE_WS = "wss://stream.binance.com:9443/stream?streams=" + "/".join(
    f"{p.lower()}@miniTicker" for p in CRYPTO.values()
)
BINANCE_REST = "https://api.binance.com/api/v3/klines"
STOCK_POLL_SECONDS = 10

# timeframe -> (binance interval, yahoo interval, yahoo period)
TF = {
    "1m": ("1m", "1m", "1d"),
    "15m": ("15m", "15m", "5d"),
    "1h": ("1h", "60m", "1mo"),
    "4h": ("4h", "60m", "3mo"),   # yahoo has no 4h: resampled below
    "1d": ("1d", "1d", "1y"),
}


class LiveFeed:
    def __init__(self):
        self.quotes: dict[str, dict] = {}
        self._tasks: list[asyncio.Task] = []

    # ---------- lifecycle ----------
    async def start(self):
        if websockets:
            self._tasks.append(asyncio.create_task(self._binance_loop()))
        if yf:
            self._tasks.append(asyncio.create_task(self._stock_loop()))

    async def stop(self):
        for t in self._tasks:
            t.cancel()

    # ---------- state ----------
    def has_data(self) -> bool:
        return bool(self.quotes)

    def prices(self) -> dict[str, float]:
        return {s: q["price"] for s, q in self.quotes.items()}

    def tickers(self) -> list[dict]:
        out = []
        for sym in [*STOCKS, *CRYPTO]:
            q = self.quotes.get(sym)
            if not q:
                continue
            prev = q["previous_close"] or q["price"]
            change = q["price"] - prev
            out.append({
                "symbol": sym,
                "price": round(q["price"], 2),
                "previous_close": round(prev, 2),
                "change": round(change, 2),
                "change_pct": round(change / prev * 100, 2) if prev else 0.0,
                "high": round(q["high"], 2),
                "low": round(q["low"], 2),
                "volume": int(q["volume"]),
                "source": q["source"],
                "age_s": int(time.time() - q["ts"]),
            })
        return out

    # ---------- crypto: Binance WebSocket ----------
    async def _binance_loop(self):
        backoff = 1
        while True:
            try:
                async with websockets.connect(BINANCE_WS, ping_interval=20) as ws:
                    backoff = 1
                    async for raw in ws:
                        d = json.loads(raw).get("data", {})
                        pair = d.get("s")
                        sym = next((k for k, v in CRYPTO.items() if v == pair), None)
                        if not sym:
                            continue
                        self.quotes[sym] = {
                            "price": float(d["c"]), "previous_close": float(d["o"]),
                            "high": float(d["h"]), "low": float(d["l"]),
                            "volume": float(d["v"]), "ts": time.time(), "source": "Binance WS",
                        }
            except asyncio.CancelledError:
                raise
            except Exception:
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30)

    # ---------- stocks: yfinance polling ----------
    def _poll_stocks_blocking(self):
        for sym, tk in STOCKS.items():
            try:
                fi = yf.Ticker(tk).fast_info
                price = float(fi["last_price"])
                self.quotes[sym] = {
                    "price": price, "previous_close": float(fi["previous_close"]),
                    "high": float(fi.get("day_high") or price), "low": float(fi.get("day_low") or price),
                    "volume": float(fi.get("last_volume") or 0), "ts": time.time(), "source": "Yahoo",
                }
            except Exception:
                continue

    async def _stock_loop(self):
        while True:
            await asyncio.to_thread(self._poll_stocks_blocking)
            await asyncio.sleep(STOCK_POLL_SECONDS)

    # ---------- history (real candles) ----------
    def _history_blocking(self, symbol: str, timeframe: str, points: int) -> list[dict]:
        symbol = normalize_market_symbol(symbol)
        timeframe = timeframe.strip().lower()
        b_int, y_int, y_period = TF.get(timeframe, TF["1h"])
        if symbol in CRYPTO:
            url = f"{BINANCE_REST}?symbol={CRYPTO[symbol]}&interval={b_int}&limit={points}"
            with urllib.request.urlopen(url, timeout=10) as r:
                rows = json.loads(r.read().decode())
            return [{"time": int(k[0] // 1000), "open": float(k[1]), "high": float(k[2]),
                     "low": float(k[3]), "close": float(k[4])} for k in rows]
        if symbol in STOCKS and yf:
            df = yf.Ticker(STOCKS[symbol]).history(period=y_period, interval=y_int)
            if timeframe == "4h" and not df.empty:
                df = df.resample("4h").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()
            df = df.tail(points)
            return [{"time": int(ts.timestamp()), "open": float(r.Open), "high": float(r.High),
                     "low": float(r.Low), "close": float(r.Close)} for ts, r in df.iterrows()]
        return []

    async def history(self, symbol: str, timeframe: str, points: int) -> list[dict]:
        try:
            return await asyncio.to_thread(self._history_blocking, symbol, timeframe, points)
        except Exception:
            return []
