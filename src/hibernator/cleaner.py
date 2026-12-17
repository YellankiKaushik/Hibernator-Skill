"""Compatibility refusal for the retired permanent-deletion command."""

from .errors import ApplyRefused


def apply_production(plan: dict, *, interactive: bool) -> dict:
    """Permanent deletion is not an operation exposed by the production engine."""
    del plan, interactive
    raise ApplyRefused(
        "Permanent deletion is unavailable. Use the approved reversible staging workflow, "
        "then inspect and delete staged files manually if you choose."
    )
