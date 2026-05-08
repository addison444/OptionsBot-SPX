"""Centralized logging setup."""

import logging
import os
from datetime import datetime
import config


def setup_logger(name="SPX0DTE"):
    """Configure and return the main logger."""
    os.makedirs(config.LOG_DIR, exist_ok=True)
    
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, config.LOG_LEVEL, logging.INFO))
    
    if logger.handlers:
        return logger
    
    fmt = logging.Formatter(
        "%(asctime)s | %(name)-16s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )
    
    # Console
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    logger.addHandler(ch)
    
    # File (daily)
    today = datetime.now().strftime("%Y-%m-%d")
    fh = logging.FileHandler(os.path.join(config.LOG_DIR, f"bot_{today}.log"))
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    
    return logger
