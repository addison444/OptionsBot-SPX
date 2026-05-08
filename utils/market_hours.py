"""Market hours utilities for US options trading (ET timezone)."""

from datetime import datetime, time
import pytz

ET = pytz.timezone("US/Eastern")


def now_et():
    """Current time in Eastern Time."""
    return datetime.now(ET)


def is_market_open():
    """Check if US equity market is currently open (9:30 AM - 4:00 PM ET, Mon-Fri)."""
    now = now_et()
    if now.weekday() >= 5:  # Saturday=5, Sunday=6
        return False
    market_open = time(9, 30)
    market_close = time(16, 0)
    return market_open <= now.time() <= market_close


def is_trading_window(start_h, start_m, end_h, end_m):
    """Check if current time is within the allowed trading window."""
    now = now_et()
    if now.weekday() >= 5:
        return False
    start = time(start_h, start_m)
    end = time(end_h, end_m)
    return start <= now.time() <= end


def can_open_new_trades(no_new_h, no_new_m):
    """Check if we're still allowed to open new trades."""
    now = now_et()
    cutoff = time(no_new_h, no_new_m)
    return now.time() < cutoff and is_market_open()


def is_force_close_time(end_h, end_m):
    """Check if it's time to force close all positions."""
    now = now_et()
    close_time = time(end_h, end_m)
    return now.time() >= close_time


def time_until_close():
    """Returns seconds until market close (4:00 PM ET)."""
    now = now_et()
    close = now.replace(hour=16, minute=0, second=0, microsecond=0)
    diff = (close - now).total_seconds()
    return max(0, diff)


def today_str():
    """Today's date as string YYYY-MM-DD in ET."""
    return now_et().strftime("%Y-%m-%d")
