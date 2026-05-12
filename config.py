"""
SPX 0DTE Autonomous Credit Spread Bot — Configuration
"""

# ═══════════════════════════════════════════
# TRADING PARAMETERS
# ═══════════════════════════════════════════
SYMBOL = "SPX"                        # Instrument
EXPIRATION_TYPE = "0DTE"              # Same-day expiration only

# Risk
MAX_RISK_PER_TRADE = 2500             # 10% of daily budget
DAILY_BUDGET = 25000                  # Per user request
MAX_CONCURRENT_POSITIONS = 10         # Max open spreads at once
MAX_CONSECUTIVE_LOSSES = 3            # Pause after N consecutive losses
PAUSE_AFTER_LOSSES_MIN = 30           # Minutes to pause after consecutive losses
DAILY_LOSS_CIRCUIT_BREAKER_PCT = 0.50 # Stop if daily loss exceeds 50% of budget

# Strategy
SPREAD_WIDTHS = [25]                  # Fixed $25 width as requested
SHORT_DELTA_MIN = 0.08                # Targeted 10-delta strategy
SHORT_DELTA_MAX = 0.12                # Targeted 10-delta strategy
MIN_CREDIT = 0.50                     # Institutional minimum credit
SPREAD_TYPE = "both"                  # "put", "call", or "both"

# Take Profit & Stop Loss
TAKE_PROFIT_PCT = 0.50                # Close at 50% of credit (Institutional)
STOP_LOSS_MULTIPLIER = 4.0            # Close if loss = 3x credit (Total cost = 4x credit)

# Timing (all in ET)
TRADING_START_HOUR = 9
TRADING_START_MINUTE = 35             # Don't trade in first 5 min
TRADING_END_HOUR = 15
TRADING_END_MINUTE = 50               # Force close everything by 3:50 PM
NO_NEW_TRADES_AFTER_HOUR = 15
NO_NEW_TRADES_AFTER_MINUTE = 30       # No new trades after 3:30 PM
SCAN_INTERVAL_SECONDS = 60            # How often to scan for trades
MONITOR_INTERVAL_SECONDS = 30         # How often to check positions

# ═══════════════════════════════════════════
# BROKER
# ═══════════════════════════════════════════
BROKER_MODE = "paper"                 # "paper" or "tradier"

# Tradier (fill in when ready)
TRADIER_API_KEY = ""
TRADIER_ACCOUNT_ID = ""
TRADIER_BASE_URL = "https://sandbox.tradier.com/v1"  # sandbox for paper
# Production: "https://api.tradier.com/v1"

# ═══════════════════════════════════════════
# TRADINGVIEW WEBHOOK
# ═══════════════════════════════════════════
# Secret token — must match what you set in the Pine Script "Webhook Secret" input.
# Leave empty ("") to disable authentication (not recommended in production).
TV_WEBHOOK_SECRET = "CAMBIA_ESTO"

# If True, the bot REQUIRES a valid TradingView signal before opening any trade.
# If False, the bot uses its own internal EMA-50 logic when no TV signal exists.
TV_SIGNAL_REQUIRED = False

# Maximum age (in minutes) of a TradingView signal before it is considered stale.
# If the last signal is older than this, it is ignored and the internal filter applies.
TV_SIGNAL_MAX_AGE_MINUTES = 60

# RSI thresholds used when filtering TV signals
TV_RSI_OVERBOUGHT = 70     # Avoid put spreads if RSI > this
TV_RSI_OVERSOLD   = 30     # Avoid call spreads if RSI < this

# ═══════════════════════════════════════════
# DASHBOARD
# ═══════════════════════════════════════════
DASHBOARD_HOST = "0.0.0.0"
DASHBOARD_PORT = 5000
SECRET_KEY = "spx-0dte-bot-2026"

# ═══════════════════════════════════════════
# LOGGING
# ═══════════════════════════════════════════
LOG_DIR = "logs"
LOG_LEVEL = "INFO"
