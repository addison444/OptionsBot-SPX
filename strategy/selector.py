"""Credit spread selector — picks the best spreads from the chain."""

import logging
from typing import List, Optional
from broker.base import OptionContract, SpreadOrder
import config

logger = logging.getLogger("Selector")


class SpreadSelector:
    """Selects optimal credit spreads from filtered options chain."""

    def find_best_spreads(self, options: List[OptionContract], spx_price: float,
                          expiration: str, spread_type: str) -> List[SpreadOrder]:
        """
        Find the best credit spreads matching our criteria.
        
        Args:
            options: Filtered OTM options (puts or calls)
            spx_price: Current SPX price
            expiration: Expiration date
            spread_type: "put_credit" or "call_credit"
        
        Returns:
            List of SpreadOrder candidates, best first
        """
        candidates = []

        for i, short_opt in enumerate(options):
            # Check delta range for short leg
            short_delta = abs(short_opt.delta)
            if short_delta < config.SHORT_DELTA_MIN or short_delta > config.SHORT_DELTA_MAX:
                continue

            # Find long leg at configured widths
            for width in config.SPREAD_WIDTHS:
                if spread_type == "put_credit":
                    target_strike = short_opt.strike - width
                else:
                    target_strike = short_opt.strike + width

                # Find closest matching long option
                long_opt = self._find_closest(options, target_strike)
                if long_opt is None or long_opt.strike == short_opt.strike:
                    continue

                # Calculate credit (short bid - long ask)
                credit = round(short_opt.bid - long_opt.ask, 2)
                if credit < config.MIN_CREDIT:
                    continue

                actual_width = abs(short_opt.strike - long_opt.strike)
                max_risk = (actual_width * 100) - (credit * 100)

                # Check max risk per trade
                if max_risk > config.MAX_RISK_PER_TRADE:
                    continue

                # Score the spread (higher = better)
                score = self._score_spread(credit, max_risk, short_delta, actual_width)

                order = SpreadOrder(
                    symbol="SPX",
                    spread_type=spread_type,
                    short_strike=short_opt.strike,
                    long_strike=long_opt.strike,
                    expiration=expiration,
                    credit=credit,
                    width=actual_width,
                    max_risk=max_risk,
                    max_profit=credit * 100,
                )

                candidates.append((score, order))

        # Sort by score descending
        candidates.sort(key=lambda x: -x[0])

        if candidates:
            best = candidates[0][1]
            logger.info(
                f"Found {len(candidates)} {spread_type} candidates | "
                f"Best: ${best.short_strike}/${best.long_strike} "
                f"Credit: ${best.credit:.2f} Risk: ${best.max_risk:.0f}"
            )

        return [c[1] for c in candidates[:5]]  # Top 5

    def _find_closest(self, options: List[OptionContract], target_strike: float) -> Optional[OptionContract]:
        """Find the option with strike closest to target."""
        if not options:
            return None
        return min(options, key=lambda x: abs(x.strike - target_strike))

    def _score_spread(self, credit: float, max_risk: float, delta: float, width: float) -> float:
        """Score a spread. Higher = better risk-adjusted return."""
        if max_risk <= 0:
            return 0
        
        roi = (credit * 100) / max_risk  # Return on risk
        
        # Prefer: higher ROI, lower delta (further OTM), moderate width
        score = roi * 100
        score += (1 - delta) * 20        # Bonus for lower delta
        score -= abs(width - 10) * 0.5   # Prefer $10 wide spreads
        
        return round(score, 2)
