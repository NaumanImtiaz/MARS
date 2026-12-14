"""Local paper-trading broker: virtual cash, market orders filled at the live price.

Free, no account, no API key. State is saved to backend/paper_account.json so it
survives restarts. Long-only (SELL closes/reduces an existing position).
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

STARTING_CASH = float(os.getenv("PAPER_STARTING_CASH", "100000"))
FEE_RATE = float(os.getenv("PAPER_FEE_RATE", "0.001"))          # 0.1% per fill
MAX_AUTO_ORDER_PCT = float(os.getenv("PAPER_MAX_AUTO_PCT", "0.10"))  # AI trades: max 10% of equity
MAX_POSITION_PCT = float(os.getenv("PAPER_MAX_POSITION_PCT", "0.40"))  # AI trades: max 40% in one symbol

STATE_PATH = Path(__file__).resolve().parent.parent / "paper_account.json"


class OrderRejected(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class PaperBroker:
    def __init__(self, path: Path = STATE_PATH, starting_cash: float = STARTING_CASH):
        self.path = Path(path)
        self.starting_cash = starting_cash
        self._lock = threading.Lock()
        self.state = self._load() or self._fresh()

    # ---------- persistence ----------
    def _fresh(self) -> dict:
        return {
            "starting_cash": self.starting_cash,
            "cash": self.starting_cash,
            "realized_pnl": 0.0,
            "fees_paid": 0.0,
            "positions": {},   # sym -> {"qty": float, "avg_price": float}
            "orders": [],      # newest first
            "created": _now(),
        }

    def _load(self) -> dict | None:
        try:
            return json.loads(self.path.read_text())
        except Exception:
            return None

    def _save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=2))
        tmp.replace(self.path)

    # ---------- helpers ----------
    def _equity(self, prices: dict[str, float]) -> float:
        total = self.state["cash"]
        for sym, pos in self.state["positions"].items():
            total += pos["qty"] * prices.get(sym, pos["avg_price"])
        return total

    # ---------- public API ----------
    def reset(self) -> dict:
        with self._lock:
            self.state = self._fresh()
            self._save()
        return self.state

    def place_order(self, symbol: str, side: str, qty: float, price: float,
                    source: str = "manual", note: str = "", prices: dict | None = None) -> dict:
        symbol, side = symbol.upper(), side.upper()
        if side not in ("BUY", "SELL"):
            raise OrderRejected("side must be BUY or SELL")
        if not price or price <= 0:
            raise OrderRejected("no live price available for " + symbol)
        if not qty or qty <= 0:
            raise OrderRejected("quantity must be greater than 0")

        with self._lock:
            s = self.state
            pos = s["positions"].get(symbol)
            notional = qty * price
            fee = notional * FEE_RATE
            realized = 0.0

            if side == "BUY":
                if notional + fee > s["cash"] + 1e-9:
                    raise OrderRejected(f"insufficient cash: need ${notional + fee:,.2f}, have ${s['cash']:,.2f}")
                s["cash"] -= notional + fee
                if pos:
                    new_qty = pos["qty"] + qty
                    pos["avg_price"] = (pos["avg_price"] * pos["qty"] + notional) / new_qty
                    pos["qty"] = new_qty
                else:
                    s["positions"][symbol] = {"qty": qty, "avg_price": price}
            else:
                if not pos or pos["qty"] + 1e-12 < qty:
                    held = pos["qty"] if pos else 0
                    raise OrderRejected(f"cannot sell {qty} {symbol}: you hold {held} (long-only)")
                realized = (price - pos["avg_price"]) * qty - fee
                s["cash"] += notional - fee
                pos["qty"] -= qty
                if pos["qty"] < 1e-12:
                    del s["positions"][symbol]
                s["realized_pnl"] += realized

            s["fees_paid"] += fee
            order = {
                "id": len(s["orders"]) + 1,
                "time": _now(),
                "symbol": symbol,
                "side": side,
                "qty": qty,
                "price": price,
                "fee": round(fee, 4),
                "realized_pnl": round(realized, 2),
                "source": source,
                "note": note,
            }
            s["orders"].insert(0, order)
            s["orders"] = s["orders"][:200]
            self._save()
            return order

    def size_ai_trade(self, symbol: str, side: str, price: float, confidence: float,
                      prices: dict[str, float]) -> float:
        """Risk-manager sizing: scale with confidence, capped by per-order and per-symbol limits."""
        equity = self._equity(prices)
        pos = self.state["positions"].get(symbol.upper())
        if side.upper() == "SELL":
            return pos["qty"] * min(1.0, max(0.25, confidence / 100)) if pos else 0.0
        budget = equity * MAX_AUTO_ORDER_PCT * min(1.0, max(0.0, (confidence - 50) / 50))
        held_value = pos["qty"] * price if pos else 0.0
        budget = min(budget, equity * MAX_POSITION_PCT - held_value, self.state["cash"] / (1 + FEE_RATE))
        return max(0.0, budget / price)

    def snapshot(self, prices: dict[str, float]) -> dict:
        with self._lock:
            s = self.state
            positions = []
            unrealized = 0.0
            for sym, pos in s["positions"].items():
                px = prices.get(sym, pos["avg_price"])
                pnl = (px - pos["avg_price"]) * pos["qty"]
                unrealized += pnl
                positions.append({
                    "symbol": sym, "side": "LONG", "qty": round(pos["qty"], 6),
                    "avg_price": round(pos["avg_price"], 4), "price": px,
                    "value": round(pos["qty"] * px, 2), "pnl": round(pnl, 2),
                })
            equity = self._equity(prices)
            return {
                "starting_cash": s["starting_cash"],
                "cash": round(s["cash"], 2),
                "equity": round(equity, 2),
                "unrealized_pnl": round(unrealized, 2),
                "realized_pnl": round(s["realized_pnl"], 2),
                "total_pnl": round(equity - s["starting_cash"], 2),
                "return_pct": round((equity / s["starting_cash"] - 1) * 100, 3),
                "fees_paid": round(s["fees_paid"], 2),
                "positions": positions,
                "orders": s["orders"][:25],
            }
