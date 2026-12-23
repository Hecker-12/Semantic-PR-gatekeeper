"""Service module B with an intentional circular import."""

from services.a import helper_a


def helper_b() -> str:
    """Return a greeting that references helper_a."""
    return f"b -> {helper_a()}"
