"""Token definition loader and factory.

Reads tokens.yaml from the project root at import time and provides:
  - TokenDef dataclass (per-level stat arrays)
  - roll_dice(expr)         DnD notation parser/roller
  - get_token_def(name)     look up a definition by token name
  - get_all_defs()          all definitions in YAML order
  - make_token(...)         create a new level-1 Token
  - apply_level_up(...)     advance a token to the next level
"""
from __future__ import annotations

import os
import random
import re
import uuid
from dataclasses import dataclass, field
from typing import Optional

import yaml


# ---------------------------------------------------------------------------
# Dice roller
# ---------------------------------------------------------------------------

_DICE_RE = re.compile(
    r"^\s*(?:(\d+)d(\d+))?\s*(?:\+\s*(\d+))?\s*$",
    re.IGNORECASE,
)


def roll_dice(expr: str | int) -> int:
    """Resolve a DnD-style HP expression to an integer.

    Accepted forms (case-insensitive, spaces ignored around +):
      "1d6"       – roll one six-sided die
      "2d6"       – roll two d6s and sum
      "1d6+4"     – roll one d6, add 4
      "10"        – fixed value 10
      10          – plain integer (passthrough)
    """
    if isinstance(expr, (int, float)):
        return int(expr)
    expr_s = str(expr).strip()
    # Pure integer string
    if expr_s.lstrip("+-").isdigit():
        return int(expr_s)
    m = _DICE_RE.match(expr_s)
    if not m:
        raise ValueError(f"Unrecognised dice expression: {expr_s!r}")
    count = int(m.group(1)) if m.group(1) else 0
    sides = int(m.group(2)) if m.group(2) else 0
    bonus = int(m.group(3)) if m.group(3) else 0
    total = sum(random.randint(1, sides) for _ in range(count)) + bonus
    return max(1, total)  # HP is always at least 1


# ---------------------------------------------------------------------------
# TokenDef
# ---------------------------------------------------------------------------

def _to_list(value, length: int) -> list:
    """Broadcast a scalar to a list of `length`, or validate an existing list."""
    if isinstance(value, list):
        if len(value) != length:
            raise ValueError(
                f"Expected list of length {length}, got {len(value)}: {value}"
            )
        return value
    return [value] * length


@dataclass
class TokenDef:
    name: str
    display_name: str
    max_level: int
    hp_per_level: list          # dice expressions or ints, one per level
    strength_per_level: list    # ints or "=hp", one per level
    speed_per_level: list[int]
    attack_range_per_level: list[int]
    cost_per_level: list[int]       # money cost; 0 for towers
    dna_cost_per_level: list[int]   # DNA cost; 0 for non-towers
    reward: int
    flying: bool
    unlock_level: int
    dna_per_turn_per_level: list[int]
    money_per_turn_per_level: list[int]
    is_tower: bool
    icon: str
    shape_per_level: list[str]
    player_color_per_level: list[str]

    def stat_at(self, attr: str, level: int):
        """Return the value of a per-level list at the given level (1-indexed)."""
        lst = getattr(self, f"{attr}_per_level")
        return lst[min(level, self.max_level) - 1]

    def to_dict(self) -> dict:
        """Serialise for the frontend (used in game_state.token_defs)."""
        return {
            "name": self.name,
            "display_name": self.display_name,
            "max_level": self.max_level,
            "cost": self.cost_per_level[0],
            "dna_cost": self.dna_cost_per_level[0],
            "unlock_level": self.unlock_level,
            "is_tower": self.is_tower,
            "flying": self.flying,
            "icon": self.icon,
            "shape_per_level": self.shape_per_level,
            "player_color_per_level": self.player_color_per_level,
            # Full per-level cost lists so the client can show upgrade costs
            "cost_per_level": self.cost_per_level,
            "dna_cost_per_level": self.dna_cost_per_level,
        }


# ---------------------------------------------------------------------------
# YAML loading
# ---------------------------------------------------------------------------

_DEFAULT_SHAPES = ["circle", "square", "triangle", "diamond", "star"]
_DEFAULT_PLAYER_COLORS = ["#4caf50", "#4fc3f7", "#9c27b0", "#ffd700", "#212121"]


def _default_shape(level_index: int) -> str:
    return _DEFAULT_SHAPES[min(level_index, len(_DEFAULT_SHAPES) - 1)]


def _default_player_color(level_index: int) -> str:
    return _DEFAULT_PLAYER_COLORS[min(level_index, len(_DEFAULT_PLAYER_COLORS) - 1)]


def _find_yaml() -> str:
    """Locate tokens.yaml — search from this file upward to project root."""
    here = os.path.dirname(__file__)
    for _ in range(5):
        candidate = os.path.join(here, "tokens.yaml")
        if os.path.isfile(candidate):
            return candidate
        here = os.path.dirname(here)
    raise FileNotFoundError("tokens.yaml not found in project tree")


