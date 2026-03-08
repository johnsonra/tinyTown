"""Enemy AI: movement and target selection.

Movement rule (from spec):
  Pick an empty hex within movement range such that:
    1. (primary)   it has a target the enemy can attack from there
    2. (secondary) it is as far as possible from all player tokens
  Break ties at random.

Targeting rule (from spec):
  Target the closest enemy (player token) in attack range.
  Tie → weakest (lowest HP). Tie → random.
"""
from __future__ import annotations

import random

from server.game.hex_grid import Hex, distance, hexes_in_range
from server.game.models import Game, Owner, Token


def _hex(t: Token) -> Hex:
    return Hex(t.q, t.r)


def _player_tokens(game: Game) -> list[Token]:
    return [t for t in game.tokens if t.owner == Owner.PLAYER and t.is_alive()]


def _enemy_tokens(game: Game) -> list[Token]:
    return [t for t in game.tokens if t.owner == Owner.ENEMY and t.is_alive()]


def _can_attack_from(attacker: Token, from_hex: Hex, target: Token) -> bool:
    """Can `attacker` attack `target` if standing at `from_hex`?"""
    if target.flying and attacker.token_type.value == "soldier":
        return False
    return distance(from_hex, _hex(target)) <= attacker.attack_range


def _has_any_target_from(attacker: Token, from_hex: Hex, players: list[Token]) -> bool:
    return any(_can_attack_from(attacker, from_hex, p) for p in players)


def _min_distance_to_players(h: Hex, players: list[Token]) -> int:
    if not players:
        return 0
    return min(distance(h, _hex(p)) for p in players)


def choose_move(enemy: Token, game: Game) -> Hex:
    """Return the best destination hex for the enemy token."""
    players = _player_tokens(game)
    current = _hex(enemy)

    # All hexes within movement range
    candidates: list[Hex] = [
        h for h in hexes_in_range(current, enemy.speed)
        if not game.occupied_hex(h.q, h.r, exclude_id=enemy.id)
    ]
    if not candidates:
        return current

    # Score each candidate: (has_target: bool, min_dist_to_players: int)
    def score(h: Hex):
        has_target = _has_any_target_from(enemy, h, players)
        min_dist = _min_distance_to_players(h, players)
        return (has_target, min_dist)

    best_score = max(score(h) for h in candidates)
    best = [h for h in candidates if score(h) == best_score]
    return random.choice(best)


def choose_target(attacker: Token, game: Game) -> Token | None:
    """Return the best player token for the attacker to target."""
    players = _player_tokens(game)
    in_range = [p for p in players if _can_attack_from(attacker, _hex(attacker), p)]
    if not in_range:
        return None

    min_dist = min(distance(_hex(attacker), _hex(p)) for p in in_range)
    closest = [p for p in in_range if distance(_hex(attacker), _hex(p)) == min_dist]

    min_hp = min(p.hp for p in closest)
    weakest = [p for p in closest if p.hp == min_hp]

    return random.choice(weakest)
