"""
SPX 0DTE Autonomous Credit Spread Bot — Entry Point
Starts both the bot and the dashboard server.
"""

import sys
import os

# Fix for macOS kqueue issue in Flask/Werkzeug
os.environ['EVENT_NOKQUEUE'] = '1'

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils.logger import setup_logger
from bot import bot
from dashboard.server import start_dashboard

logger = setup_logger("Main")


def main():
    logger.info("=" * 60)
    logger.info("  SPX 0DTE AUTONOMOUS CREDIT SPREAD BOT")
    logger.info("  Dashboard: http://localhost:5000")
    logger.info("  Mode: PAPER TRADING (Simulation)")
    logger.info("=" * 60)
    logger.info("")
    logger.info("  Press START in the dashboard to begin trading.")
    logger.info("  The bot will trade SPX 0DTE credit spreads autonomously.")
    logger.info("  All positions are force-closed at 3:50 PM ET.")
    logger.info("")
    logger.info("=" * 60)

    # Start dashboard (blocking — runs Flask server)
    start_dashboard()


if __name__ == "__main__":
    main()
