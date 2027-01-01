"""
Orders and fills.

An order is an instruction ("buy 12.5 shares of SPY at today's close");
a fill is what actually happened (the price and costs). Keeping them
separate is how real systems work: an order can be rejected or filled at
a worse price than expected, and the ledger must show both.
"""

from dataclasses import dataclass
from enum import Enum


class Side(str, Enum):
    BUY = "buy"
    SELL = "sell"


class OrderStatus(str, Enum):
    NEW = "new"
    FILLED = "filled"
    REJECTED = "rejected"


@dataclass(frozen=True)
class Order:
    """A market-on-close order for a number of shares (fractions allowed)."""

    order_id: str
    date: str
    symbol: str
    side: Side
    quantity: float          # always positive; the side gives the direction
    order_type: str = "MOC"  # market on close

    def __post_init__(self):
        if self.quantity <= 0:
            raise ValueError("Order quantity must be positive.")

    @property
    def signed_quantity(self) -> float:
        return self.quantity if self.side == Side.BUY else -self.quantity


@dataclass(frozen=True)
class Fill:
    """The execution of an order."""

    order_id: str
    date: str
    symbol: str
    signed_quantity: float
    price: float             # execution price, including slippage
    commission: float        # cash paid as a fee
    slippage_cost: float     # cash lost to the worse price, for reporting
