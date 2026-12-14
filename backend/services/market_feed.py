import random
from datetime import datetime, timedelta, timezone

CRYPTO_ASSETS = {
    "ADA", "AVAX", "BCH", "BTC", "DOGE", "DOT", "ETH", "LINK", "LTC", "SOL", "UNI", "XRP",
}


def normalize_market_symbol(symbol: str) -> str:
    value = symbol.strip().upper().replace(" ", "")
    if value.endswith("/USD"):
        return value[:-4]
    if value.endswith("USD") and value[:-3] in CRYPTO_ASSETS:
        return value[:-3]
    return value


class MarketFeed:
    def __init__(self):
        self.symbols = {
            "AAPL": {
                "price": 214.85,
                "volatility": 0.85,
                "trend": 0.18,
                "volume": 1800000,
            },
            "TSLA": {
                "price": 252.7,
                "volatility": 1.9,
                "trend": 0.32,
                "volume": 2400000,
            },
            "BTC": {
                "price": 63840.12,
                "volatility": 1200.0,
                "trend": 0.44,
                "volume": 875,
            },
        }
        self.news_library = [
            {
                "headline": "Fed signals larger rate-cut path as inflation cools below expectations",
                "category": "Macro",
                "impact_score": 0.92,
                "bias": "bullish",
                "symbols": ["AAPL", "TSLA", "BTC"],
                "source": "Reuters",
            },
            {
                "headline": "Chipmaker earnings surprise lifts AI infrastructure spending outlook",
                "category": "Earnings",
                "impact_score": 0.88,
                "bias": "bullish",
                "symbols": ["AAPL", "TSLA"],
                "source": "Bloomberg",
            },
            {
                "headline": "Regulators open antitrust review on EV makers and battery supply chains",
                "category": "Regulatory",
                "impact_score": 0.76,
                "bias": "bearish",
                "symbols": ["TSLA"],
                "source": "Financial Times",
            },
            {
                "headline": "Bitcoin ETF inflows accelerate after institutional custody expansion",
                "category": "Crypto",
                "impact_score": 0.9,
                "bias": "bullish",
                "symbols": ["BTC"],
                "source": "CoinDesk",
            },
            {
                "headline": "Global supply-chain disruption raises cost concerns for auto and tech hardware",
                "category": "Supply Chain",
                "impact_score": 0.7,
                "bias": "bearish",
                "symbols": ["AAPL", "TSLA"],
                "source": "WSJ",
            },
        ]

    def _random_walk(self, base_price: float, volatility: float) -> float:
        drift = random.uniform(-volatility, volatility)
        shock = random.gauss(0, volatility * 0.35)
        return max(base_price * (1 + (drift + shock) / 100), 1.0)

    def _generate_news_event(self):
        event = random.choice(self.news_library)
        return {
            "headline": event["headline"],
            "category": event["category"],
            "impact_score": event["impact_score"],
            "bias": event["bias"],
            "symbols": event["symbols"],
            "source": event["source"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def _score_text(self, text: str):
        lowered = text.lower()
        positive_keywords = [
            "surge", "boost", "beat", "growth", "strong", "higher", "approval", "expansion",
            "demand", "cut", "cooling", "recovery", "rally", "breakthrough", "inflow", "support"
        ]
        negative_keywords = [
            "drop", "miss", "risk", "decline", "investigation", "delay", "weak", "slump",
            "concern", "recession", "loss", "antitrust", "disruption", "downgrade", "supply chain",
            "fraud", "warning", "volatility"
        ]

        positive_hits = sum(1 for keyword in positive_keywords if keyword in lowered)
        negative_hits = sum(1 for keyword in negative_keywords if keyword in lowered)
        signal_score = (positive_hits - negative_hits) / max(1, positive_hits + negative_hits)

        if "inflation" in lowered and "cool" in lowered:
            signal_score += 0.3
        if "rate cut" in lowered or "cuts rates" in lowered:
            signal_score += 0.35
        if "antitrust" in lowered or "investigation" in lowered:
            signal_score -= 0.35
        if "earnings beat" in lowered or "surprise" in lowered:
            signal_score += 0.25

        return max(-1.0, min(1.0, signal_score))

    def analyze_news_headline(self, headline: str, symbols=None):
        if not headline or not headline.strip():
            raise ValueError("Headline text is required")

        symbols = symbols or ["AAPL", "TSLA", "BTC"]
        signal_score = self._score_text(headline)
        direction = "BUY" if signal_score > 0.12 else "SELL" if signal_score < -0.12 else "HOLD"
        confidence = round(min(95, max(52, 60 + abs(signal_score) * 28)), 1)
        expected_move = round(signal_score * 3.5, 2)

        if "rate cut" in headline.lower() or "cooling inflation" in headline.lower():
            bias = "bullish"
        elif "antitrust" in headline.lower() or "investigation" in headline.lower() or "disruption" in headline.lower():
            bias = "bearish"
        else:
            bias = "bullish" if signal_score >= 0 else "bearish"

        if direction == "BUY":
            rationale = "Positive macro or earnings language is likely to improve sentiment and reduce perceived risk, supporting upside follow-through."
        elif direction == "SELL":
            rationale = "The wording suggests downside risk, regulatory pressure, or weak demand, which typically raises downside probability for near-term traders."
        else:
            rationale = "The headline is mixed; event clarity is still developing and a wait-for-confirmation approach is favored."

        return {
            "headline": headline.strip(),
            "category": "AI News Signal",
            "bias": bias,
            "direction": direction,
            "confidence": confidence,
            "expected_move_pct": expected_move,
            "rationale": rationale,
            "symbols": symbols,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def _generate_prediction(self, symbol, price, impact_score, bias):
        sentiment_bias = 1 if bias == "bullish" else -1
        expected_move = round((impact_score * 1.8 * sentiment_bias) + random.uniform(-0.4, 0.4), 2)
        confidence = min(97, max(54, round(62 + impact_score * 28 + random.uniform(-4, 6), 1)))

        if expected_move > 0:
            direction = "BUY"
        elif expected_move < 0:
            direction = "SELL"
        else:
            direction = "HOLD"

        rationale = (
            "Positive news flow is compressing risk premia and improving sentiment into the next tape move."
            if direction == "BUY"
            else "Negative macro and risk signals are weighing on the asset despite short-term noise."
            if direction == "SELL"
            else "The event is directionally mixed; model prefers patience until confirmation arrives."
        )

        return {
            "symbol": symbol,
            "direction": direction,
            "confidence": confidence,
            "expected_move_pct": expected_move,
            "rationale": rationale,
            "price": round(price, 2),
        }

    def _generate_messages(self, market_snapshot, news_event):
        strongest = max(market_snapshot, key=lambda item: item["change_pct"])
        weakest = min(market_snapshot, key=lambda item: item["change_pct"])

        messages = [
            {
                "agent": "Bull Agent",
                "tone": "bullish",
                "message": (
                    f"The {news_event['category']} headline is reinforcing upside in {strongest['symbol']} with strong follow-through."
                    if strongest["change_pct"] >= 0
                    else f"Even with price noise, the {news_event['category']} narrative supports selective accumulation in {strongest['symbol']}."
                ),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            {
                "agent": "Bear Agent",
                "tone": "bearish",
                "message": (
                    f"The {news_event['category']} release is a risk factor for {weakest['symbol']} and may trigger a volatility squeeze."
                    if weakest["change_pct"] <= 0
                    else f"The market is still digesting macro risk from the {news_event['category']} shift, with downside checks still live."
                ),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        ]

        if any(item["change_pct"] >= 1.6 for item in market_snapshot):
            messages.append(
                {
                    "agent": "Chief Risk Officer",
                    "tone": "neutral",
                    "message": "AI signal is confirming directional strength, but risk controls remain active for rapid headline-driven reversals.",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )
        elif any(item["change_pct"] <= -1.4 for item in market_snapshot):
            messages.append(
                {
                    "agent": "Chief Risk Officer",
                    "tone": "cautious",
                    "message": "Veto risk is elevated after the news shock; hedging and smaller position sizing are recommended.",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )
        else:
            messages.append(
                {
                    "agent": "Chief Risk Officer",
                    "tone": "neutral",
                    "message": "No immediate veto. AI model sees a normal reaction to the headline, with follow-through still pending confirmation.",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )

        return messages

    def generate_history(self, symbol: str, timeframe: str = "1h", points: int = 40):
        symbol_key = normalize_market_symbol(symbol)
        meta = self.symbols.get(symbol_key, {"price": 100.0, "volatility": 0.8})
        seconds_map = {"1m": 60, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
        step = seconds_map.get((timeframe or "1h").lower(), 3600)
        candles = []
        price = float(meta["price"])
        now = datetime.now(timezone.utc)

        for index in range(points):
            open_price = price
            close_price = self._random_walk(open_price, meta.get("volatility", 0.8) * 0.65)
            high = max(open_price, close_price) * (1 + random.uniform(0.001, 0.006))
            low = min(open_price, close_price) * (1 - random.uniform(0.001, 0.006))
            candle_time = int((now - timedelta(seconds=(points - index) * step)).timestamp())
            candles.append(
                {
                    "time": candle_time,
                    "open": round(open_price, 2),
                    "high": round(high, 2),
                    "low": round(low, 2),
                    "close": round(close_price, 2),
                }
            )
            price = close_price

        return candles

    def generate_snapshot(self):
        market_snapshot = []
        news_event = self._generate_news_event()

        for symbol, meta in self.symbols.items():
            impact_multiplier = 1.0
            if symbol in news_event["symbols"]:
                impact_multiplier = 1 + (news_event["impact_score"] * 0.6)
            elif news_event["bias"] == "bullish":
                impact_multiplier = 1 + (news_event["impact_score"] * 0.12)
            else:
                impact_multiplier = 1 - (news_event["impact_score"] * 0.12)

            next_price = self._random_walk(meta["price"], meta["volatility"] * impact_multiplier)
            prior_price = meta["price"]
            change = next_price - prior_price
            change_pct = (change / prior_price) * 100

            high = max(prior_price, next_price) * (1 + random.uniform(0.0005, 0.006))
            low = min(prior_price, next_price) * (1 - random.uniform(0.0005, 0.006))
            volume = int(meta["volume"] * (0.9 + random.random() * 0.9))

            meta["price"] = round(next_price, 2 if symbol != "BTC" else 2)
            meta["volume"] = volume

            market_snapshot.append(
                {
                    "symbol": symbol,
                    "price": meta["price"],
                    "previous_close": round(prior_price, 2),
                    "change": round(change, 2),
                    "change_pct": round(change_pct, 2),
                    "high": round(high, 2),
                    "low": round(low, 2),
                    "volume": volume,
                }
            )

        ai_predictions = []
        for item in market_snapshot:
            signal = self._generate_prediction(
                item["symbol"],
                item["price"],
                news_event["impact_score"],
                news_event["bias"],
            )
            ai_predictions.append(signal)

        return {
            "type": "snapshot",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "tickers": market_snapshot,
            "messages": self._generate_messages(market_snapshot, news_event),
            "news_event": news_event,
            "ai_predictions": ai_predictions,
        }
