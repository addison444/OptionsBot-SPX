"""
Earnings IV Crush Autonomous Bot — Main Controller
Coordinador de las 4 fases: Screener, Técnico, Optimizer, Exit Planner.
"""

import logging
import time
import threading
from datetime import datetime

import config
from utils.logger import setup_logger
from engines.screener import Screener
from engines.technical import TechnicalAnalyst
from engines.optimizer import AutoOptimizer
from engines.exit_planner import ExitPlanner
from utils.data_fetcher import DataFetcher

logger = setup_logger("IV_Crush")

class IVCrushBot:
    """Orchestrator for the Earnings IV Crush strategy."""

    def __init__(self):
        self.fetcher = DataFetcher()
        self.screener = Screener(self.fetcher)
        self.analyst = TechnicalAnalyst()
        self.optimizer = AutoOptimizer()
        self.planner = ExitPlanner()
        
        self.running = False
        self.status = "idle"
        self.symbols = ["AAPL", "TSLA", "NVDA", "AMD", "MSFT", "GOOGL", "AMZN", "META"] # Example list
        self.results = {}
        self._thread = None

    def start(self):
        """Start the autonomous scanning loop."""
        if self.running:
            return
        self.running = True
        self.status = "running"
        logger.info("🚀 IV Crush Bot Started")
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop the bot."""
        self.running = False
        self.status = "stopped"
        logger.info("🛑 IV Crush Bot Stopped")

    def _run_loop(self):
        """Main loop that scans symbols for IV Crush opportunities."""
        while self.running:
            for symbol in self.symbols:
                if not self.running: break
                try:
                    self._process_symbol(symbol)
                except Exception as e:
                    logger.error(f"Error processing {symbol}: {e}")
                time.sleep(5) # Delay between symbols
            
            logger.info("✅ Cycle complete. Waiting 1 hour for next scan.")
            time.sleep(3600) # Scan every hour

    def _process_symbol(self, symbol):
        """Run the 4-phase protocol for a single symbol."""
        logger.info(f"🔍 Checking {symbol}...")
        self.status = f"scanning_{symbol}"

        # FASE 1: SCREENER
        screen_res = self.screener.validate(symbol)
        if not screen_res["passed"]:
            logger.info(f"⏭️ {symbol} failed screener: {screen_res['passed_count']}/4 criteria")
            self.results[symbol] = {"status": "failed_screener", "details": screen_res}
            return

        # FASE 2: TÉCNICO
        data = screen_res["data"]
        tech_res = self.analyst.analyze(data["prices"], data["info"]["price"], symbol)
        if tech_res["support_level"] is None:
            logger.info(f"⏭️ {symbol} failed technical: No support found")
            return

        # FASE 3: OPTIMIZER
        opt_res = self.optimizer.optimize(
            data["options_chain"], 
            data["info"]["price"], 
            tech_res["support_level"]
        )
        if not opt_res["spreads"]:
            logger.info(f"⏭️ {symbol} failed optimizer: No profitable spreads found")
            return

        # FASE 4: EXIT PLANNER (for the best spread)
        best_spread = opt_res["spreads"][0]
        # Wrap it back for the evaluator if needed, or just generate plan
        plan = self.planner.generate_plan(
            {"spread_data": best_spread, "pop": best_spread["pop"], "score": best_spread["score"]},
            screen_res,
            tech_res
        )

        logger.info(f"🎯 OPPORTUNITY FOUND: {symbol} - {best_spread['name']}")
        self.results[symbol] = {
            "status": "approved",
            "plan": plan,
            "timestamp": datetime.now().strftime("%H:%M:%S")
        }

    def get_summary(self):
        """Return summary of found opportunities."""
        return {
            "status": self.status,
            "running": self.running,
            "opportunities": [res for res in self.results.values() if res["status"] == "approved"]
        }

# Global instance
iv_bot = IVCrushBot()