def _load_defs() -> dict[str, TokenDef]:
    path = _find_yaml()
    with open(path, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)

    defs: dict[str, TokenDef] = {}
    for entry in raw["tokens"]:
        name = entry["name"]

        # Determine max_level from the longest list in the entry
        max_level = 1
        for v in entry.values():
            if isinstance(v, list):
                max_level = max(max_level, len(v))

        def norm(key, default=0):
            return _to_list(entry.get(key, default), max_level)

        hp_list = norm("hp", 1)
        str_list = norm("strength", 0)
        spd_list = norm("speed", 0)
        rng_list = norm("attack_range", 0)
        cost_list = norm("cost", 0)
        dna_cost_list = norm("dna_cost", 0)
        dna_pt_list = norm("dna_per_turn", 0)
        mon_pt_list = norm("money_per_turn", 0)

        shape_raw = entry.get("shape", None)
        color_raw = entry.get("player_color", None)
        shape_list = (
            _to_list(shape_raw, max_level) if shape_raw is not None
            else [_default_shape(i) for i in range(max_level)]
        )
        color_list = (
            _to_list(color_raw, max_level) if color_raw is not None
            else [_default_player_color(i) for i in range(max_level)]
        )

        defs[name] = TokenDef(
            name=name,
            display_name=entry.get("display_name", name),
            max_level=max_level,
            hp_per_level=hp_list,
            strength_per_level=str_list,
            speed_per_level=[int(v) for v in spd_list],
            attack_range_per_level=[int(v) for v in rng_list],
            cost_per_level=[int(v) for v in cost_list],
            dna_cost_per_level=[int(v) for v in dna_cost_list],
            reward=int(entry.get("reward", 0)),
            flying=bool(entry.get("flying", False)),
            unlock_level=int(entry.get("unlock_level", 1)),
            dna_per_turn_per_level=[int(v) for v in dna_pt_list],
            money_per_turn_per_level=[int(v) for v in mon_pt_list],
            is_tower=bool(entry.get("is_tower", False)),
            icon=str(entry.get("icon", "❓")),
            shape_per_level=[str(v) for v in shape_list],
            player_color_per_level=[str(v) for v in color_list],
        )
    return defs


_DEFS: dict[str, TokenDef] = _load_defs()


def get_token_def(name: str) -> TokenDef:
    try:
        return _DEFS[name]
    except KeyError:
        raise KeyError(f"Unknown token type: {name!r}. Available: {list(_DEFS)}")


def get_all_defs() -> list[TokenDef]:
    return list(_DEFS.values())


# ---------------------------------------------------------------------------
# Token factory
# ---------------------------------------------------------------------------

def make_token(
    name: str,
    owner,          # Owner enum
    q: int,
    r: int,
    level: int = 1,
) -> "Token":  # noqa: F821  (avoid circular import at module level)
    """Create a new Token at the specified level.

    Rolls HP for each level from 1 up to `level`, accumulating max_hp.
    Current hp starts equal to max_hp (full health at purchase).
    Strength is set from the YAML at level 1; if "=hp", it equals the
    level-1 HP roll.
    """
    from server.game.models import Token

    td = get_token_def(name)
    level = max(1, min(level, td.max_level))

    # Roll and accumulate HP across all levels up to the starting level
    max_hp = 0
    level1_hp = 0
    for lv in range(1, level + 1):
        rolled = roll_dice(td.hp_per_level[lv - 1])
        max_hp += rolled
        if lv == 1:
            level1_hp = rolled

    # Resolve strength
    str_val = td.strength_per_level[level - 1]
    if str_val == "=hp":
        strength = level1_hp
    else:
        strength = int(str_val)

    return Token(
        id=str(uuid.uuid4()),
        token_type=name,
        owner=owner,
        q=q, r=r,
        hp=max_hp,
        max_hp=max_hp,
        strength=strength,
        speed=td.speed_per_level[level - 1],
        attack_range=td.attack_range_per_level[level - 1],
        cost=td.cost_per_level[level - 1],
        reward=td.reward,
        flying=td.flying,
        level=level,
        max_level=td.max_level,
        dna_per_turn=td.dna_per_turn_per_level[level - 1],
        money_per_turn=td.money_per_turn_per_level[level - 1],
        dna_cost=td.dna_cost_per_level[level - 1],
        is_tower=td.is_tower,
    )


# ---------------------------------------------------------------------------
# Level-up helper
# ---------------------------------------------------------------------------

def apply_level_up(token: "Token") -> None:  # noqa: F821
    """Advance `token` to the next level in-place.

    Rolls the new level's HP and ADDS it to both max_hp and current hp
    (damage is preserved — no healing).  Updates all other per-level stats
    except strength when it was originally bound to "=hp".
    """
    td = get_token_def(token.token_type)
    if token.level >= td.max_level:
        raise ValueError(f"{token.token_type} is already at max level ({td.max_level})")

    token.level += 1
    lv = token.level

    # Roll and add HP
    gained_hp = roll_dice(td.hp_per_level[lv - 1])
    token.max_hp += gained_hp
    token.hp += gained_hp

    # Update non-HP stats
    token.speed = td.speed_per_level[lv - 1]
    token.attack_range = td.attack_range_per_level[lv - 1]
    token.dna_per_turn = td.dna_per_turn_per_level[lv - 1]
    token.money_per_turn = td.money_per_turn_per_level[lv - 1]
    token.dna_cost = td.dna_cost_per_level[lv - 1]
    token.cost = td.cost_per_level[lv - 1]

    # Update strength only if it's not "=hp"-bound (those keep their purchase value)
    str_val = td.strength_per_level[lv - 1]
    if str_val != "=hp":
        token.strength = int(str_val)
