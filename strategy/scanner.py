"""SPX 0DTE options chain scanner — finds tradeable options."""

import logging
from typing import List, Dict
from broker.base import BrokerBase, OptionContract
import config

logger = logging.getLogger("Scanner")


class Scanner:
    """Scans SPX 0DTE chain and filters for tradeable options."""

    def __init__(self, broker: BrokerBase):
        self.broker = broker

    def scan(self) -> Dict:
        """Scan SPX 0DTE options chain and return filtered puts and calls."""
        spx_price = self.broker.get_spx_price()
        expirations = self.broker.get_expirations()

        if not expirations:
            logger.warning("No expirations available")
            return {"puts": [], "calls": [], "spx_price": spx_price}

        # Use the nearest expiration (0DTE)
        exp = expirations[0]
        chain = self.broker.get_options_chain(exp)

        if not chain:
            logger.warning(f"Empty options chain for {exp}")
            return {"puts": [], "calls": [], "spx_price": spx_price}

        # Filter OTM options with valid bids
        puts = [c for c in chain if c.option_type == "put" and c.strike < spx_price and c.bid > 0.05]
        calls = [c for c in chain if c.option_type == "call" and c.strike > spx_price and c.bid > 0.05]

        # Sort by strike (puts descending = closer to ATM first, calls ascending)
        puts.sort(key=lambda x: -x.strike)
        calls.sort(key=lambda x: x.strike)

        logger.info(f"Scanned chain: {len(puts)} puts, {len(calls)} calls | SPX: ${spx_price:.2f} | Exp: {exp}")

        return {
            "puts": puts,
            "calls": calls,
            "spx_price": spx_price,
            "expiration": exp,
        }
