"""Turn engine: orchestrates the four phases of each turn.

Phase order per spec:
  1. SPAWN  – player chooses enemy combatants to spawn
  2. MOVE   – player moves their tokens, then enemy AI moves in spawn order
  3. ATTACK – simultaneous targeting + damage; rewards awarded on kill
  4. BUY    – player purchases new tokens near a DNA tower

After the BUY phase completes, tower income is applied and turn advances.
"""
from __future__ import annotations

import random
import uuid

from server.game.enemy_ai import choose_move, choose_target
from server.game.hex_grid import Hex, distance, hexes_in_range
from server.game.models import Game, Owner, Phase, Token
from server.game.token_defs import apply_level_up, get_token_def, make_token
from server.game.tokens import is_token_unlocked
from server.game.towers import apply_tower_income


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _valid_enemy_spawn_hexes(game: Game) -> list[Hex]:
    """Hexes that are 5–6 tiles from any DNA tower and unoccupied."""
    candidates: set[Hex] = set()
    for tower in game.towers:
        center = Hex(tower.q, tower.r)
        for h in hexes_in_range(center, 6):
            d = distance(center, h)
            if 5 <= d <= 6:
                candidates.add(h)
    return [
        h for h in candidates
        if not game.occupied_hex(h.q, h.r)
    ]


def _valid_player_spawn_hexes(game: Game) -> list[Hex]:
    """Hexes within 3 tiles of any DNA tower and unoccupied."""
    candidates: set[Hex] = set()
    for tower in game.towers:
        center = Hex(tower.q, tower.r)
        for h in hexes_in_range(center, 3):
            candidates.add(h)
    return [h for h in candidates if not game.occupied_hex(h.q, h.r)]


# ---------------------------------------------------------------------------
# Phase 1: Spawn
# ---------------------------------------------------------------------------

class SpawnError(ValueError):
    pass


def spawn_enemies(game: Game, spawns: list[dict]) -> list[str]:
    """Spawn enemy tokens chosen by the player.

    `spawns` is a list of {"type": token name string} dicts.
    Returns the list of new token IDs.
    """
    if game.phase != Phase.SPAWN:
        raise SpawnError("Not in spawn phase")

    valid_hexes = _valid_enemy_spawn_hexes(game)
    if len(spawns) > len(valid_hexes):
        raise SpawnError("Not enough valid spawn positions")

    random.shuffle(valid_hexes)
    new_ids: list[str] = []
    for i, spawn in enumerate(spawns):
        token_type = spawn["type"]
        h = valid_hexes[i]
        token = make_token(token_type, Owner.ENEMY, h.q, h.r)
        token.spawn_order = game.next_spawn_order()
        game.tokens.append(token)
        new_ids.append(token.id)

    return new_ids


# ---------------------------------------------------------------------------
# Phase 2: Move
# ---------------------------------------------------------------------------

class MoveError(ValueError):
    pass


def move_token(game: Game, token_id: str, dest_q: int, dest_r: int) -> None:
    """Move a player token to the given destination (player-controlled)."""
    if game.phase != Phase.MOVE:
        raise MoveError("Not in move phase")

    token = game.get_token(token_id)
    if token is None or not token.is_alive():
        raise MoveError("Token not found")
    if token.owner != Owner.PLAYER:
        raise MoveError("Cannot move enemy tokens")
    if token.is_tower:
        raise MoveError("Towers cannot move")
    if token_id in game.moved_tokens:
        raise MoveError("Token has already moved this turn")

    dest = Hex(dest_q, dest_r)
    src = Hex(token.q, token.r)

    if distance(src, dest) > token.speed:
        raise MoveError("Destination out of movement range")
    if game.occupied_hex(dest_q, dest_r, exclude_id=token_id):
        raise MoveError("Destination occupied")

    token.q, token.r = dest_q, dest_r
    game.moved_tokens.add(token_id)


def run_enemy_moves(game: Game) -> None:
    """Move all enemy tokens using AI, in spawn order."""
    enemies = sorted(
        [t for t in game.tokens if t.owner == Owner.ENEMY and t.is_alive() and not t.is_tower],
        key=lambda t: t.spawn_order,
    )
    for enemy in enemies:
        dest = choose_move(enemy, game)
        enemy.q, enemy.r = dest.q, dest.r


# ---------------------------------------------------------------------------
# Phase 3: Attack
# ---------------------------------------------------------------------------

