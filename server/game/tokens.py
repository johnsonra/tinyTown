"""Token factory functions.

Each function rolls HP (where applicable) and returns a fully initialised Token.
Strength is always set equal to the rolled max HP.
"""
from __future__ import annotations

import random
import uuid

from server.game.models import DNATower, Owner, Token, TokenType


def _roll(sides: int) -> int:
    return random.randint(1, sides)


def make_tank(owner: Owner, q: int, r: int) -> Token:
    hp = _roll(6)
    return Token(
        id=str(uuid.uuid4()),
        token_type=TokenType.TANK,
        owner=owner,
        q=q, r=r,
        hp=hp, max_hp=hp,
        strength=hp,
        speed=1,
        attack_range=3,
        cost=20,
        reward=10,
    )


def make_soldier(owner: Owner, q: int, r: int) -> Token:
    hp = _roll(4)
    return Token(
        id=str(uuid.uuid4()),
        token_type=TokenType.SOLDIER,
        owner=owner,
        q=q, r=r,
        hp=hp, max_hp=hp,
        strength=hp,
        speed=2,
        attack_range=1,
        cost=15,
        reward=5,
    )


def make_airship(owner: Owner, q: int, r: int) -> Token:
    return Token(
        id=str(uuid.uuid4()),
        token_type=TokenType.AIRSHIP,
        owner=owner,
        q=q, r=r,
        hp=20, max_hp=20,
        strength=20,
        speed=3,
        attack_range=3,
        cost=47,
        reward=30,
        flying=True,
    )


def make_sharp_shooter(owner: Owner, q: int, r: int) -> Token:
    hp = _roll(12)
    return Token(
        id=str(uuid.uuid4()),
        token_type=TokenType.SHARP_SHOOTER,
        owner=owner,
        q=q, r=r,
        hp=hp, max_hp=hp,
        strength=hp,
        speed=5,
        attack_range=10,
        cost=100,
        reward=60,
    )


# Map token type → factory
FACTORIES = {
    TokenType.TANK: make_tank,
    TokenType.SOLDIER: make_soldier,
    TokenType.AIRSHIP: make_airship,
    TokenType.SHARP_SHOOTER: make_sharp_shooter,
}

TOKEN_UNLOCK_LEVEL = {
    TokenType.TANK: 1,
    TokenType.SOLDIER: 1,
    TokenType.AIRSHIP: 4,
    TokenType.SHARP_SHOOTER: 5,
}


def max_dna_tower_level(towers: list[DNATower]) -> int:
    if not towers:
        return 0
    return max(t.level for t in towers)


def is_token_unlocked(token_type: TokenType, towers: list[DNATower]) -> bool:
    return max_dna_tower_level(towers) >= TOKEN_UNLOCK_LEVEL[token_type]
