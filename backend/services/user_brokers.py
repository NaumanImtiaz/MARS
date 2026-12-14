from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Any

import httpx

from security import decrypt_secret, encrypt_secret
from services.alpaca_broker import AlpacaBroker
from services.broker_client import AlpacaPaperClient, BrokerError

MODES = {"virtual", "alpaca_paper", "alpaca_live"}
_clients: dict[str, Any] = {}
_clients_lock = threading.Lock()
_config_cache: dict[str, tuple[float, dict[str, Any] | None]] = {}
_CONFIG_CACHE_SECONDS = 5
_virtual_snapshot_cache: dict[str, tuple[float, dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]] = {}
_VIRTUAL_SNAPSHOT_CACHE_SECONDS = 2


def _supabase_config() -> tuple[str, str]:
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url:
        raise RuntimeError("SUPABASE_URL is required for broker configuration.")
    if not service_key:
        raise RuntimeError(
            "SUPABASE_SERVICE_ROLE_KEY is required for server-side broker configuration access; "
            "SUPABASE_ANON_KEY cannot be used for this operation."
        )
    return url, service_key


def _headers(service_key: str, prefer: str | None = None) -> dict[str, str]:
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    return headers


def _request_error(response: httpx.Response) -> RuntimeError:
    try:
        payload = response.json()
        details = payload.get("message") or payload.get("details") or response.text
    except ValueError:
        details = response.text
    return RuntimeError(f"Unable to access broker configuration ({response.status_code}): {details}")


def _get_config_row(user_id: str, force: bool = False) -> dict[str, Any] | None:
    cached = _config_cache.get(user_id)
    if not force and cached and time.time() - cached[0] < _CONFIG_CACHE_SECONDS:
        return cached[1]
    url, service_key = _supabase_config()
    try:
        with httpx.Client(timeout=10.0) as client:
            response = client.get(
                f"{url}/rest/v1/user_broker_configs",
                params={"user_id": f"eq.{user_id}", "select": "mode,encrypted_api_key,encrypted_api_secret"},
                headers=_headers(service_key),
            )
    except httpx.HTTPError as exc:
        raise RuntimeError("Unable to reach Supabase broker configuration storage.") from exc
    if not response.is_success:
        raise _request_error(response)
    rows = response.json()
    row = rows[0] if rows else None
    _config_cache[user_id] = (time.time(), row)
    return row


def get_broker_config(user_id: str) -> dict[str, Any]:
    row = _get_config_row(user_id)
    mode = row.get("mode", "virtual") if row else "virtual"
    if mode not in MODES:
        raise RuntimeError(f"Unsupported saved broker mode: {mode}")
    return {
        "mode": mode,
        "has_saved_credentials": bool(row and row.get("encrypted_api_key") and row.get("encrypted_api_secret")),
    }


