"""Pricing utility helpers."""


def calculate_total(prices: list[float], tax_rate: float = 0.1) -> float:
    """Calculate total order price including tax."""
    subtotal = sum(prices)
    return round(subtotal * (1.0 + tax_rate), 2)
