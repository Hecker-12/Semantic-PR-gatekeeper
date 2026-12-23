"""Service module A with an intentional circular import."""

from services.b import helper_b


def helper_a() -> str:
    """Return a greeting that references helper_b."""
    return f"a -> {helper_b()}"
