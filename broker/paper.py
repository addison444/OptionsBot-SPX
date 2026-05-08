"""Paper trading broker — simulates SPX 0DTE credit spread trading using yfinance data."""

import uuid
import logging
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
from typing import List
from broker.base import BrokerBase, OptionContract, SpreadOrder, Position
from utils.market_hours import now_et, today_str

logger = logging.getLogger("PaperBroker")


class PaperBroker(BrokerBase):
    """Simulates options trading with real SPX price data from yfinance."""

    def __init__(self, starting_balance=100000):
        self.balance = starting_balance
        self.positions: List[Position] = []
        self.closed_trades: List[SpreadOrder] = []
        self._spx_price_cache = (0, 0.0)  # (timestamp, price)
        self._chain_cache = {}
        logger.info(f"Paper Broker initialized | Balance: ${starting_balance:,.2f}")

    def get_spx_price(self) -> float:
        """Get current SPX price from ^GSPC (Yahoo Finance symbol for S&P 500)."""
        now = datetime.now().timestamp()
        if now - self._spx_price_cache[0] < 30:  # 30s cache
            return self._spx_price_cache[1]
        try:
            ticker = yf.Ticker("^GSPC")
            data = ticker.history(period="1d", interval="1m")
            if data is not None and not data.empty:
                price = float(data["Close"].iloc[-1])
                self._spx_price_cache = (now, price)
                return price
            # Fallback to info
            info = ticker.info
            price = info.get("regularMarketPrice", info.get("previousClose", 5500))
            self._spx_price_cache = (now, float(price))
            return float(price)
        except Exception as e:
            logger.error(f"Error getting SPX price: {e}")
            return self._spx_price_cache[1] or 5500.0

    def get_expirations(self) -> List[str]:
        """Return today as the only expiration (0DTE)."""
        return [today_str()]

    def get_options_chain(self, expiration: str) -> List[OptionContract]:
        """Generate simulated SPX options chain based on current price."""
        spx_price = self.get_spx_price()
        if spx_price <= 0:
            return []

        chain = []
        # Generate strikes around current price (every $5 from -150 to +150)
        for offset in range(-150, 155, 5):
            strike = round(spx_price + offset, 0)

            for opt_type in ["put", "call"]:
                distance = abs(strike - spx_price) / spx_price
                # Simulate IV and prices based on distance from ATM
                base_iv = 0.15 + distance * 2  # Higher IV for OTM
                
                if opt_type == "put":
                    otm = strike < spx_price
                    delta = -max(0.01, 0.50 * np.exp(-8 * max(0, spx_price - strike) / spx_price))
                else:
                    otm = strike > spx_price
                    delta = max(0.01, 0.50 * np.exp(-8 * max(0, strike - spx_price) / spx_price))

                if not otm:
                    continue  # Only OTM options for credit spreads

                # Simulate bid/ask based on delta and time remaining
                mid_price = abs(delta) * spx_price * 0.01 * (1 + np.random.uniform(-0.1, 0.1))
                mid_price = max(0.05, mid_price)
                spread_pct = 0.05 + distance * 0.5
                bid = round(max(0.05, mid_price * (1 - spread_pct / 2)), 2)
                ask = round(mid_price * (1 + spread_pct / 2), 2)

                chain.append(OptionContract(
                    symbol="SPX",
                    strike=strike,
                    option_type=opt_type,
                    expiration=expiration,
                    bid=bid,
                    ask=ask,
                    mid=round((bid + ask) / 2, 2),
                    delta=round(delta, 4),
                    volume=int(np.random.randint(100, 5000)),
                    open_interest=int(np.random.randint(500, 20000)),
                    iv=round(base_iv, 4),
                ))

        logger.info(f"Generated {len(chain)} simulated options | SPX: ${spx_price:.2f}")
        return chain

    def place_credit_spread(self, order: SpreadOrder) -> SpreadOrder:
        """Simulate placing a credit spread — fills at the credit price."""
        order.id = str(uuid.uuid4())[:8]
        order.status = "filled"
        order.fill_price = order.credit
        order.opened_at = now_et().strftime("%Y-%m-%d %H:%M:%S ET")

        # Calculate max risk
        order.width = abs(order.short_strike - order.long_strike)
        order.max_risk = (order.width * 100) - (order.credit * 100)
        order.max_profit = order.credit * 100

        # Create position
        pos = Position(
            order=order,
            current_value=order.credit,
            unrealized_pnl=0,
            pnl_pct=0,
        )
        self.positions.append(pos)
        self.balance -= order.max_risk  # Block collateral

        logger.info(
            f"📝 FILLED: {order.spread_type} ${order.short_strike}/${order.long_strike} "
            f"| Credit: ${order.credit:.2f} | Risk: ${order.max_risk:.2f} | ID: {order.id}"
        )
        return order

    def close_spread(self, position: Position) -> SpreadOrder:
        """Simulate closing a spread position."""
        order = position.order
        order.close_price = position.current_value
        order.pnl = (order.fill_price - order.close_price) * 100 * order.quantity
        order.status = "closed"
        order.closed_at = now_et().strftime("%Y-%m-%d %H:%M:%S ET")

        # Return collateral + P&L
        self.balance += order.max_risk + order.pnl

        self.positions.remove(position)
        self.closed_trades.append(order)

        emoji = "💰" if order.pnl >= 0 else "💸"
        logger.info(
            f"{emoji} CLOSED: {order.spread_type} ${order.short_strike}/${order.long_strike} "
            f"| P&L: ${order.pnl:.2f} | ID: {order.id}"
        )
        return order

    def get_positions(self) -> List[Position]:
        """Get all open positions with updated values."""
        spx_price = self.get_spx_price()
        for pos in self.positions:
            order = pos.order
            # Simulate time decay — spread value decreases over time
            time_factor = max(0, 1 - (datetime.now().hour - 9) / 7)  # Decay throughout day
            
            if order.spread_type == "put_credit":
                # Put spread value increases if SPX drops toward short strike
                distance = (spx_price - order.short_strike) / spx_price
                if distance > 0.02:  # Safely OTM
                    pos.current_value = max(0.01, order.fill_price * time_factor * 0.3)
                elif distance > 0:
                    pos.current_value = order.fill_price * (1 + (0.02 - distance) * 20)
                else:  # ITM
                    pos.current_value = min(order.width, order.fill_price + abs(distance) * spx_price * 0.5)
            else:  # call_credit
                distance = (order.short_strike - spx_price) / spx_price
                if distance > 0.02:
                    pos.current_value = max(0.01, order.fill_price * time_factor * 0.3)
                elif distance > 0:
                    pos.current_value = order.fill_price * (1 + (0.02 - distance) * 20)
                else:
                    pos.current_value = min(order.width, order.fill_price + abs(distance) * spx_price * 0.5)

            pos.current_value = round(max(0.01, pos.current_value), 2)
            pos.unrealized_pnl = round((order.fill_price - pos.current_value) * 100, 2)
            pos.pnl_pct = round(pos.unrealized_pnl / order.max_profit * 100, 1) if order.max_profit > 0 else 0

        return self.positions

    def get_account_balance(self) -> float:
        return round(self.balance, 2)

    def get_daily_stats(self):
        """Get today's trading statistics."""
        total_pnl = sum(t.pnl for t in self.closed_trades)
        wins = sum(1 for t in self.closed_trades if t.pnl > 0)
        losses = sum(1 for t in self.closed_trades if t.pnl <= 0)
        total_risk_used = sum(t.max_risk for t in self.closed_trades) + sum(p.order.max_risk for p in self.positions)

        return {
            "total_pnl": round(total_pnl, 2),
            "total_trades": len(self.closed_trades),
            "wins": wins,
            "losses": losses,
            "win_rate": round(wins / max(1, wins + losses) * 100, 1),
            "open_positions": len(self.positions),
            "risk_used": round(total_risk_used, 2),
            "balance": self.get_account_balance(),
        }
