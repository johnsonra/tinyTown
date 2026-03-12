"""Enemy AI: movement and target selection.

Movement rule:
  1. Pick a move target using targeting rules (closest player token;
     tie-break by weakest HP; tie-break randomly).
  2. Score each reachable empty hex as a 3-tuple (maximised):
       (safe_attack, can_attack, -dist_to_target)
     where:
       safe_attack  = True if enemy can attack the target from there AND
                      the target cannot attack the enemy in return.
       can_attack   = True if enemy can attack the target from there.
       -dist        = negative distance to the target (closer is better).
  3. Choose randomly among all hexes tied at the best score.

Targeting rule (move and attack phase):
  Closest player token in range; tie → weakest HP; tie → random.
  Towers are valid targets (is_tower=True tokens are still owned by PLAYER).
"""
from __future__ import annotations

import random

from server.game.hex_grid import Hex, distance, hexes_in_range
from server.game.models import Game, Owner, Token


def _hex(t: Token) -> Hex:
    return Hex(t.q, t.r)


def _player_tokens(game: Game) -> list[Token]:
    """All living player-owned tokens (including towers)."""
    return [t for t in game.tokens if t.owner == Owner.PLAYER and t.is_alive()]


def _enemy_tokens(game: Game) -> list[Token]:
    return [t for t in game.tokens if t.owner == Owner.ENEMY and t.is_alive()]


def _can_attack_from(attacker: Token, from_hex: Hex, target: Token) -> bool:
    """True if `attacker` can attack `target` when standing at `from_hex`."""
    if target.flying and attacker.token_type == "soldier":
        return False
    return distance(from_hex, _hex(target)) <= attacker.attack_range


def _target_can_retaliate(target: Token, enemy: Token, enemy_at: Hex) -> bool:
    """True if `target` could attack `enemy` (placed at `enemy_at`) on its turn."""
    if target.is_tower:
        return False  # towers don't attack
    if enemy.flying and target.token_type == "soldier":
        return False
    return distance(_hex(target), enemy_at) <= target.attack_range


def _pick_move_target(enemy: Token, players: list[Token]) -> Token | None:
    """Choose which player token this enemy will chase (targeting rules)."""
    if not players:
        return None
    min_dist = min(distance(_hex(enemy), _hex(p)) for p in players)
    closest = [p for p in players if distance(_hex(enemy), _hex(p)) == min_dist]
    min_hp = min(p.hp for p in closest)
    weakest = [p for p in closest if p.hp == min_hp]
    return random.choice(weakest)


def choose_move(enemy: Token, game: Game) -> Hex:
    """Return the best destination hex for the enemy token."""
    players = _player_tokens(game)
    current = _hex(enemy)

    if not players:
        return current

    target = _pick_move_target(enemy, players)
    target_hex = _hex(target)

    # All hexes reachable this turn (including staying put)
    candidates: list[Hex] = [
        h for h in hexes_in_range(current, enemy.speed)
        if not game.occupied_hex(h.q, h.r, exclude_id=enemy.id)
    ]
    if not candidates:
        return current

    def score(h: Hex) -> tuple:
        can_atk = _can_attack_from(enemy, h, target)
        safe = can_atk and not _target_can_retaliate(target, enemy, h)
        dist = distance(h, target_hex)
        return (safe, can_atk, -dist)

    best_score = max(score(h) for h in candidates)
    best = [h for h in candidates if score(h) == best_score]
    return random.choice(best)


def choose_target(attacker: Token, game: Game) -> Token | None:
    """Return the best player token for the attacker to target (includes towers)."""
    players = _player_tokens(game)
    in_range = [p for p in players if _can_attack_from(attacker, _hex(attacker), p)]
    if not in_range:
        return None

    min_dist = min(distance(_hex(attacker), _hex(p)) for p in in_range)
    closest = [p for p in in_range if distance(_hex(attacker), _hex(p)) == min_dist]

    min_hp = min(p.hp for p in closest)
    weakest = [p for p in closest if p.hp == min_hp]

    return random.choice(weakest)
