"""Minimal Alpaca trading client (httpx + python-dotenv).

.env file:
    ALPACA_API_KEY=your_paper_key_id
    ALPACA_API_SECRET=your_paper_secret
    # These environment variables are for the standalone paper-only CLI below.

Usage:
    from broker_client import AlpacaPaperClient
    with AlpacaPaperClient() as broker:
        print(broker.get_account())
        broker.place_market_order("AAPL", "buy", qty=1)
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv()

PAPER_BASE_URL = "https://paper-api.alpaca.markets"
LIVE_BASE_URL = "https://api.alpaca.markets"
DATA_BASE_URL = "https://data.alpaca.markets"
CRYPTO_ASSETS = {
    "ADA", "AVAX", "BCH", "BTC", "DOGE", "DOT", "ETH", "LINK", "LTC", "SOL", "UNI", "XRP",
}


def normalize_crypto_symbol(symbol: str) -> str:
    value = symbol.strip().upper().replace(" ", "")
    if "/" in value:
        base, quote = value.split("/", 1)
        if base in CRYPTO_ASSETS and quote == "USD":
            return f"{base}/USD"
    if value.endswith("USD") and value[:-3] in CRYPTO_ASSETS:
        return f"{value[:-3]}/USD"
    if value in CRYPTO_ASSETS:
        return f"{value}/USD"
    return value


def _app_symbol(symbol: str) -> str:
    normalized = normalize_crypto_symbol(symbol)
    return normalized[:-4] if normalized.endswith("/USD") else normalized


class BrokerError(RuntimeError):
    """Raised for auth problems, rejected orders or API errors."""


class AlpacaPaperClient:
    def __init__(
        self,
        api_key: str | None = None,
        api_secret: str | None = None,
        base_url: str | None = None,
        mode: str = "alpaca_paper",
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,  # lets tests inject a mock
    ):
        self.api_key = api_key
        self.api_secret = api_secret
        if not self.api_key or not self.api_secret:
            raise BrokerError("Explicit API key and secret are required for the selected Alpaca mode.")

        if mode not in ("alpaca_paper", "alpaca_live"):
            raise BrokerError("mode must be alpaca_paper or alpaca_live")
        expected_base_url = PAPER_BASE_URL if mode == "alpaca_paper" else LIVE_BASE_URL
        self.base_url = expected_base_url
        if base_url is not None and base_url.rstrip("/") != expected_base_url:
            raise BrokerError(f"Refusing to use {mode} credentials with a different Alpaca endpoint.")
        self.mode = mode

        self._http = httpx.Client(
            base_url=self.base_url,
            headers={
                "APCA-API-KEY-ID": self.api_key,
                "APCA-API-SECRET-KEY": self.api_secret,
                "accept": "application/json",
            },
            timeout=timeout,
            transport=transport,
        )
        self._data_http = httpx.Client(
            base_url=DATA_BASE_URL,
            headers={
                "APCA-API-KEY-ID": self.api_key,
                "APCA-API-SECRET-KEY": self.api_secret,
                "accept": "application/json",
            },
            timeout=timeout,
            transport=transport,
        )

    # ---------- plumbing ----------
    def close(self) -> None:
        self._http.close()
        self._data_http.close()

    def __enter__(self) -> "AlpacaPaperClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _request(self, method: str, path: str, **kwargs) -> Any:
        try:
            resp = self._http.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise BrokerError(f"Network error talking to Alpaca: {exc}") from exc

        if resp.status_code in (401, 403):
            raise BrokerError("Alpaca authentication failed: check the API key and secret for the selected mode.")
        if resp.status_code >= 400:
            try:
                msg = resp.json().get("message", resp.text)
            except ValueError:
                msg = resp.text
            raise BrokerError(f"Alpaca error {resp.status_code}: {msg}")
        return resp.json()

    def get_bars(
        self,
        symbol: str,
        timeframe: str,
        limit: int = 100,
        start: datetime | None = None,
    ) -> list[dict[str, Any]]:
        symbol = normalize_crypto_symbol(symbol)
        params: dict[str, Any] = {"timeframe": timeframe, "limit": limit, "sort": "desc"}
        if start is not None:
            params["start"] = start.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        if "/" in symbol:
            params["symbols"] = symbol
            response = self._data_request("GET", "/v1beta3/crypto/us/bars", params=params)
            bars = response.get("bars", {}).get(symbol, [])
        else:
            params["feed"] = "iex"
            response = self._data_request("GET", f"/v2/stocks/{symbol}/bars", params=params)
            bars = response.get("bars", [])
        return list(reversed(bars))

    def get_latest_market_data(self, symbols: list[str]) -> dict[str, dict[str, Any]]:
        normalized = {_app_symbol(symbol): normalize_crypto_symbol(symbol) for symbol in symbols}
        crypto = {app: alpaca for app, alpaca in normalized.items() if "/" in alpaca}
        stocks = {app: alpaca for app, alpaca in normalized.items() if "/" not in alpaca}
        result: dict[str, dict[str, Any]] = {}
        errors: list[BrokerError] = []

        for app_symbols, crypto_market in ((stocks, False), (crypto, True)):
            if not app_symbols:
                continue
            alpaca_symbols = list(app_symbols.values())
            params = {"symbols": ",".join(alpaca_symbols)}
            bars_path = (
                "/v1beta3/crypto/us/latest/bars"
                if crypto_market
                else "/v2/stocks/bars/latest"
            )
            trades_path = (
                "/v1beta3/crypto/us/latest/trades"
                if crypto_market
                else "/v2/stocks/trades/latest"
            )
            if not crypto_market:
                params["feed"] = "iex"
            group: dict[str, dict[str, Any]] = {}
            last_error: BrokerError | None = None

            try:
                response = self._data_request("GET", bars_path, params=params)
                bars = response.get("bars", {})
                for app_symbol, alpaca_symbol in app_symbols.items():
                    bar = bars.get(alpaca_symbol)
                    if bar and float(bar.get("c") or 0) > 0:
                        group[app_symbol] = {
                            "price": float(bar["c"]),
                            "open": float(bar.get("o") or bar["c"]),
                            "high": float(bar.get("h") or bar["c"]),
                            "low": float(bar.get("l") or bar["c"]),
                            "volume": float(bar.get("v") or 0),
                            "time": bar.get("t"),
                            "source": "bar",
                        }
            except BrokerError as exc:
                last_error = exc

            try:
                response = self._data_request("GET", trades_path, params=params)
                trades = response.get("trades", {})
                for app_symbol, alpaca_symbol in app_symbols.items():
                    trade = trades.get(alpaca_symbol)
                    if trade and float(trade.get("p") or 0) > 0:
                        item = group.setdefault(app_symbol, {})
                        item.update({
                            "price": float(trade["p"]),
                            "time": trade.get("t") or item.get("time"),
                            "source": "trade",
                        })
            except BrokerError as exc:
                last_error = exc

            if not group and last_error is not None:
                errors.append(last_error)
            result.update(group)

        if not result and errors:
            raise errors[-1]
        return result

    def _data_request(self, method: str, path: str, **kwargs) -> Any:
        try:
            response = self._data_http.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise BrokerError(f"Network error talking to Alpaca Market Data: {exc}") from exc
        if response.status_code in (401, 403):
            raise BrokerError("Alpaca Market Data authentication failed: check the API key and market-data permissions.")
        if response.status_code >= 400:
            try:
                details = response.json().get("message", response.text)
            except ValueError:
                details = response.text
            raise BrokerError(f"Alpaca Market Data error {response.status_code}: {details}")
        return response.json()

    # ---------- auth / account ----------
    def authenticate(self) -> bool:
        """Verify the credentials by calling /v2/account. Returns True or raises BrokerError."""
        self._request("GET", "/v2/account")
        return True

    def get_account(self) -> dict[str, Any]:
        """Cash, equity and buying power as floats (Alpaca returns them as strings)."""
        a = self._request("GET", "/v2/account")
        return {
            "status": a.get("status"),
            "cash": float(a["cash"]),
            "equity": float(a["equity"]),
            "buying_power": float(a["buying_power"]),
            "portfolio_value": float(a.get("portfolio_value", a["equity"])),
            "currency": a.get("currency", "USD"),
        }

    # ---------- positions ----------
    def get_positions(self) -> list[dict[str, Any]]:
        out = []
        for p in self._request("GET", "/v2/positions"):
            out.append({
                "symbol": p["symbol"],
                "side": p.get("side", "long"),
                "qty": float(p["qty"]),
                "avg_entry_price": float(p["avg_entry_price"]),
                "current_price": float(p["current_price"]),
                "market_value": float(p["market_value"]),
                "unrealized_pl": float(p["unrealized_pl"]),
                "unrealized_plpc": float(p["unrealized_plpc"]),
            })
        return out

    # ---------- orders ----------
    def place_market_order(
        self,
        symbol: str,
        side: str,
        qty: float | None = None,
        notional: float | None = None,
        time_in_force: str | None = None,
        stop_loss: float | None = None,
        take_profit: float | None = None,
    ) -> dict[str, Any]:
        """Place a market order. Give either qty (shares/coins) or notional (dollars).

        Crypto symbols look like "BTC/USD" and require time_in_force="gtc" (set automatically).
        """
        side = side.lower()
        if side not in ("buy", "sell"):
            raise ValueError("side must be 'buy' or 'sell'")
        if (qty is None) == (notional is None):
            raise ValueError("provide exactly one of qty or notional")
        if (qty if qty is not None else notional) <= 0:
            raise ValueError("order size must be greater than 0")
        if (stop_loss is not None or take_profit is not None) and side != "buy":
            raise ValueError("Alpaca bracket orders with stop loss or take profit must be submitted as a buy.")
        if (stop_loss is not None or take_profit is not None) and "/" in symbol:
            raise ValueError("Alpaca bracket orders are not supported for crypto symbols.")

        symbol = symbol.upper()
        payload: dict[str, Any] = {
            "symbol": symbol,
            "side": side,
            "type": "market",
            "time_in_force": time_in_force or ("gtc" if "/" in symbol else "day"),
        }
        if qty is not None:
            payload["qty"] = str(qty)
        else:
            payload["notional"] = str(notional)
        if stop_loss is not None or take_profit is not None:
            payload["order_class"] = "bracket" if stop_loss is not None and take_profit is not None else "oto"
            if take_profit is not None:
                payload["take_profit"] = {"limit_price": str(take_profit)}
            if stop_loss is not None:
                payload["stop_loss"] = {"stop_price": str(stop_loss)}

        return self._request("POST", "/v2/orders", json=payload)

    def get_orders(self, status: str = "all", limit: int = 25, nested: bool = False) -> list[dict[str, Any]]:
        """Recent orders, newest first."""
        return self._request("GET", "/v2/orders", params={
            "status": status,
            "limit": min(limit, 500),
            "direction": "desc",
            "nested": str(nested).lower(),
        })

    def close_all_positions(self) -> Any:
        """Cancel open orders and liquidate every position (paper account only)."""
        self._request("DELETE", "/v2/orders")
        return self._request("DELETE", "/v2/positions")

    def buy(self, symbol: str, qty: float | None = None, notional: float | None = None) -> dict[str, Any]:
        return self.place_market_order(symbol, "buy", qty=qty, notional=notional)

    def sell(self, symbol: str, qty: float | None = None, notional: float | None = None) -> dict[str, Any]:
        return self.place_market_order(symbol, "sell", qty=qty, notional=notional)


if __name__ == "__main__":
    load_dotenv()
    with AlpacaPaperClient(
        api_key=os.getenv("ALPACA_API_KEY"),
        api_secret=os.getenv("ALPACA_API_SECRET"),
        mode="alpaca_paper",
    ) as broker:
        broker.authenticate()
        print("Account:", broker.get_account())
        print("Positions:", broker.get_positions())
