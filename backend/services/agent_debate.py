from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

try:
    import google.generativeai as genai
except ImportError:  # pragma: no cover
    genai = None


if genai is not None and os.getenv("GEMINI_API_KEY"):
    genai.configure(api_key=os.getenv("GEMINI_API_KEY"))


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class AgentMessage:
    agent: str
    role: str
    tone: str
    message: str
    timestamp: str = field(default_factory=_utc_iso)


class DebateAgent:
    """Simple Gemini-backed agent using system prompts and structured response shaping."""

    def __init__(self, name: str, persona: str, risk_profile: float, api_key: str | None = None):
        self.name = name
        self.persona = persona
        self.risk_profile = risk_profile
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        self.model = None

        if genai is not None and self.api_key:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel("gemini-1.5-flash")

    def _fallback_response(self, market_context: dict[str, Any], topic: str) -> str:
        bias = market_context.get("bias", "neutral")
        sentiment = market_context.get("sentiment", 0.0)
        headline = market_context.get("headline", topic)
        direction = "Bullish breakout continuation"
        if bias == "bearish":
            direction = "Defensive retracement setup with downside risk"
        elif bias == "neutral":
            direction = "Balanced setup awaiting confirmation"

        if self.name == "Nova":
            return (
                f"{headline} continues to favor momentum expansion. "
                f"I see accelerating upside as price momentum remains positive ({sentiment:.2f}) and volume confirms the move. "
                f"The setup is {direction.lower()} with a high-conviction breakout thesis."
            )
        if self.name == "Orion":
            return (
                f"The same headline raises resistance concerns. I am leaning risk-off because near-term friction can cap upside, "
                f"especially with a higher-risk regime ({self.risk_profile:.2f}). The market must prove the move before chasing it."
            )
        return (
            f"This is a synthesis between the momentum thesis and defensive caution. "
            f"The expected path is selective risk-taking: size only after confirmation, with risk-reward skewed toward disciplined entry points."
        )

    def respond(self, market_context: dict[str, Any], topic: str, round_index: int = 0) -> AgentMessage:
        prompt = self._build_prompt(market_context, topic, round_index)

        if self.model is not None:
            try:
                result = self.model.generate_content(prompt)
                text = result.text.strip() if getattr(result, "text", None) else ""
                if text:
                    return AgentMessage(
                        agent=self.name,
                        role=self.persona,
                        tone=self._tone_for_name(),
                        message=text,
                        timestamp=_utc_iso(),
                    )
            except Exception:
                pass

        return AgentMessage(
            agent=self.name,
            role=self.persona,
            tone=self._tone_for_name(),
            message=self._fallback_response(market_context, topic),
            timestamp=_utc_iso(),
        )

    def _build_prompt(self, market_context: dict[str, Any], topic: str, round_index: int) -> str:
        headline = market_context.get("headline", topic)
        sentiment = market_context.get("sentiment", 0.25)
        bias = market_context.get("bias", "neutral")
        symbols = ", ".join(market_context.get("symbols", ["AAPL", "TSLA", "BTC"]))

        return (
            f"You are {self.name}, a trading analyst with persona: {self.persona}. "
            f"Risk profile: {self.risk_profile}. "
            f"Ground your answer in this market context: headline='{headline}', sentiment={sentiment}, bias={bias}, symbols={symbols}. "
            f"Focus on the topic: {topic}. "
            f"Provide a short, professional, multi-sentence trading assessment with a clear direction, key risk, and action recommendation. "
            f"Round number: {round_index}. Keep it concise and actionable."
        )

    def _tone_for_name(self) -> str:
        if self.name == "Nova":
            return "bullish"
        if self.name == "Orion":
            return "bearish"
        return "neutral"


class MultiAgentDebateEngine:
    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        self.agents = {
            "Nova": DebateAgent(
                "Nova",
                "Momentum Bull: Breakout-first technical analyst focused on relative strength, volume surges, and trend continuation.",
                0.82,
                api_key=self.api_key,
            ),
            "Orion": DebateAgent(
                "Orion",
                "Risk Bear: Macro and regime analyst focused on resistance walls, downside risk, and structural constraints.",
                0.34,
                api_key=self.api_key,
            ),
            "Cipher": DebateAgent(
                "Cipher",
                "Quant Arbiter: Neutral risk manager synthesizing both sides and recommending risk-adjusted actions.",
                0.58,
                api_key=self.api_key,
            ),
        }

    def synthesize(self, market_context: dict[str, Any], narrative: str = "Market debate") -> dict[str, Any]:
        rounds = []
        for round_idx in range(3):
            messages = []
            for name in ["Nova", "Orion", "Cipher"]:
                agent = self.agents[name]
                msg = agent.respond(market_context, narrative, round_idx)
                messages.append(msg)
            rounds.append(messages)

        final = self.agents["Cipher"].respond(market_context, narrative, 3)

        bullish = sum(1 for message in rounds[-1] if message.tone == "bullish")
        bearish = sum(1 for message in rounds[-1] if message.tone == "bearish")
        neutral = 3 - bullish - bearish

        consensus = 0.5 + ((bullish - bearish) / 6.0)
        consensus = max(0.0, min(1.0, consensus))

        verdict = {
            "headline": market_context.get("headline", narrative),
            "sentiment": market_context.get("sentiment", 0.0),
            "bias": market_context.get("bias", "neutral"),
            "consensus": round(consensus, 3),
            "final_verdict": final.message,
            "risk_reward": round(1.0 + (0.6 * market_context.get("sentiment", 0.0)) + (0.2 if bullish >= bearish else -0.1), 2),
            "rounds": [[self._serialize_message(msg) for msg in round_messages] for round_messages in rounds],
            "final_message": self._serialize_message(final),
        }
        return verdict

    @staticmethod
    def _serialize_message(message: AgentMessage) -> dict[str, Any]:
        return {
            "agent": message.agent,
            "role": message.role,
            "tone": message.tone,
            "message": message.message,
            "timestamp": message.timestamp,
        }
