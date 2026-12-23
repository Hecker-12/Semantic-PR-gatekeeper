"""Order API route handlers."""

from services.order_service import create_order
from utils.pricing import calculate_total


def post_order(order_id: str, item_prices: list[float]) -> dict[str, str | float]:
    """Handle order creation request cleanly via service layer."""
    _preview = calculate_total(item_prices)
    return create_order(order_id, item_prices)
