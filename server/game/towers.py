"""DNA tower game logic: income generation and triangle bonus detection.

Towers are now ordinary Token objects (is_tower=True) stored in game.tokens.
game.towers is a computed property that filters them out.
"""
from __future__ import annotations

from server.game.hex_grid import Hex, neighbors
from server.game.models import Game, Token


def _tower_hex(t: Token) -> Hex:
    return Hex(t.q, t.r)


def towers_in_triangle(towers: list[Token]) -> set[str]:
    """Return IDs of towers that are part of a triangle (each adjacent to 2+ others).

    A triangle is three mutually adjacent towers. Any tower that is adjacent
    to at least two other towers qualifies for the 2× bonus per the spec.
    """
    hex_to_tower: dict[Hex, Token] = {_tower_hex(t): t for t in towers}
    bonus_ids: set[str] = set()

    for tower in towers:
        h = _tower_hex(tower)
        adjacent_tower_hexes = [n for n in neighbors(h) if n in hex_to_tower]
        for i, a in enumerate(adjacent_tower_hexes):
            for b in adjacent_tower_hexes[i + 1:]:
                if b in neighbors(a):
                    bonus_ids.add(tower.id)
                    bonus_ids.add(hex_to_tower[a].id)
                    bonus_ids.add(hex_to_tower[b].id)

    return bonus_ids


def apply_tower_income(game: Game) -> None:
    """Add DNA and money from all towers (with triangle bonus) to the game."""
    bonus_ids = towers_in_triangle(game.towers)
    for tower in game.towers:
        multiplier = 2 if tower.id in bonus_ids else 1
        game.dna += tower.dna_per_turn * multiplier
        game.money += tower.money_per_turn * multiplier
