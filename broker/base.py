"""Abstract broker interface for options trading."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional
from datetime import datetime


@dataclass
class OptionContract:
    symbol: str           # e.g. "SPX"
    strike: float
    option_type: str      # "put" or "call"
    expiration: str       # YYYY-MM-DD
    bid: float = 0.0
    ask: float = 0.0
    mid: float = 0.0
    delta: float = 0.0
    volume: int = 0
    open_interest: int = 0
    iv: float = 0.0


@dataclass
class SpreadOrder:
    id: str = ""
    symbol: str = "SPX"
    spread_type: str = ""   # "put_credit" or "call_credit"
    short_strike: float = 0
    long_strike: float = 0
    expiration: str = ""
    credit: float = 0.0     # Credit received per contract
    quantity: int = 1
    width: float = 0.0
    max_risk: float = 0.0
    max_profit: float = 0.0
    status: str = "pending"  # pending, filled, closed, expired
    fill_price: float = 0.0
    close_price: float = 0.0
    pnl: float = 0.0
    opened_at: str = ""
    closed_at: str = ""


@dataclass
class Position:
    order: SpreadOrder
    current_value: float = 0.0  # Current cost to close the spread
    unrealized_pnl: float = 0.0
    pnl_pct: float = 0.0       # % of max profit captured


class BrokerBase(ABC):
    """Abstract broker interface."""

    @abstractmethod
    def get_spx_price(self) -> float:
        """Get current SPX index price."""
        pass

    @abstractmethod
    def get_options_chain(self, expiration: str) -> List[OptionContract]:
        """Get SPX options chain for a specific expiration."""
        pass

    @abstractmethod
    def get_expirations(self) -> List[str]:
        """Get available SPX option expiration dates."""
        pass

    @abstractmethod
    def place_credit_spread(self, order: SpreadOrder) -> SpreadOrder:
        """Place a credit spread order. Returns filled order."""
        pass

    @abstractmethod
    def close_spread(self, position: Position) -> SpreadOrder:
        """Close an open spread position."""
        pass

    @abstractmethod
    def get_positions(self) -> List[Position]:
        """Get all open positions."""
        pass

    @abstractmethod
    def get_account_balance(self) -> float:
        """Get account buying power."""
        pass
