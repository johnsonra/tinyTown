"""Game data models.

All game state is stored server-side. The frontend receives serialised
snapshots via Socket.IO 'game_state' events.

Token types are no longer an enum — they are plain strings matching the
'name' field in tokens.yaml. DNA towers are ordinary tokens with
is_tower=True, dna_per_turn > 0, and money_per_turn > 0.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Owner(str, Enum):
    PLAYER = "player"
    ENEMY = "enemy"


@dataclass
class Token:
    id: str
    token_type: str          # matches 'name' in tokens.yaml
    owner: Owner
    q: int
    r: int
    hp: int
    max_hp: int
    strength: int
    speed: int
    attack_range: int
    cost: int                # money cost (0 for towers)
    reward: int
    flying: bool = False
    spawn_order: int = 0     # used to order enemy movement
    level: int = 1
    max_level: int = 1
    dna_per_turn: int = 0
    money_per_turn: int = 0
    dna_cost: int = 0        # DNA cost to buy/upgrade to current level
    is_tower: bool = False

    def is_alive(self) -> bool:
        return self.hp > 0

    def take_damage(self, amount: int) -> None:
        self.hp = max(0, self.hp - amount)

    @property
    def level_up_cost(self) -> Optional[int]:
        """Cost (in appropriate currency) to upgrade to the next level, or None if max."""
        from server.game.token_defs import get_token_def
        if self.level >= self.max_level:
            return None
        td = get_token_def(self.token_type)
        next_level = self.level + 1
        if td.dna_cost_per_level:
            return td.dna_cost_per_level[next_level - 1]
        if td.cost_per_level:
            return td.cost_per_level[next_level - 1]
        return None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.token_type,
            "owner": self.owner.value,
            "q": self.q,
            "r": self.r,
            "hp": self.hp,
            "max_hp": self.max_hp,
            "strength": self.strength,
            "speed": self.speed,
            "range": self.attack_range,
            "flying": self.flying,
            "level": self.level,
            "max_level": self.max_level,
            "dna_per_turn": self.dna_per_turn,
            "money_per_turn": self.money_per_turn,
            "dna_cost": self.dna_cost,
            "is_tower": self.is_tower,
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
    money: int = 0
    dna: int = 0
    phase: Phase = Phase.SPAWN
    turn: int = 1
    _spawn_counter: int = 0  # used to track enemy spawn order
    moved_tokens: set = field(default_factory=set)  # token IDs that have moved this phase

    @property
    def towers(self) -> list[Token]:
        """All tokens that are structures (DNA towers, etc.)."""
        return [t for t in self.tokens if t.is_tower and t.is_alive()]

    def next_spawn_order(self) -> int:
        self._spawn_counter += 1
        return self._spawn_counter

    def get_token(self, token_id: str) -> Optional[Token]:
        return next((t for t in self.tokens if t.id == token_id), None)

    def occupied_hex(self, q: int, r: int, exclude_id: str | None = None) -> bool:
        return any(
            t.q == q and t.r == r and t.id != exclude_id
            for t in self.tokens if t.is_alive()
        )

    def to_dict(self) -> dict:
        from server.game.token_defs import get_all_defs
        return {
            "id": self.id,
            "turn": self.turn,
            "phase": self.phase.value,
            "money": self.money,
            "dna": self.dna,
            "tokens": [t.to_dict() for t in self.tokens if t.is_alive()],
            # Keep 'towers' in the serialised state for backwards-compatible clients
            "towers": [t.to_dict() for t in self.towers],
            "moved_tokens": list(self.moved_tokens),
            "token_defs": [td.to_dict() for td in get_all_defs()],
        }
