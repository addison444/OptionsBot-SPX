"""Tradier API broker adapter — skeleton for future live trading."""

import logging
import requests
from typing import List
from broker.base import BrokerBase, OptionContract, SpreadOrder, Position
import config

logger = logging.getLogger("TradierBroker")


class TradierBroker(BrokerBase):
    """Tradier API integration for live SPX options trading."""

    def __init__(self):
        self.api_key = config.TRADIER_API_KEY
        self.account_id = config.TRADIER_ACCOUNT_ID
        self.base_url = config.TRADIER_BASE_URL
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }
        if not self.api_key:
            logger.warning("⚠️ Tradier API key not configured. Set TRADIER_API_KEY in config.py")

    def _get(self, endpoint, params=None):
        url = f"{self.base_url}{endpoint}"
        resp = requests.get(url, headers=self.headers, params=params, timeout=10)
        resp.raise_for_status()
        return resp.json()

    def _post(self, endpoint, data=None):
        url = f"{self.base_url}{endpoint}"
        resp = requests.post(url, headers=self.headers, data=data, timeout=10)
        resp.raise_for_status()
        return resp.json()

    def get_spx_price(self) -> float:
        data = self._get("/markets/quotes", {"symbols": "$SPX.X"})
        quote = data.get("quotes", {}).get("quote", {})
        return float(quote.get("last", 0))

    def get_expirations(self) -> List[str]:
        data = self._get("/markets/options/expirations", {"symbol": "$SPX.X"})
        exps = data.get("expirations", {}).get("date", [])
        return exps if isinstance(exps, list) else [exps]

    def get_options_chain(self, expiration: str) -> List[OptionContract]:
        data = self._get("/markets/options/chains", {
            "symbol": "$SPX.X",
            "expiration": expiration,
            "greeks": "true",
        })
        options = data.get("options", {}).get("option", [])
        chain = []
        for opt in options:
            chain.append(OptionContract(
                symbol="SPX",
                strike=float(opt.get("strike", 0)),
                option_type=opt.get("option_type", "").lower(),
                expiration=expiration,
                bid=float(opt.get("bid", 0)),
                ask=float(opt.get("ask", 0)),
                mid=round((float(opt.get("bid", 0)) + float(opt.get("ask", 0))) / 2, 2),
                delta=float(opt.get("greeks", {}).get("delta", 0)),
                volume=int(opt.get("volume", 0)),
                open_interest=int(opt.get("open_interest", 0)),
                iv=float(opt.get("greeks", {}).get("mid_iv", 0)),
            ))
        return chain

    def place_credit_spread(self, order: SpreadOrder) -> SpreadOrder:
        """Place a multi-leg credit spread order via Tradier API."""
        logger.info(f"🚀 Placing Tradier order: {order.spread_type} {order.short_strike}/{order.long_strike}")
        
        # Determine legs symbols (Tradier format: OCC symbol)
        # We need to fetch the chain first if we don't have symbols, 
        # but for simplicity let's assume we can construct them or they are in OptionContract
        # Tradier OCC format: SYMBOLYYMMDD[C/P]00000000
        # For SPX, it's often $SPX.X
        
        # This is a simplified implementation. In a real scenario, we'd fetch the specific symbols.
        # But let's use the multileg endpoint.
        
        data = {
            "class": "multileg",
            "symbol": "$SPX.X",
            "type": "credit",
            "duration": "day",
            "price": f"{order.credit:.2f}",
            "option_symbol[0]": self._get_occ_symbol("$SPX.X", order.expiration, "P" if "put" in order.spread_type else "C", order.short_strike),
            "side[0]": "sell_to_open",
            "quantity[0]": str(order.quantity),
            "option_symbol[1]": self._get_occ_symbol("$SPX.X", order.expiration, "P" if "put" in order.spread_type else "C", order.long_strike),
            "side[1]": "buy_to_open",
            "quantity[1]": str(order.quantity),
        }
        
        try:
            resp = self._post(f"/accounts/{self.account_id}/orders", data=data)
            order_data = resp.get("order", {})
            order.id = str(order_data.get("id", ""))
            order.status = "open"
            logger.info(f"✅ Tradier order placed successfully. ID: {order.id}")
            return order
        except Exception as e:
            logger.error(f"❌ Failed to place Tradier order: {e}")
            raise

    def close_spread(self, position: Position) -> SpreadOrder:
        """Close an open spread position via Tradier API."""
        order = position.order
        logger.info(f"🛑 Closing Tradier position: {order.short_strike}/{order.long_strike}")
        
        data = {
            "class": "multileg",
            "symbol": "$SPX.X",
            "type": "debit",
            "duration": "day",
            "price": f"{position.current_value:.2f}",
            "option_symbol[0]": self._get_occ_symbol("$SPX.X", order.expiration, "P" if "put" in order.spread_type else "C", order.short_strike),
            "side[0]": "buy_to_close",
            "quantity[0]": str(order.quantity),
            "option_symbol[1]": self._get_occ_symbol("$SPX.X", order.expiration, "P" if "put" in order.spread_type else "C", order.long_strike),
            "side[1]": "sell_to_close",
            "quantity[1]": str(order.quantity),
        }
        
        try:
            resp = self._post(f"/accounts/{self.account_id}/orders", data=data)
            order_data = resp.get("order", {})
            order.status = "closing"
            logger.info(f"✅ Tradier close order placed. ID: {order_data.get('id')}")
            return order
        except Exception as e:
            logger.error(f"❌ Failed to close Tradier position: {e}")
            raise

    def get_positions(self) -> List[Position]:
        """Fetch open positions from Tradier and wrap them in Position objects."""
        try:
            data = self._get(f"/accounts/{self.account_id}/positions")
            positions_data = data.get("positions", {}).get("position", [])
            if not isinstance(positions_data, list):
                positions_data = [positions_data]
            
            # Note: Tradier returns individual legs. We need to group them into spreads.
            # This is complex and might require tracking our own open trades.
            # For now, let's return an empty list or a simplified version.
            logger.info(f"Fetched {len(positions_data)} individual leg positions from Tradier")
            return [] # Logic to group legs into spreads goes here
        except Exception as e:
            logger.error(f"Error fetching Tradier positions: {e}")
            return []

    def get_account_balance(self) -> float:
        """Get account total equity."""
        try:
            data = self._get(f"/accounts/{self.account_id}/balances")
            balances = data.get("balances", {})
            return float(balances.get("total_equity", 0))
        except Exception as e:
            logger.error(f"Error fetching Tradier balance: {e}")
            return 0.0

    def _get_occ_symbol(self, symbol, expiration, opt_type, strike):
        """Construct Tradier OCC symbol format."""
        # e.g. SPX240508P05200000
        clean_symbol = symbol.replace("$", "").replace(".X", "").ljust(6)
        date_str = expiration.replace("-", "")[2:] # YYMMDD
        strike_str = f"{int(strike * 1000):08d}"
        return f"{clean_symbol}{date_str}{opt_type}{strike_str}"
