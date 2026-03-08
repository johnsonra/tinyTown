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
from server.game.models import DNATower, Game, Owner, Phase, Token, TokenType
from server.game.tokens import FACTORIES, is_token_unlocked
from server.game.towers import apply_tower_income


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _nearest_tower_distance(q: int, r: int, towers: list[DNATower]) -> int:
    if not towers:
        return 9999
    h = Hex(q, r)
    return min(distance(h, Hex(t.q, t.r)) for t in towers)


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

    `spawns` is a list of {"type": TokenType value} dicts.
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
        token_type = TokenType(spawn["type"])
        factory = FACTORIES[token_type]
        h = valid_hexes[i]
        token = factory(Owner.ENEMY, h.q, h.r)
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
    if token_id in game.moved_tokens:
        raise MoveError("Token has already moved this turn")

    dest = Hex(dest_q, dest_r)
    src = Hex(token.q, token.r)

    if distance(src, dest) > token.speed:
        raise MoveError("Destination out of movement range")
    if game.occupied_hex(dest_q, dest_r, exclude_id=token_id):
        raise MoveError("Destination occupied")
    if not token.flying and game.occupied_hex(dest_q, dest_r):
        raise MoveError("Cannot move through occupied hex")

    token.q, token.r = dest_q, dest_r
    game.moved_tokens.add(token_id)


def run_enemy_moves(game: Game) -> None:
    """Move all enemy tokens using AI, in spawn order."""
    enemies = sorted(
        [t for t in game.tokens if t.owner == Owner.ENEMY and t.is_alive()],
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
        if token.owner == Owner.PLAYER:
            # Player targets closest enemy in range
            enemies_in_range = [
                e for e in alive
                if e.owner == Owner.ENEMY
                and distance(Hex(token.q, token.r), Hex(e.q, e.r)) <= token.attack_range
                and not (e.flying and token.token_type == TokenType.SOLDIER)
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
            target = choose_target(token, game)
            if target:
                attack_pairs.append((token, target))

    # Apply all damage simultaneously
    destroyed: list[str] = []
    for attacker, target in attack_pairs:
        target.take_damage(attacker.strength)

    for token in game.tokens:
        if not token.is_alive():
            destroyed.append(token.id)
            if token.owner == Owner.ENEMY:
                game.money += token.reward

    # Remove dead tokens
    game.tokens = [t for t in game.tokens if t.is_alive()]
    return destroyed


# ---------------------------------------------------------------------------
# Phase 4: Buy
# ---------------------------------------------------------------------------

class BuyError(ValueError):
    pass


def buy_token(game: Game, token_type_str: str, dest_q: int, dest_r: int) -> str:
    """Purchase a player token and place it near a DNA tower."""
    if game.phase != Phase.BUY:
        raise BuyError("Not in buy phase")

    token_type = TokenType(token_type_str)
    if not is_token_unlocked(token_type, game.towers):
        raise BuyError(f"{token_type} is not yet unlocked")

    factory = FACTORIES[token_type]
    # Check cost
    sample = factory(Owner.PLAYER, 0, 0)
    if game.money < sample.cost:
        raise BuyError("Not enough money")

    valid = _valid_player_spawn_hexes(game)
    dest = Hex(dest_q, dest_r)
    if dest not in valid:
        raise BuyError("Must spawn within 3 tiles of a DNA tower")

    token = factory(Owner.PLAYER, dest_q, dest_r)
    game.money -= token.cost
    game.tokens.append(token)
    return token.id


TOWER_DNA_COST = 10


class TowerBuyError(ValueError):
    pass


def buy_tower(game: Game, dest_q: int, dest_r: int) -> str:
    """Purchase a new DNA tower near an existing tower during the BUY phase."""
    if game.phase != Phase.BUY:
        raise TowerBuyError("Not in buy phase")
    if game.dna < TOWER_DNA_COST:
        raise TowerBuyError(f"Not enough DNA (need {TOWER_DNA_COST})")

    dest = Hex(dest_q, dest_r)
    valid: set[Hex] = set()
    for tower in game.towers:
        for h in hexes_in_range(Hex(tower.q, tower.r), 3):
            valid.add(h)
    if dest not in valid:
        raise TowerBuyError("Must place within 3 tiles of an existing tower")
    if any(t.q == dest_q and t.r == dest_r for t in game.towers):
        raise TowerBuyError("A tower already exists here")
    if game.occupied_hex(dest_q, dest_r):
        raise TowerBuyError("Hex is occupied by a token")

    new_tower = DNATower(id=str(uuid.uuid4()), q=dest_q, r=dest_r, level=1)
    game.dna -= TOWER_DNA_COST
    game.towers.append(new_tower)
    return new_tower.id


# ---------------------------------------------------------------------------
# Phase transitions
# ---------------------------------------------------------------------------

def advance_phase(game: Game) -> Phase:
    """Move to the next phase. After BUY, apply tower income and start new turn."""
    game.moved_tokens = set()  # clear movement tracking on every phase transition
    order = [Phase.SPAWN, Phase.MOVE, Phase.ATTACK, Phase.BUY]
    idx = order.index(game.phase)
    if idx == len(order) - 1:
        apply_tower_income(game)
        game.turn += 1
        game.phase = Phase.SPAWN
    else:
        game.phase = order[idx + 1]
        if game.phase == Phase.MOVE:
            # Enemy AI moves happen when the server transitions INTO move phase
            pass  # triggered explicitly in events.py after player moves
    return game.phase
