"""
SPX 0DTE Autonomous Credit Spread Bot — Main Controller
Runs fully autonomously during market hours. No human intervention required.
"""

import time
import threading
import logging
from datetime import datetime

import config
from utils.logger import setup_logger
from utils.market_hours import (
    is_market_open, is_trading_window, is_force_close_time,
    can_open_new_trades, now_et, today_str, time_until_close,
)
from broker.paper import PaperBroker
from broker.tradier import TradierBroker
from strategy.signals import SignalGenerator
from risk.manager import RiskManager
from monitor.positions import PositionMonitor

logger = setup_logger("SPX0DTE")


class SPXBot:
    """Autonomous SPX 0DTE credit spread trading bot."""

    def __init__(self):
        # Initialize broker
        if config.BROKER_MODE == "tradier":
            self.broker = TradierBroker()
            logger.info("🏦 Broker: Tradier (LIVE)")
        else:
            self.broker = PaperBroker()
            logger.info("📝 Broker: Paper Trading (SIMULATION)")

        # Initialize engines
        self.signals = SignalGenerator(self.broker)
        self.risk_mgr = RiskManager(self.broker)
        self.monitor = PositionMonitor(self.broker, self.risk_mgr)

        # State
        self.running = False
        self.status = "idle"
        self.last_scan_time = ""
        self.trade_log = []
        self._thread = None

    def start(self):
        """Start the autonomous trading loop in a background thread."""
        if self.running:
            logger.warning("Bot is already running")
            return

        self.running = True
        self.risk_mgr.reset_daily()
        self.status = "starting"

        logger.info("=" * 60)
        logger.info("  SPX 0DTE AUTONOMOUS BOT — STARTED")
        logger.info(f"  Mode: {'PAPER' if config.BROKER_MODE == 'paper' else 'LIVE'}")
        logger.info(f"  Max Risk/Trade: ${config.MAX_RISK_PER_TRADE}")
        logger.info(f"  Daily Budget: ${config.DAILY_BUDGET}")
        logger.info(f"  Take Profit: {config.TAKE_PROFIT_PCT*100:.0f}%")
        logger.info(f"  Spread Types: {config.SPREAD_TYPE}")
        logger.info("=" * 60)

        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop the bot gracefully. Force closes all positions."""
        logger.info("🛑 STOPPING BOT...")
        self.running = False
        self.status = "stopping"

        # Force close all positions
        actions = self.monitor.force_close_all()
        for a in actions:
            self._log_action(a)

        self.status = "stopped"
        logger.info("Bot stopped. All positions closed.")

    def _run_loop(self):
        """Main autonomous loop — runs until stopped or market closes."""
        self.status = "running"

        while self.running:
            try:
                now = now_et()

                # Check if market is open
                if not is_market_open():
                    self.status = "waiting_market"
                    logger.info(f"⏳ Market closed. Waiting... ({now.strftime('%H:%M ET')})")
                    time.sleep(60)
                    continue

                # Check if it's force-close time
                if is_force_close_time(config.TRADING_END_HOUR, config.TRADING_END_MINUTE):
                    self.status = "closing"
                    logger.info("⏰ Force-close time reached (3:50 PM ET)")
                    actions = self.monitor.force_close_all()
                    for a in actions:
                        self._log_action(a)

                    # Wait until market closes
                    self.status = "day_complete"
                    logger.info("✅ Day complete. All positions closed. Waiting for market close.")
                    remaining = time_until_close()
                    time.sleep(min(remaining + 60, 900))  # Sleep until close + 1 min
                    continue

                # Monitor existing positions (check take-profit / stop-loss)
                actions = self.monitor.check_positions()
                for a in actions:
                    self._log_action(a)

                # Try to find and execute new trades
                if can_open_new_trades(config.NO_NEW_TRADES_AFTER_HOUR, config.NO_NEW_TRADES_AFTER_MINUTE):
                    self._try_trade()
                else:
                    self.status = "monitoring_only"

                self.last_scan_time = now.strftime("%H:%M:%S ET")

                # Sleep between scans
                time.sleep(config.SCAN_INTERVAL_SECONDS)

            except Exception as e:
                logger.error(f"❌ Error in main loop: {e}", exc_info=True)
                time.sleep(30)  # Back off on error

        self.status = "stopped"

    def _try_trade(self):
        """Attempt to find and execute a trade."""
        self.status = "scanning"

        # Get signal
        signal = self.signals.get_signal()
        if signal is None:
            self.status = "running"
            return

        # Risk check
        allowed, reason = self.risk_mgr.can_trade(signal)
        if not allowed:
            logger.info(f"Trade blocked: {reason}")
            self.status = "running"
            return

        # Execute trade
        self.status = "executing"
        try:
            filled = self.broker.place_credit_spread(signal)
            self.risk_mgr.register_trade(filled)
            self._log_action({
                "type": "TRADE_OPENED",
                "reason": f"New {filled.spread_type}",
                "order": filled,
                "pnl": 0,
            })
            logger.info(
                f"✅ TRADE EXECUTED: {filled.spread_type} "
                f"${filled.short_strike}/${filled.long_strike} "
                f"Credit: ${filled.credit:.2f} Risk: ${filled.max_risk:.0f}"
            )
        except Exception as e:
            logger.error(f"❌ Trade execution failed: {e}")

        self.status = "running"

    def _log_action(self, action):
        """Log a trade action for the dashboard."""
        action["timestamp"] = now_et().strftime("%H:%M:%S ET")
        self.trade_log.append(action)
        # Keep last 100 actions
        if len(self.trade_log) > 100:
            self.trade_log = self.trade_log[-100:]

    def get_dashboard_data(self):
        """Get all data needed for the live dashboard."""
        positions = self.monitor.get_status()
        risk = self.risk_mgr.get_stats()
        broker_stats = {}
        if hasattr(self.broker, "get_daily_stats"):
            broker_stats = self.broker.get_daily_stats()

        spx_price = 0
        try:
            spx_price = self.broker.get_spx_price()
        except Exception:
            pass

        return {
            "status": self.status,
            "running": self.running,
            "mode": config.BROKER_MODE,
            "spx_price": spx_price,
            "last_scan": self.last_scan_time,
            "time": now_et().strftime("%H:%M:%S ET"),
            "date": today_str(),
            "positions": positions,
            "risk": risk,
            "broker_stats": broker_stats,
            "trade_log": self.trade_log[-20:],  # Last 20 actions
            "config": {
                "max_risk_trade": config.MAX_RISK_PER_TRADE,
                "daily_budget": config.DAILY_BUDGET,
                "take_profit": f"{config.TAKE_PROFIT_PCT*100:.0f}%",
                "spread_type": config.SPREAD_TYPE,
                "force_close": f"{config.TRADING_END_HOUR}:{config.TRADING_END_MINUTE:02d} ET",
            },
        }


# Global bot instance
bot = SPXBot()
