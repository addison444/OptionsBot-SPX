"""
Thread-safe store for the latest TradingView webhook signal.
The bot reads from here before deciding to open a trade.
"""

import threading
import logging
from typing import Optional
from datetime import datetime, timezone

logger = logging.getLogger("TVSignalStore")

_lock = threading.Lock()

_latest: Optional[dict] = None   # last valid signal received


def update(signal: dict) -> None:
    """Store the latest signal received from TradingView."""
    global _latest
    signal["received_at"] = datetime.now(timezone.utc).isoformat()
    with _lock:
        _latest = signal
    logger.info(
        f"[TradingView] Signal updated → action={signal.get('action')} "
        f"price={signal.get('price')} trend={signal.get('trend')} "
        f"rsi={signal.get('rsi')} above_ema50={signal.get('above_ema50')}"
    )


def get() -> Optional[dict]:
    """Return the latest signal, or None if none received yet."""
    with _lock:
        return dict(_latest) if _latest else None


def clear() -> None:
    """Clear the stored signal (useful for testing)."""
    global _latest
    with _lock:
        _latest = None
