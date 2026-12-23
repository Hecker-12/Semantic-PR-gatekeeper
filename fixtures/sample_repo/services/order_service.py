"""Order business logic service."""

from repositories.db import save_order
from utils.pricing import calculate_total


def create_order(order_id: str, item_prices: list[float]) -> dict[str, str | float]:
    """Calculate total and persist a new order."""
    total = calculate_total(item_prices)
    return save_order(order_id, total)
