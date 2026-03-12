"""Token helpers: YAML-driven factory and unlock logic.

All token type definitions live in tokens.yaml.  This module re-exports
the make_token factory from token_defs and provides the unlock check used
by the turn engine.
"""
from __future__ import annotations

from server.game.models import Owner, Token
from server.game.token_defs import get_token_def, make_token  # noqa: F401


def max_tower_level(towers: list[Token]) -> int:
    """Return the highest level among all tower tokens, or 0 if none exist."""
    if not towers:
        return 0
    return max(t.level for t in towers)


def is_token_unlocked(token_type: str, towers: list[Token]) -> bool:
    """Return True if the current max tower level meets the token's unlock requirement."""
    td = get_token_def(token_type)
    return max_tower_level(towers) >= td.unlock_level
