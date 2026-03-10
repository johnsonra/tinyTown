"""Game data models.

All game state is stored server-side. The frontend receives serialised
snapshots via Socket.IO 'game_state' events.
"""
from __future__ import annotations

import random
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class TokenType(str, Enum):
    TANK = "tank"
    SOLDIER = "soldier"
    AIRSHIP = "airship"
    SHARP_SHOOTER = "sharp_shooter"


class Owner(str, Enum):
    PLAYER = "player"
    ENEMY = "enemy"


@dataclass
class Token:
    id: str
    token_type: TokenType
    owner: Owner
    q: int
    r: int
    hp: int
    max_hp: int
    strength: int
    speed: int
    attack_range: int
    cost: int
    reward: int
    flying: bool = False
    spawn_order: int = 0  # used to order enemy movement

    def is_alive(self) -> bool:
        return self.hp > 0

    def take_damage(self, amount: int) -> None:
        self.hp = max(0, self.hp - amount)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.token_type.value,
            "owner": self.owner.value,
            "q": self.q,
            "r": self.r,
            "hp": self.hp,
            "max_hp": self.max_hp,
            "strength": self.strength,
            "speed": self.speed,
            "range": self.attack_range,
            "flying": self.flying,
        }


@dataclass
class DNATower:
    id: str
    q: int
    r: int
    level: int = 1

    # Per-level tables (index = level - 1)
    _DNA_PER_TURN = [5, 10, 25, 50, 80]
    _MONEY_PER_TURN = [15, 20, 30, 70, 100]
    _LEVEL_UP_COST = [50, 100, 142, 191, None]

    @property
    def dna_per_turn(self) -> int:
        return self._DNA_PER_TURN[self.level - 1]

    @property
    def money_per_turn(self) -> int:
        return self._MONEY_PER_TURN[self.level - 1]

    @property
    def level_up_cost(self) -> Optional[int]:
        return self._LEVEL_UP_COST[self.level - 1]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "q": self.q,
            "r": self.r,
            "level": self.level,
            "dna_per_turn": self.dna_per_turn,
            "money_per_turn": self.money_per_turn,
            "level_up_cost": self.level_up_cost,
        }


class Phase(str, Enum):
    SPAWN = "spawn"
    MOVE = "move"
    ATTACK = "attack"
    BUY = "buy"


@dataclass
class Game:
    id: str
    players: list[str]  # socket IDs; index 0 = human player
    tokens: list[Token] = field(default_factory=list)
    towers: list[DNATower] = field(default_factory=list)
    money: int = 0
    dna: int = 0
    phase: Phase = Phase.SPAWN
    turn: int = 1
    _spawn_counter: int = 0  # used to track enemy spawn order
    moved_tokens: set = field(default_factory=set)  # token IDs that have moved this phase

    def next_spawn_order(self) -> int:
        self._spawn_counter += 1
        return self._spawn_counter

    def get_token(self, token_id: str) -> Optional[Token]:
        return next((t for t in self.tokens if t.id == token_id), None)

    def occupied_hex(self, q: int, r: int, exclude_id: str | None = None) -> bool:
        token_occupied = any(
            t.q == q and t.r == r and t.id != exclude_id
            for t in self.tokens if t.is_alive()
        )
        tower_occupied = any(tower.q == q and tower.r == r for tower in self.towers)
        return token_occupied or tower_occupied

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "turn": self.turn,
            "phase": self.phase.value,
            "money": self.money,
            "dna": self.dna,
            "tokens": [t.to_dict() for t in self.tokens if t.is_alive()],
            "towers": [t.to_dict() for t in self.towers],
            "moved_tokens": list(self.moved_tokens),
        }