def _rest_get(
    table: str,
    user_id: str,
    select: str,
    order: str | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    url, service_key = _supabase_config()
    params = {"user_id": f"eq.{user_id}", "select": select}
    if order:
        params["order"] = order
    if limit is not None:
        params["limit"] = limit
    try:
        with httpx.Client(timeout=10.0) as client:
            response = client.get(
                f"{url}/rest/v1/{table}",
                params=params,
                headers=_headers(service_key),
            )
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Unable to reach Supabase {table}.") from exc
    if not response.is_success:
        raise _request_error(response)
    return response.json()


def get_virtual_snapshot(user_id: str, prices: dict[str, float]) -> dict[str, Any]:
    cached = _virtual_snapshot_cache.get(user_id)
    if cached and time.time() - cached[0] < _VIRTUAL_SNAPSHOT_CACHE_SECONDS:
        account, raw_positions, raw_orders = cached[1], cached[2], cached[3]
    else:
        accounts = _rest_get("virtual_accounts", user_id, "balance,realized_pnl", limit=1)
        if not accounts:
            raise RuntimeError("Virtual account not found; apply the Supabase schema and ensure the signup trigger ran.")
        account = accounts[0]
        raw_positions = _rest_get(
            "virtual_positions",
            user_id,
            "symbol,quantity,average_entry_price,stop_loss,take_profit,realized_pnl",
        )
        raw_orders = _rest_get(
            "virtual_orders",
            user_id,
            "id,symbol,side,quantity,price,stop_loss,take_profit,exit_price,realized_pnl,created_at",
            "created_at.desc",
            limit=25,
        )
        _virtual_snapshot_cache[user_id] = (time.time(), account, raw_positions, raw_orders)
    positions = []
    unrealized = 0.0
    invested = 0.0
    for position in raw_positions:
        quantity = float(position["quantity"])
        if quantity <= 0:
            continue
        symbol = position["symbol"]
        average_price = float(position["average_entry_price"])
        price = float(prices.get(symbol, average_price))
        value = quantity * price
        pnl = (price - average_price) * quantity
        invested += value
        unrealized += pnl
        positions.append({
            "symbol": symbol,
            "side": "LONG",
            "qty": quantity,
            "avg_price": average_price,
            "price": price,
            "value": round(value, 2),
            "pnl": round(pnl, 2),
            "stop_loss": float(position["stop_loss"]) if position.get("stop_loss") is not None else None,
            "take_profit": float(position["take_profit"]) if position.get("take_profit") is not None else None,
            "realized_pnl": float(position.get("realized_pnl") or 0),
        })
    balance = float(account["balance"])
    starting_cash = 100000.0
    equity = balance + invested
    orders = [{
        "id": order["id"],
        "time": order["created_at"],
        "symbol": order["symbol"],
        "side": order["side"].upper(),
        "qty": float(order["quantity"]),
        "price": float(order["price"]),
        "stop_loss": float(order["stop_loss"]) if order.get("stop_loss") is not None else None,
        "take_profit": float(order["take_profit"]) if order.get("take_profit") is not None else None,
        "exit_price": float(order["exit_price"]) if order.get("exit_price") is not None else None,
        "realized_pnl": float(order.get("realized_pnl") or 0),
        "source": "virtual",
    } for order in raw_orders]
    realized = float(account.get("realized_pnl") or 0)
    return {
        "starting_cash": starting_cash,
        "cash": round(balance, 2),
        "buying_power": round(balance, 2),
        "equity": round(equity, 2),
        "unrealized_pnl": round(unrealized, 2),
        "realized_pnl": round(realized, 2),
        "total_pnl": round(realized + unrealized, 2),
        "return_pct": round((equity / starting_cash - 1) * 100, 3),
        "fees_paid": 0.0,
        "positions": positions,
        "orders": orders[:25],
    }


def execute_virtual_order(
    user_id: str,
    access_token: str,
    symbol: str,
    side: str,
    quantity: float,
    price: float,
    stop_loss: float | None = None,
    take_profit: float | None = None,
) -> dict[str, Any]:
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    anon_key = os.getenv("SUPABASE_ANON_KEY")
    if not url or not anon_key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_ANON_KEY are required for virtual order execution.")
    headers = {
        "apikey": anon_key,
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    payload = {
        "p_symbol": symbol,
        "p_side": side.lower(),
        "p_quantity": quantity,
        "p_price": price,
        "p_stop_loss": stop_loss,
        "p_take_profit": take_profit,
    }
    try:
        with httpx.Client(timeout=10.0) as client:
            response = client.post(f"{url}/rest/v1/rpc/execute_virtual_order", headers=headers, json=payload)
    except httpx.HTTPError as exc:
        raise RuntimeError("Unable to reach Supabase virtual order execution.") from exc
    if not response.is_success:
        raise ValueError(f"Virtual order rejected: {response.text}")
    _virtual_snapshot_cache.pop(user_id, None)
    result = response.json()
    if isinstance(result, list) and result:
        result = result[0]
    if isinstance(result, dict) and "execute_virtual_order" in result:
        result = result["execute_virtual_order"]
    if not isinstance(result, dict) or not isinstance(result.get("order"), dict):
        raise RuntimeError("Supabase returned an invalid virtual order response.")
    raw = result["order"]
    order = {
        "id": raw.get("id"),
        "time": raw.get("created_at"),
        "symbol": raw.get("symbol"),
        "side": str(raw.get("side", side)).upper(),
        "qty": float(raw.get("quantity", quantity)),
        "price": float(raw.get("price", price)),
        "stop_loss": float(raw["stop_loss"]) if raw.get("stop_loss") is not None else None,
        "take_profit": float(raw["take_profit"]) if raw.get("take_profit") is not None else None,
        "exit_price": float(raw["exit_price"]) if raw.get("exit_price") is not None else None,
        "realized_pnl": float(raw.get("realized_pnl") or 0),
        "source": "virtual",
    }
    return order


def reset_virtual_account(access_token: str) -> None:
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    anon_key = os.getenv("SUPABASE_ANON_KEY")
    if not url or not anon_key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_ANON_KEY are required for virtual account reset.")
    headers = {
        "apikey": anon_key,
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    try:
        with httpx.Client(timeout=10.0) as client:
            response = client.post(
                f"{url}/rest/v1/rpc/reset_virtual_account",
                headers=headers,
                json={},
            )
    except httpx.HTTPError as exc:
        raise RuntimeError("Unable to reach Supabase virtual account reset.") from exc
    if not response.is_success:
        raise RuntimeError(f"Unable to reset virtual account: {response.text}")
    _virtual_snapshot_cache.clear()


def get_virtual_trade_history(user_id: str, limit: int = 100) -> list[dict[str, Any]]:
    orders = _rest_get(
        "virtual_orders",
        user_id,
        "id,symbol,side,quantity,price,stop_loss,take_profit,exit_price,realized_pnl,created_at",
        "created_at.desc",
        limit=limit,
    )
    history = []
    for order in orders:
        side = str(order["side"]).upper()
        price = float(order["price"])
        quantity = float(order["quantity"])
        realized = float(order.get("realized_pnl") or 0)
        exit_price = float(order["exit_price"]) if order.get("exit_price") is not None else None
        history.append({
            "id": order["id"],
            "time": order["created_at"],
            "symbol": order["symbol"],
            "side": side,
            "qty": quantity,
            "price": price,
            "entry_price": price if side == "BUY" else (exit_price - realized / quantity if quantity else None),
            "exit_price": exit_price,
            "stop_loss": float(order["stop_loss"]) if order.get("stop_loss") is not None else None,
            "take_profit": float(order["take_profit"]) if order.get("take_profit") is not None else None,
            "realized_pnl": realized,
            "status": "filled",
            "source": "virtual",
        })
    return history


def save_broker_config(
    user_id: str,
    mode: str,
    api_key: str | None = None,
    api_secret: str | None = None,
) -> dict[str, Any]:
    if mode not in MODES:
        raise ValueError("mode must be virtual, alpaca_paper, or alpaca_live")

    existing = _get_config_row(user_id, force=True)
    encrypted_key = existing.get("encrypted_api_key") if existing else None
    encrypted_secret = existing.get("encrypted_api_secret") if existing else None

    if api_key:
        encrypted_key = encrypt_secret(api_key)
    if api_secret:
        encrypted_secret = encrypt_secret(api_secret)

    if mode in {"alpaca_paper", "alpaca_live"}:
        if not encrypted_key or not encrypted_secret:
            raise ValueError("Alpaca API Key and Secret Key are required for Alpaca modes.")
        key_value = decrypt_secret(encrypted_key)
        secret_value = decrypt_secret(encrypted_secret)
        client = AlpacaPaperClient(
            api_key=key_value,
            api_secret=secret_value,
            mode=mode,
        )
        try:
            client.authenticate()
        except BrokerError as exc:
            raise ValueError(f"Alpaca credentials could not be verified for {mode}: {exc}") from exc
        finally:
            client.close()

    url, service_key = _supabase_config()
    payload = {
        "user_id": user_id,
        "mode": mode,
        "encrypted_api_key": encrypted_key,
        "encrypted_api_secret": encrypted_secret,
    }
    try:
        with httpx.Client(timeout=10.0) as client:
            response = client.post(
                f"{url}/rest/v1/user_broker_configs",
                params={"on_conflict": "user_id"},
                headers=_headers(service_key, "resolution=merge-duplicates,return=minimal"),
                json=payload,
            )
    except httpx.HTTPError as exc:
        raise RuntimeError("Unable to save broker configuration to Supabase.") from exc
    if not response.is_success:
        raise _request_error(response)

    with _clients_lock:
        previous = _clients.pop(user_id, None)
        if previous and isinstance(previous[1], AlpacaBroker):
            previous[1].client.close()
    _config_cache.pop(user_id, None)
    return {
        "mode": mode,
        "has_saved_credentials": bool(encrypted_key and encrypted_secret),
    }


def get_broker_for_user(user_id: str) -> Any:
    config = _get_config_row(user_id)
    mode = config.get("mode", "virtual") if config else "virtual"
    if mode not in MODES:
        raise RuntimeError(f"Unsupported saved broker mode: {mode}")

    with _clients_lock:
        cached = _clients.get(user_id)
        if cached and cached[0] == mode:
            return cached[1]

    if mode == "virtual":
        raise RuntimeError("Virtual trading is managed through the authenticated Supabase account.")

    encrypted_key = config.get("encrypted_api_key")
    encrypted_secret = config.get("encrypted_api_secret")
    if not encrypted_key or not encrypted_secret:
        raise RuntimeError("Alpaca mode is selected but saved API credentials are missing.")
    broker = AlpacaBroker(
        client=AlpacaPaperClient(
            api_key=decrypt_secret(encrypted_key),
            api_secret=decrypt_secret(encrypted_secret),
            mode=mode,
        )
    )

    with _clients_lock:
        _clients[user_id] = (mode, broker)
    return broker
