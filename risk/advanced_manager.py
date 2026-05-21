"""
Advanced Risk Management Engine.
Position sizing, drawdown controls, and Kelly Criterion optimization.
"""

import logging
from typing import Optional
from dataclasses import dataclass
from datetime import datetime

logger = logging.getLogger("AdvancedRiskManager")


@dataclass
class RiskMetrics:
    """Risk metrics for a position or portfolio."""
    account_balance: float
    daily_pnl: float
    daily_trades: int
    max_risk_per_trade: float
    max_daily_loss_pct: float
    max_consecutive_losses: int
    consecutive_losses: int

    @property
    def daily_loss_pct(self) -> float:
        """Percentage of account lost today."""
        if self.account_balance <= 0:
            return 0
        return abs(self.daily_pnl) / self.account_balance if self.daily_pnl < 0 else 0

    @property
    def can_trade(self) -> bool:
        """Check if trading should be allowed."""
        if self.daily_loss_pct >= self.max_daily_loss_pct:
            logger.warning(
                f"Daily loss limit hit: {self.daily_loss_pct:.2%} >= {self.max_daily_loss_pct:.2%}"
            )
            return False
        if self.consecutive_losses >= self.max_consecutive_losses:
            logger.warning(
                f"Consecutive loss limit hit: {self.consecutive_losses} >= {self.max_consecutive_losses}"
            )
            return False
        return True


class AdvancedRiskManager:
    """
    Professional-grade risk management for options trading.
    - Position sizing via Kelly Criterion
    - Drawdown controls
    - Risk-per-trade limits
    - Streak management
    """

    def __init__(
        self,
        account_balance: float,
        max_risk_pct_per_trade: float = 0.01,  # 1% per trade
        max_daily_loss_pct: float = 0.05,       # 5% daily loss limit
        max_consecutive_losses: int = 3,
        min_contract_risk: float = 100.0
    ):
        self.account_balance = account_balance
        self.max_risk_pct = max_risk_pct_per_trade
        self.max_daily_loss_pct = max_daily_loss_pct
        self.max_consecutive_losses = max_consecutive_losses
        self.min_contract_risk = min_contract_risk

        # Tracking
        self.daily_pnl = 0.0
        self.daily_trades = 0
        self.consecutive_losses = 0
        self.last_reset = datetime.now()

    def reset_daily_stats(self) -> None:
        """Reset daily tracking at start of trading day."""
        self.daily_pnl = 0.0
        self.daily_trades = 0
        self.consecutive_losses = 0
        self.last_reset = datetime.now()
        logger.info("Daily stats reset")

    def record_trade_result(self, pnl: float) -> None:
        """Record the result of a closed trade."""
        self.daily_pnl += pnl
        self.daily_trades += 1

        if pnl < 0:
            self.consecutive_losses += 1
        else:
            self.consecutive_losses = 0

        logger.info(
            f"Trade result: PnL={pnl:+.2f} | Daily PnL={self.daily_pnl:+.2f} | "
            f"Consecutive losses: {self.consecutive_losses}"
        )

    def get_metrics(self) -> RiskMetrics:
        """Get current risk metrics snapshot."""
        return RiskMetrics(
            account_balance=self.account_balance,
            daily_pnl=self.daily_pnl,
            daily_trades=self.daily_trades,
            max_risk_per_trade=self.account_balance * self.max_risk_pct,
            max_daily_loss_pct=self.max_daily_loss_pct,
            max_consecutive_losses=self.max_consecutive_losses,
            consecutive_losses=self.consecutive_losses
        )

    def can_open_trade(self) -> bool:
        """Check if opening a new trade is allowed."""
        metrics = self.get_metrics()
        return metrics.can_trade

    def calculate_position_size(self, risk_per_contract: float, win_rate: float = 0.50) -> int:
        """
        Calculate position size using Kelly Criterion.

        Kelly% = (BP × W - L) / BP
        Where:
          - BP = Bet (risk per contract)
          - W = Win percentage
          - L = Loss percentage (1 - W)

        For SPX options with 100 multiplier.
        """
        if risk_per_contract <= 0:
            return 0

        allowed_risk = self.account_balance * self.max_risk_pct
        if allowed_risk < self.min_contract_risk:
            logger.warning(f"Account too small for position: {allowed_risk:.2f} < {self.min_contract_risk:.2f}")
            return 0

        # Kelly sizing (conservative: divide by 2 for safety)
        kelly_pct = max(0, (2 * win_rate - 1) / 2) if win_rate > 0.5 else 0.1
        kelly_pct = min(kelly_pct, 0.25)  # Cap at 25%

        max_risk_with_kelly = self.account_balance * kelly_pct
        contracts = int(max_risk_with_kelly // (risk_per_contract * 100))

        contracts = max(1, min(contracts, 10))  # Between 1 and 10 contracts
        logger.info(
            f"Position size: {contracts} contracts | Risk: ${risk_per_contract * contracts * 100:.2f} | "
            f"Kelly %: {kelly_pct:.2%}"
        )
        return contracts

    def get_max_daily_risk_remaining(self) -> float:
        """How much more we can lose today before hitting the limit."""
        metrics = self.get_metrics()
        max_allowed_loss = self.account_balance * self.max_daily_loss_pct
        return max_allowed_loss - abs(metrics.daily_pnl)

    def update_account_balance(self, new_balance: float) -> None:
        """Update account balance (from broker)."""
        old = self.account_balance
        self.account_balance = new_balance
        logger.info(f"Account balance updated: {old:.2f} → {new_balance:.2f}")