def run_attack_phase(game: Game) -> list[str]:
    """Resolve simultaneous combat. Returns IDs of destroyed tokens."""
    if game.phase != Phase.ATTACK:
        raise ValueError("Not in attack phase")

    alive = [t for t in game.tokens if t.is_alive()]

    # Collect (attacker, target) pairs before applying any damage
    attack_pairs: list[tuple[Token, Token]] = []
    for token in alive:
        if token.is_tower:
            continue  # towers don't attack

        if token.owner == Owner.PLAYER:
            # Player tokens target closest enemy in range (including enemy towers)
            enemies_in_range = [
                e for e in alive
                if e.owner == Owner.ENEMY
                and distance(Hex(token.q, token.r), Hex(e.q, e.r)) <= token.attack_range
                and not (e.flying and token.token_type == "soldier")
            ]
            if enemies_in_range:
                target = min(
                    enemies_in_range,
                    key=lambda e: (
                        distance(Hex(token.q, token.r), Hex(e.q, e.r)),
                        e.hp,
                        random.random(),
                    ),
                )
                attack_pairs.append((token, target))
        else:
            # Enemy tokens — AI chooses target (includes player towers)
            target = choose_target(token, game)
            if target:
                attack_pairs.append((token, target))

    # Apply all damage simultaneously
    for attacker, target in attack_pairs:
        target.take_damage(attacker.strength)

    # Collect destroyed tokens and award rewards
    destroyed: list[str] = []
    for token in game.tokens:
        if not token.is_alive():
            destroyed.append(token.id)
            if token.owner == Owner.ENEMY:
                game.money += token.reward

    # Remove dead tokens (towers too — if a tower dies it's gone)
    game.tokens = [t for t in game.tokens if t.is_alive()]
    return destroyed


# ---------------------------------------------------------------------------
# Phase 4: Buy
# ---------------------------------------------------------------------------

class BuyError(ValueError):
    pass


def buy_token(game: Game, token_type_str: str, dest_q: int, dest_r: int) -> str:
    """Purchase a player token (combat unit or tower) and place it on the map.

    Towers are identified by is_tower=True in their TokenDef and are paid
    for with DNA.  All other tokens are paid for with money.
    """
    if game.phase != Phase.BUY:
        raise BuyError("Not in buy phase")

    if not is_token_unlocked(token_type_str, game.towers):
        raise BuyError(f"{token_type_str} is not yet unlocked")

    td = get_token_def(token_type_str)

    if td.is_tower:
        # Towers must be placed within 3 tiles of an existing tower
        cost = td.dna_cost_per_level[0]
        if game.dna < cost:
            raise BuyError(f"Not enough DNA (need {cost})")

        valid: set[Hex] = set()
        for tower in game.towers:
            for h in hexes_in_range(Hex(tower.q, tower.r), 3):
                valid.add(h)
        dest = Hex(dest_q, dest_r)
        if dest not in valid:
            raise BuyError("Must place within 3 tiles of an existing tower")
        if game.occupied_hex(dest_q, dest_r):
            raise BuyError("Hex is occupied")

        token = make_token(token_type_str, Owner.PLAYER, dest_q, dest_r)
        game.dna -= cost
    else:
        cost = td.cost_per_level[0]
        if game.money < cost:
            raise BuyError("Not enough money")

        valid_hexes = _valid_player_spawn_hexes(game)
        dest = Hex(dest_q, dest_r)
        if dest not in valid_hexes:
            raise BuyError("Must spawn within 3 tiles of a DNA tower")

        token = make_token(token_type_str, Owner.PLAYER, dest_q, dest_r)
        game.money -= cost

    game.tokens.append(token)
    return token.id


class UpgradeError(ValueError):
    pass


def upgrade_token(game: Game, token_id: str) -> None:
    """Upgrade a player token to the next level during the BUY phase.

    Pays the appropriate cost (DNA for towers, money for others),
    then calls apply_level_up() to increment the level and add HP.
    """
    if game.phase != Phase.BUY:
        raise UpgradeError("Not in buy phase")

    token = game.get_token(token_id)
    if token is None or not token.is_alive():
        raise UpgradeError("Token not found")
    if token.owner != Owner.PLAYER:
        raise UpgradeError("Can only upgrade player tokens")

    cost = token.level_up_cost
    if cost is None:
        raise UpgradeError(f"{token.token_type} is already at max level")

    if token.is_tower:
        if game.dna < cost:
            raise UpgradeError(f"Not enough DNA (need {cost})")
        game.dna -= cost
    else:
        if game.money < cost:
            raise UpgradeError(f"Not enough money (need {cost})")
        game.money -= cost

    apply_level_up(token)


# ---------------------------------------------------------------------------
# Phase transitions
# ---------------------------------------------------------------------------

def advance_phase(game: Game) -> Phase:
    """Move to the next phase. After BUY, apply tower income and start new turn."""
    game.moved_tokens = set()
    order = [Phase.SPAWN, Phase.MOVE, Phase.ATTACK, Phase.BUY]
    idx = order.index(game.phase)
    if idx == len(order) - 1:
        apply_tower_income(game)
        game.turn += 1
        game.phase = Phase.SPAWN
    else:
        game.phase = order[idx + 1]
    return game.phase
