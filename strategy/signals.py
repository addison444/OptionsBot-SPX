"""Entry signal logic — determines when and what to trade."""

import logging
from typing import Optional
from broker.base import BrokerBase, SpreadOrder
from strategy.scanner import Scanner
from strategy.selector import SpreadSelector
from utils.market_hours import can_open_new_trades
import config

logger = logging.getLogger("Signals")


class SignalGenerator:
    """Generates entry signals for SPX 0DTE credit spreads."""

    def __init__(self, broker: BrokerBase):
        self.scanner = Scanner(broker)
        self.selector = SpreadSelector()

    def get_signal(self) -> Optional[SpreadOrder]:
        """
        Scan the market and return the best trade to execute, or None.
        """
        # Check if we can still open new trades
        if not can_open_new_trades(config.NO_NEW_TRADES_AFTER_HOUR, config.NO_NEW_TRADES_AFTER_MINUTE):
            return None

        # Scan chain
        scan = self.scanner.scan()
        if not scan["puts"] and not scan["calls"]:
            return None

        spx_price = scan["spx_price"]
        
        # ═══ INSTITUTIONAL TREND FILTER ═══
        # Fetch daily EMA 50 (Self-Correction Rule)
        try:
            from utils.data_fetcher import DataFetcher
            fetcher = DataFetcher()
            hist = fetcher.get_historical_data("SPX", period="1y")
            ema50 = hist["Close"].ewm(span=50, adjust=False).mean().iloc[-1]
            logger.info(f"Trend Filter: SPX=${spx_price:.2f} | EMA50=${ema50:.2f}")
            
            trend = "bullish" if spx_price > ema50 else "bearish"
        except Exception as e:
            logger.warning(f"Trend filter failed: {e}. Defaulting to neutral.")
            trend = "neutral"
        exp = scan.get("expiration", "")
        best_spread = None
        best_score = -1

        # Find put credit spreads (BULLISH ONLY)
        if config.SPREAD_TYPE in ("put", "both") and scan["puts"] and trend == "bullish":
            put_spreads = self.selector.find_best_spreads(
                scan["puts"], spx_price, exp, "put_credit"
            )
            if put_spreads:
                best_spread = put_spreads[0]

        # Find call credit spreads (BEARISH ONLY)
        if config.SPREAD_TYPE in ("call", "both") and scan["calls"] and trend == "bearish":
            call_spreads = self.selector.find_best_spreads(
                scan["calls"], spx_price, exp, "call_credit"
            )
            if call_spreads:
                if best_spread is None or (call_spreads[0].credit > best_spread.credit):
                    best_spread = call_spreads[0]

        if best_spread:
            logger.info(
                f"🎯 SIGNAL: {best_spread.spread_type} "
                f"${best_spread.short_strike}/${best_spread.long_strike} "
                f"Credit: ${best_spread.credit:.2f}"
            )

        return best_spread
