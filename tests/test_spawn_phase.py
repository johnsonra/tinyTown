"""Tests for the enemy spawn phase."""
import pytest

from server.game.hex_grid import Hex, distance
from server.game.models import Owner, Phase
from server.game.turn_engine import SpawnError, spawn_enemies

from tests.conftest import make_game


def _spawn_one(game, token_type: str):
    """Helper: spawn a single enemy of the given type and return its token."""
    ids = spawn_enemies(game, [{"type": token_type}])
    assert len(ids) == 1
    return game.get_token(ids[0])


class TestSpawnPlacement:
    def test_spawned_token_is_5_to_6_tiles_from_tower(self, game_spawn):
        token = _spawn_one(game_spawn, "tank")
        tower = game_spawn.towers[0]
        d = distance(Hex(token.q, token.r), Hex(tower.q, tower.r))
        assert 5 <= d <= 6

    def test_spawned_token_owner_is_enemy(self, game_spawn):
        token = _spawn_one(game_spawn, "tank")
        assert token.owner == Owner.ENEMY

    def test_spawned_token_not_on_occupied_hex(self, game_spawn):
        # Spawn several enemies; none should overlap
        ids = spawn_enemies(game_spawn, [{"type": "tank"}, {"type": "soldier"}])
        positions = [(game_spawn.get_token(i).q, game_spawn.get_token(i).r) for i in ids]
        assert len(positions) == len(set(positions))

    def test_spawned_token_added_to_game(self, game_spawn):
        before = len(game_spawn.tokens)
        spawn_enemies(game_spawn, [{"type": "tank"}])
        assert len(game_spawn.tokens) == before + 1


class TestSpawnTokenTypes:
    def test_spawn_tank(self, game_spawn):
        token = _spawn_one(game_spawn, "tank")
        assert token.token_type == "tank"

    def test_spawn_soldier(self, game_spawn):
        token = _spawn_one(game_spawn, "soldier")
        assert token.token_type == "soldier"

    def test_spawn_sets_spawn_order(self, game_spawn):
        ids = spawn_enemies(game_spawn, [{"type": "tank"}, {"type": "soldier"}])
        orders = [game_spawn.get_token(i).spawn_order for i in ids]
        assert orders[0] != orders[1]
        assert all(o > 0 for o in orders)

    def test_spawn_multiple_in_one_call(self, game_spawn):
        ids = spawn_enemies(game_spawn, [{"type": "tank"}, {"type": "soldier"}, {"type": "tank"}])
        assert len(ids) == 3
        # game starts with 1 tower token; 3 enemies added = 4 total
        assert len(game_spawn.tokens) == 4


class TestSpawnErrors:
    def test_spawn_outside_spawn_phase_raises(self, game_buy):
        with pytest.raises(SpawnError, match="Not in spawn phase"):
            spawn_enemies(game_buy, [{"type": "tank"}])

    def test_spawn_outside_move_phase_raises(self):
        g = make_game(Phase.MOVE)
        with pytest.raises(SpawnError, match="Not in spawn phase"):
            spawn_enemies(g, [{"type": "tank"}])

    def test_spawn_invalid_type_raises(self, game_spawn):
        with pytest.raises(Exception):
            spawn_enemies(game_spawn, [{"type": "dragon"}])
