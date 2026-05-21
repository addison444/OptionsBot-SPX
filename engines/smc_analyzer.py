"""
SMC (Smart Money Concepts) Technical Analysis Engine.
Detects Order Blocks, Fair Value Gaps, and Sweeps for entry signals.
"""

import logging
from typing import Optional, Dict
import pandas as pd
import numpy as np

logger = logging.getLogger("SMCAnalyzer")


class SMCAnalyzer:
    """Detects SMC patterns: Order Blocks, FVG, Sweeps, Liquidity Voids."""

    def __init__(self, min_candles: int = 50):
        self.min_candles = min_candles

    def detect_order_block(self, df: pd.DataFrame, lookback: int = 5) -> Optional[Dict]:
        """
        Detect an Order Block (market structure break followed by consolidation).
        Order Block = last strong candle before a pullback.
        """
        if len(df) < lookback + 2:
            return None

        recent = df.tail(lookback)

        # Find the strongest candle (largest body)
        recent["body"] = (recent["Close"] - recent["Open"]).abs()
        ob_idx = recent["body"].idxmax()
        ob_candle = recent.loc[ob_idx]

        # Check if there's a pullback after
        after_idx = df.index.get_loc(ob_idx) + 1
        if after_idx >= len(df):
            return None

        after_candles = df.iloc[after_idx:]
        if len(after_candles) < 2:
            return None

        # Simple check: price came back to test the OB
        ob_high = ob_candle["High"]
        ob_low = ob_candle["Low"]
        current_price = df["Close"].iloc[-1]

        if ob_low <= current_price <= ob_high:
            return {
                "type": "order_block",
                "level_high": float(ob_high),
                "level_low": float(ob_low),
                "strength": float(ob_candle["body"]),
                "index": int(df.index.get_loc(ob_idx))
            }
        return None

    def detect_fvg(self, df: pd.DataFrame) -> Optional[Dict]:
        """
        Fair Value Gap (FVG): Gap between candles not filled.
        Bullish FVG: Low[n] > High[n-2]
        Bearish FVG: High[n] < Low[n-2]
        """
        if len(df) < 3:
            return None

        last_3 = df.tail(3)
        c1, c2, c3 = last_3.iloc[0], last_3.iloc[1], last_3.iloc[2]

        # Bullish FVG
        if c3["Low"] > c1["High"]:
            return {
                "type": "fvg_bullish",
                "gap_top": float(c3["Low"]),
                "gap_bottom": float(c1["High"]),
                "status": "unfilled"
            }

        # Bearish FVG
        if c3["High"] < c1["Low"]:
            return {
                "type": "fvg_bearish",
                "gap_top": float(c1["Low"]),
                "gap_bottom": float(c3["High"]),
                "status": "unfilled"
            }

        return None

    def detect_sweep(self, df: pd.DataFrame, lookback: int = 20) -> Optional[Dict]:
        """
        Sweep (Liquidity Grab): Price touches a previous high/low and reverses.
        """
        if len(df) < lookback + 2:
            return None

        recent = df.tail(lookback)
        current_price = df["Close"].iloc[-1]
        current_high = df["High"].iloc[-1]
        current_low = df["Low"].iloc[-1]

        # Check if touched a previous high and reversed down
        prev_high = recent["High"].iloc[:-1].max()
        if abs(current_high - prev_high) < (prev_high * 0.001) and current_price < current_high * 0.99:
            return {
                "type": "sweep_top",
                "level": float(prev_high),
                "direction": "down",
                "strength": "high"
            }

        # Check if touched a previous low and reversed up
        prev_low = recent["Low"].iloc[:-1].min()
        if abs(current_low - prev_low) < (prev_low * 0.001) and current_price > current_low * 1.01:
            return {
                "type": "sweep_bottom",
                "level": float(prev_low),
                "direction": "up",
                "strength": "high"
            }

        return None

    def analyze(self, df: pd.DataFrame) -> Dict:
        """
        Run full SMC analysis and return detected patterns.
        """
        result = {
            "order_block": None,
            "fvg": None,
            "sweep": None,
            "signal": None
        }

        if len(df) < self.min_candles:
            logger.warning(f"Insufficient candles: {len(df)} < {self.min_candles}")
            return result

        # Detect patterns
        ob = self.detect_order_block(df)
        fvg = self.detect_fvg(df)
        sweep = self.detect_sweep(df)

        result["order_block"] = ob
        result["fvg"] = fvg
        result["sweep"] = sweep

        # Generate signal based on patterns
        if sweep and sweep["type"] == "sweep_bottom" and ob:
            result["signal"] = {
                "action": "LONG",
                "confidence": "high",
                "reason": "Sweep bottom + Order Block setup"
            }
        elif sweep and sweep["type"] == "sweep_top" and fvg and fvg["type"] == "fvg_bearish":
            result["signal"] = {
                "action": "SHORT",
                "confidence": "high",
                "reason": "Sweep top + Bearish FVG"
            }

        logger.info(f"SMC Analysis: {result['signal'] or 'No signal'}")
        return result
