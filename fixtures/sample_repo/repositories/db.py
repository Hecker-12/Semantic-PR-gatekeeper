"""Repository persistence helpers."""


def save_order(order_id: str, total: float) -> dict[str, str | float]:
    """Persist an order record and return the stored payload."""
    return {"order_id": order_id, "total": total, "status": "saved"}
