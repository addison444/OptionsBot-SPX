"""Risk manager — enforces all trading limits and circuit breakers."""

import logging
from broker.base import BrokerBase, SpreadOrder
import config

logger = logging.getLogger("RiskManager")


class RiskManager:
    """Enforces risk limits before every trade and monitors daily exposure."""

    def __init__(self, broker: BrokerBase):
        self.broker = broker
        self.daily_risk_used = 0.0
        self.daily_pnl = 0.0
        self.consecutive_losses = 0
        self.paused_until = None
        self.is_halted = False
        self.trade_count = 0

    def can_trade(self, order: SpreadOrder) -> tuple:
        """
        Check if a trade is allowed. Returns (allowed: bool, reason: str).
        """
        # Circuit breaker halt
        if self.is_halted:
            return False, "🛑 CIRCUIT BREAKER: Trading halted for the day"

        # Pause after consecutive losses
        if self.paused_until:
            from utils.market_hours import now_et
            if now_et() < self.paused_until:
                remaining = (self.paused_until - now_et()).seconds // 60
                return False, f"⏸️ PAUSED: {remaining}min remaining after {config.MAX_CONSECUTIVE_LOSSES} consecutive losses"
            else:
                self.paused_until = None
                self.consecutive_losses = 0
                logger.info("▶️ Pause ended. Resuming trading.")

        # Max risk per trade
        if order.max_risk > config.MAX_RISK_PER_TRADE:
            return False, f"❌ Trade risk ${order.max_risk:.0f} exceeds max ${config.MAX_RISK_PER_TRADE}"

        # Daily budget
        if self.daily_risk_used + order.max_risk > config.DAILY_BUDGET:
            remaining = config.DAILY_BUDGET - self.daily_risk_used
            return False, f"❌ Daily budget exceeded. Used: ${self.daily_risk_used:.0f} / ${config.DAILY_BUDGET}. Remaining: ${remaining:.0f}"

        # Max concurrent positions
        positions = self.broker.get_positions()
        if len(positions) >= config.MAX_CONCURRENT_POSITIONS:
            return False, f"❌ Max concurrent positions ({config.MAX_CONCURRENT_POSITIONS}) reached"

        # Daily loss circuit breaker
        max_loss = config.DAILY_BUDGET * config.DAILY_LOSS_CIRCUIT_BREAKER_PCT
        if self.daily_pnl < -max_loss:
            self.is_halted = True
            return False, f"🛑 CIRCUIT BREAKER: Daily loss ${self.daily_pnl:.0f} exceeds limit -${max_loss:.0f}"

        return True, "✅ Trade approved"

    def register_trade(self, order: SpreadOrder):
        """Register a new trade with the risk manager."""
        self.daily_risk_used += order.max_risk
        self.trade_count += 1
        logger.info(f"Risk registered: ${order.max_risk:.0f} | Daily total: ${self.daily_risk_used:.0f}/${config.DAILY_BUDGET}")

    def register_close(self, pnl: float):
        """Register a closed trade and update stats."""
        self.daily_pnl += pnl

        if pnl <= 0:
            self.consecutive_losses += 1
            if self.consecutive_losses >= config.MAX_CONSECUTIVE_LOSSES:
                from utils.market_hours import now_et
                from datetime import timedelta
                self.paused_until = now_et() + timedelta(minutes=config.PAUSE_AFTER_LOSSES_MIN)
                logger.warning(
                    f"⏸️ {self.consecutive_losses} consecutive losses. "
                    f"Pausing for {config.PAUSE_AFTER_LOSSES_MIN} minutes."
                )
        else:
            self.consecutive_losses = 0

        # Check circuit breaker
        max_loss = config.DAILY_BUDGET * config.DAILY_LOSS_CIRCUIT_BREAKER_PCT
        if self.daily_pnl < -max_loss:
            self.is_halted = True
            logger.critical(f"🛑 CIRCUIT BREAKER TRIGGERED: Daily P&L = ${self.daily_pnl:.2f}")

    def get_stats(self):
        return {
            "daily_risk_used": round(self.daily_risk_used, 2),
            "daily_pnl": round(self.daily_pnl, 2),
            "trade_count": self.trade_count,
            "consecutive_losses": self.consecutive_losses,
            "is_halted": self.is_halted,
            "is_paused": self.paused_until is not None,
            "budget_remaining": round(config.DAILY_BUDGET - self.daily_risk_used, 2),
        }

    def reset_daily(self):
        """Reset all daily counters (call at start of each trading day)."""
        self.daily_risk_used = 0.0
        self.daily_pnl = 0.0
        self.consecutive_losses = 0
        self.paused_until = None
        self.is_halted = False
        self.trade_count = 0
        logger.info("📊 Daily risk counters reset")
