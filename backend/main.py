import asyncio
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

load_dotenv()

from dependencies.auth import get_current_user, validate_supabase_token
from services.agent_debate import MultiAgentDebateEngine
from services.broker_client import BrokerError
from services.live_feed import LiveFeed
from services.market_feed import MarketFeed, normalize_market_symbol
from services.news_feed import NewsFeedService
from services.paper_broker import OrderRejected
from services.user_brokers import (
    execute_virtual_order,
    get_broker_config,
    get_broker_for_user,
    reset_virtual_account,
    get_virtual_snapshot,
    get_virtual_trade_history,
    save_broker_config,
)

live = LiveFeed()
sim = MarketFeed()               # random-walk fallback if there is no internet
news_feed = NewsFeedService()
debate_engine = MultiAgentDebateEngine()

_news_cache = {"ts": 0.0, "items": []}
MARKET_SYMBOLS = ["AAPL", "TSLA", "BTC"]


@asynccontextmanager
async def lifespan(_: FastAPI):
    await live.start()
    yield
    await live.stop()


app = FastAPI(title="TREX Trading Terminal", version="2.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173",
                   "http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)


# ---------------- models ----------------
class NewsRequest(BaseModel):
    headline: str
    symbols: list[str] | None = None


class DebateRequest(BaseModel):
    headline: str
    symbols: list[str] | None = None
    market_context: dict | None = None


class OrderRequest(BaseModel):
    symbol: str
    side: str
    qty: float = Field(gt=0, allow_inf_nan=False)
    stop_loss: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    take_profit: float | None = Field(default=None, gt=0, allow_inf_nan=False)


class SignalTradeRequest(BaseModel):
    symbol: str
    direction: str           # BUY / SELL / HOLD
    confidence: float        # 0-100
    note: str = ""


class BrokerConfigRequest(BaseModel):
    mode: str = Field(pattern="^(virtual|alpaca_paper|alpaca_live)$")
    api_key: str | None = None
    api_secret: str | None = None


# ---------------- helpers ----------------
def current_prices() -> dict[str, float]:
    if live.has_data():
        return live.prices()
    return {s: m["price"] for s, m in sim.symbols.items()}


async def user_broker_or_503(user_id: str):
    try:
        return await asyncio.to_thread(get_broker_for_user, user_id)
    except (BrokerError, RuntimeError, ValueError) as exc:
        raise HTTPException(503, f"Broker unavailable: {exc}") from exc


async def broker_call(method, *args):
    try:
        return await asyncio.to_thread(method, *args)
    except BrokerError as exc:
        raise HTTPException(502, f"Broker request failed: {exc}") from exc


async def latest_headline() -> dict | None:
    """Real RSS headline, refreshed every 5 minutes (blocking I/O runs in a thread)."""
    if time.time() - _news_cache["ts"] > 300:
        try:
            _news_cache["items"] = await asyncio.to_thread(
                news_feed.fetch_market_headlines, ["AAPL", "TSLA", "BTC"], 6)
        except Exception:
            pass
        _news_cache["ts"] = time.time()
    return _news_cache["items"][0] if _news_cache["items"] else None


async def build_snapshot(user_id: str) -> dict:
    config = await asyncio.to_thread(get_broker_config, user_id)
    user_broker = None if config["mode"] == "virtual" else await user_broker_or_503(user_id)
    now = datetime.now(timezone.utc).isoformat()
    if user_broker is not None:
        market = await asyncio.to_thread(user_broker.market_snapshot, MARKET_SYMBOLS)
        account = await broker_call(user_broker.snapshot, market["prices"])
        return {
            "type": "snapshot",
            "timestamp": now,
            "source": f"ALPACA {config['mode']}",
            "mode": config["mode"],
            "tickers": market["tickers"],
            "market_data_error": market.get("market_data_error"),
            "messages": [],
            "news_event": None,
            "ai_predictions": [],
            "account": account,
        }

    if not live.has_data():
        snap = sim.generate_snapshot()
        snap["source"] = "SIMULATED (offline fallback)"
        snap["account"] = await (
            asyncio.to_thread(get_virtual_snapshot, user_id, current_prices())
            if user_broker is None
            else broker_call(user_broker.snapshot, current_prices())
        )
        return snap

    tickers = live.tickers()
    headline = await latest_headline()
    news_event, predictions = None, []
    if headline:
        sig = sim.analyze_news_headline(headline["headline"])   # keyword scorer, not a trained model
        news_event = {**headline, "bias": sig["bias"], "impact_score": abs(sig["expected_move_pct"]) / 3.5,
                      "symbols": ["AAPL", "TSLA", "BTC"]}
        for t in tickers:
            predictions.append({"symbol": t["symbol"], "direction": sig["direction"],
                                "confidence": sig["confidence"], "expected_move_pct": sig["expected_move_pct"],
                                "rationale": sig["rationale"], "price": t["price"]})
    return {
        "type": "snapshot", "timestamp": now, "source": "LIVE",
        "tickers": tickers, "messages": [], "news_event": news_event, "ai_predictions": predictions,
        "account": await (
            asyncio.to_thread(get_virtual_snapshot, user_id, live.prices())
            if user_broker is None
            else broker_call(user_broker.snapshot, live.prices())
        ),
    }


# ---------------- REST ----------------
@app.get("/health")
async def health_check():
    return {"status": "ok", "service": "TREX backend", "live_data": live.has_data()}


@app.post("/api/news/analyze")
async def analyze_custom_news(payload: NewsRequest):
    if not payload.headline.strip():
        raise HTTPException(400, "Headline text is required")
    return sim.analyze_news_headline(payload.headline, payload.symbols)


@app.get("/api/news/live")
async def get_live_news(symbols: str | None = None):
    syms = [s.strip().upper() for s in (symbols.split(",") if symbols else []) if s.strip()]
    items = await asyncio.to_thread(news_feed.fetch_market_headlines, syms or ["AAPL", "TSLA", "BTC"], 6)
    return {"items": items}


@app.get("/api/history")
async def get_history(
    symbol: str = "AAPL",
    timeframe: str = "1h",
    points: int = 60,
    view: str = Query("bars", pattern="^(bars|trades)$"),
    limit: int = 100,
    user: dict = Depends(get_current_user),
):
    user_id = user["id"]
    if view == "trades":
        limit = max(1, min(limit, 500))
        config = await asyncio.to_thread(get_broker_config, user_id)
        if config["mode"] == "virtual":
            trades = await asyncio.to_thread(get_virtual_trade_history, user_id, limit)
        else:
            user_broker = await user_broker_or_503(user_id)
            trades = await broker_call(user_broker.trade_history, limit)
        return {"view": "trades", "mode": config["mode"], "trades": trades}

    symbol, timeframe = normalize_market_symbol(symbol), timeframe.strip().lower()
    points = max(10, min(points, 300))
    broker_config = await asyncio.to_thread(get_broker_config, user_id)
    mode = broker_config["mode"]
    if mode in {"alpaca_paper", "alpaca_live"}:
        if not broker_config["has_saved_credentials"]:
            raise HTTPException(503, "Alpaca mode is selected but saved API credentials are missing.")
        try:
            user_broker = await user_broker_or_503(user_id)
            candles = await asyncio.to_thread(user_broker.history, symbol, timeframe, points)
        except (BrokerError, HTTPException, RuntimeError, ValueError) as exc:
            raise HTTPException(502, f"Unable to load Alpaca market bars: {exc}") from exc
        if not candles:
            raise HTTPException(
                502,
                f"No Alpaca market bars are currently available for {symbol} ({timeframe}); no simulated data was substituted.",
            )
        return {"symbol": symbol, "timeframe": timeframe, "source": "alpaca", "candles": candles}

    candles = await live.history(symbol, timeframe, points)
    source = "live" if candles else "simulated"
    if not candles:
        candles, source = sim.generate_history(symbol, timeframe, points), "simulated"
    return {"symbol": symbol, "timeframe": timeframe, "source": source, "candles": candles}


@app.get("/api/market/snapshot")
async def get_market_snapshot(user: dict = Depends(get_current_user)):
    return await build_snapshot(user["id"])


@app.post("/api/ai/debate")
async def run_debate(payload: DebateRequest):
    headline = payload.headline or "Market rotation remains in focus"
    ctx = payload.market_context or {}
    context = {**ctx, "headline": headline, "symbols": payload.symbols or ["AAPL", "TSLA", "BTC"],
               "sentiment": ctx.get("sentiment", 0.25), "bias": ctx.get("bias", "neutral")}
    return await asyncio.to_thread(debate_engine.synthesize, context, headline)


# ---------------- paper trading ----------------
@app.get("/api/broker/config")
async def read_broker_config(user: dict = Depends(get_current_user)):
    try:
        return await asyncio.to_thread(get_broker_config, user["id"])
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


@app.post("/api/broker/config")
async def write_broker_config(req: BrokerConfigRequest, user: dict = Depends(get_current_user)):
    try:
        return await asyncio.to_thread(
            save_broker_config,
            user["id"],
            req.mode,
            req.api_key,
            req.api_secret,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


@app.get("/api/account")
async def get_account(user: dict = Depends(get_current_user)):
    config = await asyncio.to_thread(get_broker_config, user["id"])
    if config["mode"] == "virtual":
        return await asyncio.to_thread(get_virtual_snapshot, user["id"], current_prices())
    user_broker = await user_broker_or_503(user["id"])
    market = await asyncio.to_thread(user_broker.market_snapshot, MARKET_SYMBOLS)
    account = await broker_call(user_broker.snapshot, market["prices"])
    account["market_data_error"] = market.get("market_data_error")
    return account


@app.post("/api/order")
async def place_order(req: OrderRequest, user: dict = Depends(get_current_user)):
    symbol = normalize_market_symbol(req.symbol)
    side = req.side.upper()
    if side not in {"BUY", "SELL"}:
        raise HTTPException(400, "side must be BUY or SELL")
    if req.qty <= 0:
        raise HTTPException(400, "quantity must be greater than 0")

    config = await asyncio.to_thread(get_broker_config, user["id"])
    user_broker = None
    if config["mode"] == "virtual":
        prices = current_prices()
    else:
        user_broker = await user_broker_or_503(user["id"])
        market = await asyncio.to_thread(user_broker.market_snapshot, [symbol])
        prices = market["prices"]
        if market.get("market_data_error") and symbol not in prices:
            raise HTTPException(503, market["market_data_error"])
    price = prices.get(symbol, 0)
    if not price or price <= 0:
        raise HTTPException(503 if user_broker else 400, f"No live price available for {symbol}.")

    if (req.stop_loss is not None or req.take_profit is not None) and side != "BUY":
        raise HTTPException(400, "Stop Loss and Take Profit brackets are supported on buy orders only.")
    if req.stop_loss is not None and (req.stop_loss <= 0 or req.stop_loss >= price):
        raise HTTPException(400, "Stop Loss must be positive and below the current price.")
    if req.take_profit is not None and (req.take_profit <= price):
        raise HTTPException(400, "Take Profit must be above the current price.")

    if config["mode"] == "virtual":
        try:
            order = await asyncio.to_thread(
                execute_virtual_order,
                user["id"],
                user["_access_token"],
                symbol,
                side,
                req.qty,
                price,
                req.stop_loss,
                req.take_profit,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from exc
        account = await asyncio.to_thread(get_virtual_snapshot, user["id"], prices)
        return {"order": order, "account": account}

    try:
        order = await broker_call(
            user_broker.place_order, symbol, side, req.qty, price, "manual", "",
            prices, req.stop_loss, req.take_profit,
        )
    except OrderRejected as e:
        raise HTTPException(400, str(e))
    return {"order": order, "account": await broker_call(user_broker.snapshot, prices)}


@app.post("/api/order/signal")
async def place_signal_order(req: SignalTradeRequest, user: dict = Depends(get_current_user)):
    """Executes an AI signal through the risk manager (sizing + exposure caps)."""
    sym, side = normalize_market_symbol(req.symbol), req.direction.upper()
    if side == "HOLD":
        return {"executed": False, "reason": "Signal is HOLD, no trade."}
    config = await asyncio.to_thread(get_broker_config, user["id"])
    if config["mode"] == "virtual":
        prices = current_prices()
        px = prices.get(sym, 0)
        account = await asyncio.to_thread(get_virtual_snapshot, user["id"], prices)
        position = next((item for item in account["positions"] if item["symbol"] == sym), None)
        if side == "SELL":
            qty = position["qty"] * min(1.0, max(0.25, req.confidence / 100)) if position else 0.0
        else:
            held_value = position["value"] if position else 0.0
            budget = account["equity"] * 0.10 * min(1.0, max(0.0, (req.confidence - 50) / 50))
            budget = min(budget, account["equity"] * 0.40 - held_value, account["cash"])
            qty = max(0.0, budget / px) if px > 0 else 0.0
        if qty * px < 10:
            return {"executed": False, "reason": "Risk manager vetoed: position limits, low confidence or no cash/holdings."}
        if sym != "BTC":
            qty = float(int(qty))
            if qty < 1:
                return {"executed": False, "reason": "Risk manager vetoed: size below 1 share."}
        try:
            order = await asyncio.to_thread(
                execute_virtual_order, user["id"], user["_access_token"], sym, side,
                qty, px, None, None,
            )
        except ValueError as exc:
            return {"executed": False, "reason": str(exc)}
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from exc
        return {
            "executed": True,
            "order": {**order, "source": "AI signal", "note": req.note},
            "account": await asyncio.to_thread(get_virtual_snapshot, user["id"], prices),
        }

    user_broker = await user_broker_or_503(user["id"])
    market = await asyncio.to_thread(user_broker.market_snapshot, [sym])
    prices = market["prices"]
    px = prices.get(sym, 0)
    if not px:
        raise HTTPException(503, market.get("market_data_error") or f"No Alpaca market price available for {sym}.")
    qty = await broker_call(user_broker.size_ai_trade, sym, side, px, req.confidence, prices)
    if qty * px < 10:
        return {"executed": False, "reason": "Risk manager vetoed: position limits, low confidence or no cash/holdings."}
    if sym != "BTC":
        qty = float(int(qty))            # whole shares for stocks
        if qty < 1:
            return {"executed": False, "reason": "Risk manager vetoed: size below 1 share."}
    try:
        order = await broker_call(user_broker.place_order, sym, side, qty, px, "AI signal", req.note, prices)
    except OrderRejected as e:
        return {"executed": False, "reason": str(e)}
    return {"executed": True, "order": order, "account": await broker_call(user_broker.snapshot, prices)}


@app.post("/api/account/reset")
async def reset_account(user: dict = Depends(get_current_user)):
    config = await asyncio.to_thread(get_broker_config, user["id"])
    if config["mode"] == "virtual":
        try:
            await asyncio.to_thread(reset_virtual_account, user["_access_token"])
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(503, str(exc)) from exc
        return await asyncio.to_thread(get_virtual_snapshot, user["id"], current_prices())
    user_broker = await user_broker_or_503(user["id"])
    await broker_call(user_broker.reset)
    market = await asyncio.to_thread(user_broker.market_snapshot, MARKET_SYMBOLS)
    account = await broker_call(user_broker.snapshot, market["prices"])
    account["market_data_error"] = market.get("market_data_error")
    return account


# ---------------- websocket ----------------
@app.websocket("/ws")
async def websocket_market_stream(websocket: WebSocket):
    token = websocket.query_params.get("token")
    try:
        user = await validate_supabase_token(token or "")
    except HTTPException:
        await websocket.close(code=1008, reason="Valid Supabase bearer token required.")
        return
    await websocket.accept()
    try:
        while True:
            await websocket.send_json(await build_snapshot(user["id"]))
            await asyncio.sleep(1.0)
    except (WebSocketDisconnect, RuntimeError, BrokerError, ValueError):
        return
    except HTTPException as exc:
        await websocket.close(code=1011, reason=str(exc.detail))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
