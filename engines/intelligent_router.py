"""
Intelligent Strategy Router.
Routes to different strategies based on market conditions (VIX, trend, volatility).
"""

import logging
from typing import Optional, Dict
from dataclasses import dataclass

import config
from broker.base import BrokerBase, SpreadOrder

logger = logging.getLogger("IntelligentRouter")


@dataclass
class MarketCondition:
    """Snapshot of current market conditions."""
    vix: float
    price: float
    trend: str  # 'bullish', 'bearish', 'neutral'
    volatility_regime: str  # 'low', 'medium', 'high'
    time_to_close_hours: float


class IntelligentRouter:
    """
    Routes to appropriate strategy based on:
    - VIX level (volatility regime)
    - Trend (bullish/bearish)
    - DTE (days to expiration)
    - Time of day
    """

    def __init__(self, broker: BrokerBase):
        self.broker = broker

    def _classify_vix(self, vix: float) -> str:
        """Classify VIX into regime."""
        if vix < 15:
            return "low"
        elif vix < 20:
            return "medium"
        else:
            return "high"

    def _classify_trend(self, price: float, ema50: float) -> str:
        """Classify price trend relative to moving average."""
        diff_pct = (price - ema50) / ema50 * 100
        if diff_pct > 1:
            return "bullish"
        elif diff_pct < -1:
            return "bearish"
        return "neutral"

    def analyze_market(self, vix: float, price: float, ema50: float, ttc: float) -> MarketCondition:
        """Analyze current market conditions."""
        return MarketCondition(
            vix=vix,
            price=price,
            trend=self._classify_trend(price, ema50),
            volatility_regime=self._classify_vix(vix),
            time_to_close_hours=ttc
        )

    def route_strategy(self, condition: MarketCondition) -> Optional[str]:
        """
        Route to strategy based on market condition.
        Returns strategy name or None if no setup.
        """
        # Decision tree
        if condition.trend == "bullish":
            if condition.volatility_regime == "high":
                return "bull_put_spread_45dte"  # Sell puts, collect premium
            else:
                return "bull_call_spread_45dte"  # Buy calls, lower cost

        elif condition.trend == "bearish":
            if condition.volatility_regime == "high":
                return "bear_call_spread_45dte"  # Sell calls, collect premium
            else:
                return "bear_put_spread_45dte"  # Buy puts, lower cost

        # Neutral trend: trade intraday only
        if condition.time_to_close_hours <= 3:
            if condition.volatility_regime == "high":
                return "long_straddle_1dte"  # Expect movement
            else:
                return "long_call_1dte"  # Momentum play

        return None

    def get_strategy_config(self, strategy_name: str) -> Dict:
        """Return configuration for the selected strategy."""
        configs = {
            "bull_put_spread_45dte": {
                "type": "credit_spread",
                "spread_type": "put",
                "direction": "bullish",
                "dte_target": 45,
                "delta_short": 0.25,
                "delta_long": 0.15,
                "expected_credit": 50,
            },
            "bull_call_spread_45dte": {
                "type": "debit_spread",
                "spread_type": "call",
                "direction": "bullish",
                "dte_target": 45,
                "delta_long": 0.50,
                "delta_short": 0.30,
                "max_debit": 40,
            },
            "bear_call_spread_45dte": {
                "type": "credit_spread",
                "spread_type": "call",
                "direction": "bearish",
                "dte_target": 45,
                "delta_short": 0.25,
                "delta_long": 0.15,
                "expected_credit": 50,
            },
            "bear_put_spread_45dte": {
                "type": "debit_spread",
                "spread_type": "put",
                "direction": "bearish",
                "dte_target": 45,
                "delta_long": -0.50,
                "delta_short": -0.30,
                "max_debit": 40,
            },
            "long_call_1dte": {
                "type": "naked",
                "spread_type": "call",
                "direction": "bullish",
                "dte_target": 1,
                "delta": 0.45,
                "max_cost": 15,
            },
            "long_straddle_1dte": {
                "type": "straddle",
                "direction": "volatile",
                "dte_target": 1,
                "delta_call": 0.50,
                "delta_put": -0.50,
                "max_cost": 25,
            }
        }
        return configs.get(strategy_name, {})

    def explain_routing(self, condition: MarketCondition, strategy: Optional[str]) -> str:
        """Explain the routing decision (for logging)."""
        msg = (
            f"Market: {condition.trend.upper()} | VIX={condition.vix:.1f} ({condition.volatility_regime}) | "
            f"Price=${condition.price:.0f} | TTClose={condition.time_to_close_hours:.1f}h"
        )
        if strategy:
            msg += f" → {strategy}"
        else:
            msg += " → No setup"
        return msg
