"""Checkout API route with an intentional layer violation."""

from repositories.db import save_order
from utils.pricing import calculate_total


def checkout(order_id: str, item_prices: list[float]) -> dict[str, str | float]:
    """Bypass the service layer by importing repositories directly."""
    total = calculate_total(item_prices)
    return save_order(order_id, total)
