"""DNA tower game logic: income generation and triangle bonus detection."""
from __future__ import annotations

from server.game.hex_grid import Hex, neighbors
from server.game.models import DNATower, Game


def _tower_hex(t: DNATower) -> Hex:
    return Hex(t.q, t.r)


def towers_in_triangle(towers: list[DNATower]) -> set[str]:
    """Return IDs of towers that are part of a triangle (each adjacent to 2+ others).

    A triangle is three mutually adjacent towers. Any tower that is adjacent
    to at least two other towers qualifies for the 2× bonus per the spec.
    """
    hex_to_tower: dict[Hex, DNATower] = {_tower_hex(t): t for t in towers}
    bonus_ids: set[str] = set()

    for tower in towers:
        h = _tower_hex(tower)
        adjacent_tower_hexes = [n for n in neighbors(h) if n in hex_to_tower]
        # Check if any two of those adjacent towers are also adjacent to each other
        for i, a in enumerate(adjacent_tower_hexes):
            for b in adjacent_tower_hexes[i + 1:]:
                if b in neighbors(a):
                    # tower, a, and b form a triangle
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


def can_level_up(tower: DNATower, game: Game) -> bool:
    cost = tower.level_up_cost
    return cost is not None and game.dna >= cost


def level_up_tower(tower: DNATower, game: Game) -> bool:
    """Attempt to level up a tower. Returns True on success."""
    if not can_level_up(tower, game):
        return False
    game.dna -= tower.level_up_cost  # type: ignore[arg-type]
    tower.level += 1
    return True
