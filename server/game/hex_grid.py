"""Axial hex-grid math.

Coordinates use the axial system (q, r). 's' is derived: s = -q - r.
All neighbor and range queries work in axial space; pixel conversion
happens only in the Phaser frontend.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator


@dataclass(frozen=True)
class Hex:
    q: int
    r: int

    @property
    def s(self) -> int:
        return -self.q - self.r

    def __add__(self, other: "Hex") -> "Hex":
        return Hex(self.q + other.q, self.r + other.r)

    def __sub__(self, other: "Hex") -> "Hex":
        return Hex(self.q - other.q, self.r - other.r)

    def __repr__(self) -> str:
        return f"Hex({self.q}, {self.r})"


# The six axial direction vectors
DIRECTIONS: list[Hex] = [
    Hex(1, 0), Hex(1, -1), Hex(0, -1),
    Hex(-1, 0), Hex(-1, 1), Hex(0, 1),
]


def neighbors(h: Hex) -> list[Hex]:
    """Return the 6 neighboring hexes."""
    return [h + d for d in DIRECTIONS]


def distance(a: Hex, b: Hex) -> int:
    """Hex grid distance between two hexes."""
    diff = a - b
    return max(abs(diff.q), abs(diff.r), abs(diff.s))


def hexes_in_range(center: Hex, n: int) -> Iterator[Hex]:
    """Yield all hexes within n steps of center (inclusive)."""
    for q in range(-n, n + 1):
        for r in range(max(-n, -q - n), min(n, -q + n) + 1):
            yield center + Hex(q, r)


def ring(center: Hex, radius: int) -> list[Hex]:
    """Return the hexes exactly `radius` steps from center."""
    if radius == 0:
        return [center]
    results: list[Hex] = []
    h = center + Hex(-radius, 0) + Hex(0, radius)  # start at one corner
    for direction in [Hex(1, -1), Hex(1, 0), Hex(0, 1),
                      Hex(-1, 1), Hex(-1, 0), Hex(0, -1)]:
        for _ in range(radius):
            results.append(h)
            h = h + direction
    return results


def hexes_in_ring_range(center: Hex, min_r: int, max_r: int) -> list[Hex]:
    """Return hexes whose distance from center is in [min_r, max_r]."""
    return [h for h in hexes_in_range(center, max_r) if distance(center, h) >= min_r]
