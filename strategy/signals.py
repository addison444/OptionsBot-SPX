"""Entry signal logic — determines when and what to trade."""

import logging
from typing import Optional
from datetime import datetime, timezone, timedelta

from broker.base import BrokerBase, SpreadOrder
from strategy.scanner import Scanner
from strategy.selector import SpreadSelector
from utils.market_hours import can_open_new_trades
import config

logger = logging.getLogger("Signals")


def _tv_signal_is_fresh(signal: dict) -> bool:
    """Return True if the TradingView signal was received recently enough."""
    received_at = signal.get("received_at")
    if not received_at:
        return False
    try:
        ts = datetime.fromisoformat(received_at)
        age = datetime.now(timezone.utc) - ts
        return age <= timedelta(minutes=config.TV_SIGNAL_MAX_AGE_MINUTES)
    except Exception:
        return False


def _get_trend_from_tradingview(spx_price: float) -> str:
    """
    Try to read the trend from the latest TradingView webhook signal.
    Falls back to internal EMA-50 calculation if no fresh signal exists.
    Returns 'bullish', 'bearish', or 'neutral'.
    """
    from tradingview import signal_store

    signal = signal_store.get()
    if signal and _tv_signal_is_fresh(signal):
        tv_trend = signal.get("trend", "neutral")
        above_ema50 = signal.get("above_ema50", None)
        rsi = signal.get("rsi", None)
        action = signal.get("action", "neutral")

        logger.info(
            f"[TradingView] Using live signal → trend={tv_trend} "
            f"above_ema50={above_ema50} rsi={rsi} action={action} "
            f"price={signal.get('price')}"
        )

        # Override to neutral if RSI is extreme (avoid chasing overbought/oversold)
        if tv_trend == "bullish" and rsi is not None and rsi > config.TV_RSI_OVERBOUGHT:
            logger.info(f"[TradingView] RSI={rsi} overbought — suppressing bullish signal")
            return "neutral"
        if tv_trend == "bearish" and rsi is not None and rsi < config.TV_RSI_OVERSOLD:
            logger.info(f"[TradingView] RSI={rsi} oversold — suppressing bearish signal")
            return "neutral"

        # If TV explicitly says close_all, block new trades
        if action == "close_all":
            logger.info("[TradingView] Signal action=close_all — no new trades")
            return "neutral"

        return tv_trend

    # No fresh TV signal — check if we require one
    if config.TV_SIGNAL_REQUIRED:
        logger.warning("[TradingView] Signal required but none available — skipping trade")
        return "neutral"

    # Fallback: internal EMA-50 calculation
    logger.info("[TradingView] No fresh signal — using internal EMA-50 filter")
    try:
        from utils.data_fetcher import DataFetcher
        fetcher = DataFetcher()
        hist = fetcher.get_historical_data("SPX", period="1y")
        ema50 = hist["Close"].ewm(span=50, adjust=False).mean().iloc[-1]
        logger.info(f"Internal EMA-50 filter: SPX=${spx_price:.2f} | EMA50=${ema50:.2f}")
        return "bullish" if spx_price > ema50 else "bearish"
    except Exception as e:
        logger.warning(f"Internal EMA-50 filter failed: {e}. Defaulting to neutral.")
        return "neutral"


class SignalGenerator:
    """Generates entry signals for SPX 0DTE credit spreads."""

    def __init__(self, broker: BrokerBase):
        self.scanner = Scanner(broker)
        self.selector = SpreadSelector()

    def get_signal(self) -> Optional[SpreadOrder]:
        """
        Scan the market and return the best trade to execute, or None.
        Priority: TradingView webhook signal → internal EMA-50 fallback.
        """
        if not can_open_new_trades(config.NO_NEW_TRADES_AFTER_HOUR, config.NO_NEW_TRADES_AFTER_MINUTE):
            return None

        scan = self.scanner.scan()
        if not scan["puts"] and not scan["calls"]:
            return None

        spx_price = scan["spx_price"]
        exp = scan.get("expiration", "")

        trend = _get_trend_from_tradingview(spx_price)

        best_spread = None

        # Put credit spreads — only when bullish (price > EMA 50)
        if config.SPREAD_TYPE in ("put", "both") and scan["puts"] and trend == "bullish":
            put_spreads = self.selector.find_best_spreads(
                scan["puts"], spx_price, exp, "put_credit"
            )
            if put_spreads:
                best_spread = put_spreads[0]

        # Call credit spreads — only when bearish (price < EMA 50)
        if config.SPREAD_TYPE in ("call", "both") and scan["calls"] and trend == "bearish":
            call_spreads = self.selector.find_best_spreads(
                scan["calls"], spx_price, exp, "call_credit"
            )
            if call_spreads:
                if best_spread is None or (call_spreads[0].credit > best_spread.credit):
                    best_spread = call_spreads[0]

        if best_spread:
            logger.info(
                f"SIGNAL: {best_spread.spread_type} "
                f"${best_spread.short_strike}/${best_spread.long_strike} "
                f"Credit: ${best_spread.credit:.2f} | Trend: {trend}"
            )

        return best_spread
