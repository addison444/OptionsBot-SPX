"""Position monitor — watches open positions and manages exits."""

import logging
from typing import List
from broker.base import BrokerBase, Position
from risk.manager import RiskManager
from utils.market_hours import is_force_close_time
import config

logger = logging.getLogger("Monitor")


class PositionMonitor:
    """Monitors open positions and triggers take-profit, stop-loss, and force-close."""

    def __init__(self, broker: BrokerBase, risk_manager: RiskManager):
        self.broker = broker
        self.risk_manager = risk_manager

    def check_positions(self) -> List[dict]:
        """
        Check all positions and close any that hit exit criteria.
        Returns list of actions taken.
        """
        positions = self.broker.get_positions()
        actions = []

        if not positions:
            return actions

        force_close = is_force_close_time(config.TRADING_END_HOUR, config.TRADING_END_MINUTE)

        for pos in list(positions):  # Copy list since we may modify it
            order = pos.order
            credit = order.fill_price
            current = pos.current_value

            # Calculate what percentage of profit has been captured
            if credit > 0:
                profit_pct = (credit - current) / credit
            else:
                profit_pct = 0

            action = None

            # 1. FORCE CLOSE (end of day)
            if force_close:
                action = {
                    "type": "FORCE_CLOSE",
                    "reason": f"⏰ End-of-day force close (3:50 PM ET)",
                    "order": order,
                }

            # 2. TAKE PROFIT (75% of credit captured)
            elif profit_pct >= config.TAKE_PROFIT_PCT:
                action = {
                    "type": "TAKE_PROFIT",
                    "reason": f"🎯 Take-profit hit: {profit_pct*100:.0f}% captured (target: {config.TAKE_PROFIT_PCT*100:.0f}%)",
                    "order": order,
                }

            # 3. STOP LOSS (spread doubled in value)
            elif current >= credit * config.STOP_LOSS_MULTIPLIER:
                action = {
                    "type": "STOP_LOSS",
                    "reason": f"🛑 Stop-loss: spread at ${current:.2f} ({config.STOP_LOSS_MULTIPLIER}x credit ${credit:.2f})",
                    "order": order,
                }

            if action:
                # Execute close
                try:
                    closed = self.broker.close_spread(pos)
                    action["pnl"] = closed.pnl
                    self.risk_manager.register_close(closed.pnl)
                    logger.info(f"{action['reason']} | P&L: ${closed.pnl:.2f}")
                except Exception as e:
                    action["error"] = str(e)
                    logger.error(f"Error closing position {order.id}: {e}")

                actions.append(action)

        return actions

    def force_close_all(self) -> List[dict]:
        """Force close ALL open positions immediately."""
        positions = self.broker.get_positions()
        actions = []

        for pos in list(positions):
            try:
                closed = self.broker.close_spread(pos)
                self.risk_manager.register_close(closed.pnl)
                actions.append({
                    "type": "FORCE_CLOSE",
                    "reason": "Emergency force close",
                    "pnl": closed.pnl,
                    "order": closed,
                })
                logger.info(f"🚨 Force closed {closed.spread_type} ${closed.short_strike}/${closed.long_strike} | P&L: ${closed.pnl:.2f}")
            except Exception as e:
                logger.error(f"Error force closing: {e}")
                actions.append({"type": "ERROR", "error": str(e)})

        return actions

    def get_status(self) -> dict:
        """Get current monitoring status."""
        positions = self.broker.get_positions()
        return {
            "open_count": len(positions),
            "positions": [
                {
                    "id": p.order.id,
                    "type": p.order.spread_type,
                    "strikes": f"${p.order.short_strike}/${p.order.long_strike}",
                    "credit": p.order.fill_price,
                    "current": p.current_value,
                    "pnl": p.unrealized_pnl,
                    "pnl_pct": p.pnl_pct,
                }
                for p in positions
            ],
        }
