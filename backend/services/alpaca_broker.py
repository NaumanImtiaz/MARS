"""Adapter: makes Alpaca trading look like PaperBroker so main.py can route per user.

Reads are cached for a few seconds so the
1-second WebSocket loop doesn't hammer Alpaca's rate limit.
"""
from __future__ import annotations

import os
import threading
import time
from datetime import datetime, timedelta, timezone

from services.broker_client import AlpacaPaperClient, BrokerError, normalize_crypto_symbol
from services.paper_broker import MAX_AUTO_ORDER_PCT, MAX_POSITION_PCT, OrderRejected

CACHE_SECONDS = 4
STARTING_EQUITY = float(os.getenv("ALPACA_STARTING_EQUITY", "100000"))


def _app_symbol(symbol: str) -> str:
    normalized = normalize_crypto_symbol(symbol)
    return normalized[:-4] if normalized.endswith("/USD") else normalized


class AlpacaBroker:
    def __init__(self, client: AlpacaPaperClient | None = None):
        self.client = client or AlpacaPaperClient()
        self.client.authenticate()                 # fail fast on bad keys
        self._lock = threading.Lock()
        self._cache: dict | None = None
        self._cache_ts = 0.0
        self._bar_cache: dict[tuple[str, str, int], tuple[float, list[dict]]] = {}
        self._market_cache: dict | None = None
        self._market_cache_ts = 0.0
        self._market_lock = threading.Lock()

    def history(self, symbol: str, timeframe: str, points: int) -> list[dict]:
        symbol = normalize_crypto_symbol(symbol)
        timeframe = timeframe.strip().lower()
        key = (symbol, timeframe, points)
        cached = self._bar_cache.get(key)
        if cached and time.time() - cached[0] < 15:
            return cached[1]

        timeframes = {
            "1m": ("1Min", 60, 1, 7),
            "15m": ("15Min", 15 * 60, 1, 30),
            "1h": ("1Hour", 60 * 60, 1, 90),
            "4h": ("1Hour", 60 * 60, 4, 180),
            "1d": ("1Day", 24 * 60 * 60, 1, 365),
        }.get(timeframe.lower())
        if not timeframes:
            raise BrokerError(f"Unsupported Alpaca timeframe: {timeframe}")

        alpaca_timeframe, seconds, multiplier, minimum_days = timeframes
        query_limit = min(max(points * multiplier * 4, points), 1000)
        lookback_seconds = max(
            minimum_days * 24 * 60 * 60,
            points * multiplier * seconds * 4,
        )
        start = datetime.now(timezone.utc) - timedelta(seconds=lookback_seconds)
        bars = self.client.get_bars(symbol, alpaca_timeframe, limit=query_limit, start=start)
        candles = [
            {
                "time": int(datetime.fromisoformat(bar["t"].replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()),
                "open": float(bar["o"]),
                "high": float(bar["h"]),
                "low": float(bar["l"]),
                "close": float(bar["c"]),
                "volume": float(bar.get("v", 0)),
            }
            for bar in bars
        ]
        if timeframe.lower() == "4h":
            aggregated = []
            for candle in candles:
                bucket = candle["time"] - candle["time"] % (4 * 60 * 60)
                if not aggregated or aggregated[-1]["time"] != bucket:
                    aggregated.append({**candle, "time": bucket})
                else:
                    current = aggregated[-1]
                    current["high"] = max(current["high"], candle["high"])
                    current["low"] = min(current["low"], candle["low"])
                    current["close"] = candle["close"]
                    current["volume"] += candle["volume"]
            candles = aggregated

        candles = candles[-points:]
        self._bar_cache[key] = (time.time(), candles)
        return candles

    def market_snapshot(self, symbols: list[str]) -> dict:
        now = time.time()
        requested = {_app_symbol(symbol) for symbol in symbols}
        with self._market_lock:
            if (
                self._market_cache
                and now - self._market_cache_ts < CACHE_SECONDS
                and requested.issubset(self._market_cache["prices"])
            ):
                return self._market_cache

            try:
                latest = self.client.get_latest_market_data(symbols)
            except BrokerError as exc:
                if self._market_cache:
                    return {**self._market_cache, "market_data_error": str(exc)}
                return {"tickers": [], "prices": {}, "market_data_error": str(exc)}

            tickers = []
            prices: dict[str, float] = {}
            for symbol in symbols:
                app_symbol = _app_symbol(symbol)
                item = latest.get(app_symbol)
                if not item:
                    continue
                price = float(item["price"])
                previous = float(item.get("open") or price)
                prices[app_symbol] = price
                tickers.append({
                    "symbol": app_symbol,
                    "price": round(price, 8),
                    "previous_close": round(previous, 8),
                    "change": round(price - previous, 8),
                    "change_pct": round((price - previous) / previous * 100, 4) if previous else 0.0,
                    "high": round(float(item.get("high") or price), 8),
                    "low": round(float(item.get("low") or price), 8),
                    "volume": float(item.get("volume") or 0),
                    "source": f"Alpaca {item.get('source', 'market data')}",
                    "time": item.get("time"),
                })

            missing = sorted({
                _app_symbol(symbol)
                for symbol in symbols
            } - set(prices))
            error = f"Alpaca has no latest market data for: {', '.join(missing)}." if missing else None
            if error and self._market_cache:
                cached_tickers = {ticker["symbol"]: ticker for ticker in self._market_cache["tickers"]}
                for symbol in missing:
                    if symbol in cached_tickers:
                        tickers.append(cached_tickers[symbol])
                        prices[symbol] = self._market_cache["prices"][symbol]

            snapshot = {"tickers": tickers, "prices": prices, "market_data_error": error}
            self._market_cache = snapshot
            self._market_cache_ts = now
            return snapshot

    # ---------- raw fetch (cached) ----------
    def _fetch(self, force: bool = False) -> dict:
        with self._lock:
            if not force and self._cache and time.time() - self._cache_ts < CACHE_SECONDS:
                return self._cache
            try:
                data = {
                    "account": self.client.get_account(),
                    "positions": self.client.get_positions(),
                    "orders": self.client.get_orders(limit=25, nested=True),
                }
            except BrokerError:
                if self._cache:        # serve stale data rather than crash the websocket
                    return self._cache
                raise
            self._cache, self._cache_ts = data, time.time()
            return data

    # ---------- PaperBroker-compatible API ----------
    def snapshot(self, prices: dict[str, float]) -> dict:
        d = self._fetch()
        a = d["account"]
        positions, unrealized = [], 0.0
        brackets = self._bracket_levels(d["orders"])
        for p in d["positions"]:
            sym = _app_symbol(p["symbol"])
            px = prices.get(sym, p["current_price"])
            direction = -1 if str(p["side"]).lower() == "short" else 1
            pnl = (px - p["avg_entry_price"]) * p["qty"] * direction
            unrealized += pnl
            market_value = p["qty"] * px * direction
            pnl_pct = pnl / (p["avg_entry_price"] * p["qty"]) if p["avg_entry_price"] and p["qty"] else 0.0
            positions.append({
                "symbol": sym, "side": p["side"].upper(), "qty": round(p["qty"], 6),
                "avg_price": round(p["avg_entry_price"], 4), "price": px,
                "current_price": px, "market_value": round(market_value, 2),
                "unrealized_pl": round(pnl, 2), "unrealized_plpc": pnl_pct,
                "value": round(market_value, 2), "pnl": round(pnl, 2),
                "stop_loss": brackets.get(sym, {}).get("stop_loss"),
                "take_profit": brackets.get(sym, {}).get("take_profit"),
            })
        orders = []
        for o in d["orders"]:
            sym = _app_symbol(o["symbol"])
            price = float(o.get("filled_avg_price") or 0)
            orders.append({
                "id": o["id"], "time": o.get("submitted_at"), "symbol": sym, "side": o["side"].upper(),
                "qty": float(o.get("filled_qty") or o.get("qty") or 0), "price": price,
                "fee": 0, "realized_pnl": 0, "source": o.get("status", "alpaca"), "note": "",
                "stop_loss": self._bracket_levels([o]).get(sym, {}).get("stop_loss"),
                "take_profit": self._bracket_levels([o]).get(sym, {}).get("take_profit"),
            })
        return {
            "starting_cash": STARTING_EQUITY,
            "cash": round(a["cash"], 2),
            "equity": round(a["equity"], 2),
            "buying_power": round(a["buying_power"], 2),
            "unrealized_pnl": round(unrealized, 2),
            "realized_pnl": 0.0,                     # Alpaca has no simple realized-P&L field
            "total_pnl": round(a["equity"] - STARTING_EQUITY, 2),
            "return_pct": round((a["equity"] / STARTING_EQUITY - 1) * 100, 3),
            "fees_paid": 0.0,
            "positions": positions,
            "orders": orders,
        }

    @staticmethod
    def _bracket_levels(orders: list[dict]) -> dict[str, dict[str, float | None]]:
        levels: dict[str, dict[str, float | None]] = {}
        for order in orders:
            symbol = _app_symbol(order.get("symbol", ""))
            if not symbol:
                continue
            result = levels.setdefault(symbol, {"stop_loss": None, "take_profit": None})
            for leg in order.get("legs") or []:
                leg_type = str(leg.get("type", "")).lower()
                if leg_type == "stop" and leg.get("stop_price") is not None:
                    result["stop_loss"] = float(leg["stop_price"])
                elif leg_type == "limit" and leg.get("limit_price") is not None:
                    result["take_profit"] = float(leg["limit_price"])
            if order.get("stop_loss") and order["stop_loss"].get("stop_price") is not None:
                result["stop_loss"] = float(order["stop_loss"]["stop_price"])
            if order.get("take_profit") and order["take_profit"].get("limit_price") is not None:
                result["take_profit"] = float(order["take_profit"]["limit_price"])
        return levels

    def trade_history(self, limit: int = 100) -> list[dict]:
        orders = self.client.get_orders(limit=500, nested=True)
        events: list[dict] = []
        for order in orders:
            symbol = _app_symbol(order.get("symbol", ""))
            levels = self._bracket_levels([order]).get(symbol, {})
            order_time = order.get("filled_at") or order.get("submitted_at") or ""
            events.append((order_time, order, symbol, levels))
            for leg in order.get("legs") or []:
                leg_symbol = _app_symbol(leg.get("symbol", ""))
                events.append((leg.get("filled_at") or leg.get("submitted_at") or order_time, leg, leg_symbol, levels))

        events.sort(key=lambda event: event[0])
        open_positions: dict[str, dict[str, float]] = {}
        history: list[dict] = []
        for order_time, order, symbol, levels in events:
            if str(order.get("status", "")).lower() not in {"filled", "partially_filled"}:
                continue
            side = str(order.get("side", "")).lower()
            quantity = float(order.get("filled_qty") or 0)
            fill_price = float(order.get("filled_avg_price") or 0)
            if not symbol or side not in {"buy", "sell"} or quantity <= 0 or fill_price <= 0:
                continue
            position = open_positions.setdefault(symbol, {"qty": 0.0, "avg_price": 0.0})
            realized = 0.0
            entry_price = fill_price
            exit_price = None
            if side == "buy":
                total_qty = position["qty"] + quantity
                position["avg_price"] = (
                    (position["avg_price"] * position["qty"] + fill_price * quantity) / total_qty
                )
                position["qty"] = total_qty
            else:
                entry_price = position["avg_price"] if position["qty"] else fill_price
                realized = (fill_price - entry_price) * min(quantity, position["qty"])
                position["qty"] = max(0.0, position["qty"] - quantity)
                if not position["qty"]:
                    position["avg_price"] = 0.0
                exit_price = fill_price
            history.append({
                "id": order.get("id"),
                "time": order_time,
                "symbol": symbol,
                "side": side.upper(),
                "qty": quantity,
                "price": fill_price,
                "entry_price": entry_price,
                "exit_price": exit_price,
                "stop_loss": levels.get("stop_loss"),
                "take_profit": levels.get("take_profit"),
                "realized_pnl": round(realized, 2),
                "status": order.get("status"),
                "source": "alpaca",
            })
        return list(reversed(history[-limit:]))

    def place_order(
        self, symbol, side, qty, price, source="manual", note="", prices=None,
        stop_loss=None, take_profit=None,
    ) -> dict:
        symbol = symbol.upper()
        alpaca_symbol = normalize_crypto_symbol(symbol)
        if "/" in alpaca_symbol:
            symbol = alpaca_symbol[:-4]
            qty = round(float(qty), 6)
        try:
            o = self.client.place_market_order(
                alpaca_symbol, side, qty=qty, stop_loss=stop_loss, take_profit=take_profit,
            )
        except (BrokerError, ValueError) as e:
            raise OrderRejected(str(e))
        self._cache_ts = 0.0                       # invalidate cache so the next snapshot is fresh
        return {"id": o["id"], "time": o.get("submitted_at"), "symbol": symbol, "side": side.upper(),
                "qty": qty, "price": price, "stop_loss": stop_loss, "take_profit": take_profit,
                "fee": 0, "realized_pnl": 0,
                "source": source, "note": note, "status": o.get("status")}

    def size_ai_trade(self, symbol, side, price, confidence, prices) -> float:
        snap = self.snapshot(prices)
        pos = next((p for p in snap["positions"] if p["symbol"] == symbol.upper()), None)
        if side.upper() == "SELL":
            return pos["qty"] * min(1.0, max(0.25, confidence / 100)) if pos else 0.0
        equity = snap["equity"]
        budget = equity * MAX_AUTO_ORDER_PCT * min(1.0, max(0.0, (confidence - 50) / 50))
        held = pos["value"] if pos else 0.0
        budget = min(budget, equity * MAX_POSITION_PCT - held, snap["cash"])
        return max(0.0, budget / price)

    def reset(self) -> dict:
        """Cancels open orders and closes all positions. A full cash reset is only possible
        from the Alpaca dashboard (Paper Trading -> Reset account)."""
        self.client.close_all_positions()
        self._cache_ts = 0.0
        return {}
