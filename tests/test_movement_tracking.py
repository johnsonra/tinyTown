"""Tests for per-turn movement tracking."""
import pytest

from server.game.models import Owner, Phase
from server.game.token_defs import make_token
from server.game.turn_engine import MoveError, advance_phase, move_token

from tests.conftest import make_game


class TestMovementAllowed:
    def test_token_can_move_within_speed(self, game_move):
        tank = next(t for t in game_move.tokens if not t.is_tower)
        # Tank speed=1, starts at (1,0); move one hex away from tower
        move_token(game_move, tank.id, 2, 0)
        assert tank.q == 2 and tank.r == 0

    def test_moved_tokens_recorded(self, game_move):
        tank = next(t for t in game_move.tokens if not t.is_tower)
        move_token(game_move, tank.id, 2, 0)
        assert tank.id in game_move.moved_tokens

    def test_moved_tokens_in_to_dict(self, game_move):
        tank = next(t for t in game_move.tokens if not t.is_tower)
        move_token(game_move, tank.id, 2, 0)
        d = game_move.to_dict()
        assert "moved_tokens" in d
        assert tank.id in d["moved_tokens"]

    def test_moved_tokens_empty_before_any_move(self, game_move):
        assert game_move.to_dict()["moved_tokens"] == []


class TestMovementBlocked:
    def test_second_move_same_token_raises(self, game_move):
        tank = next(t for t in game_move.tokens if not t.is_tower)
        move_token(game_move, tank.id, 2, 0)
        with pytest.raises(MoveError, match="already moved"):
            move_token(game_move, tank.id, 1, 0)

    def test_move_outside_phase_raises(self, game_spawn):
        game_spawn.tokens.append(make_token("tank", Owner.PLAYER, 1, 0))
        tank = next(t for t in game_spawn.tokens if not t.is_tower)
        with pytest.raises(MoveError, match="Not in move phase"):
            move_token(game_spawn, tank.id, 0, 0)

    def test_move_enemy_token_raises(self, game_move):
        enemy = make_token("tank", Owner.ENEMY, -2, 0)
        enemy.spawn_order = 1
        game_move.tokens.append(enemy)
        with pytest.raises(MoveError, match="Cannot move enemy tokens"):
            move_token(game_move, enemy.id, -1, 0)

    def test_move_out_of_range_raises(self, game_move):
        tank = next(t for t in game_move.tokens if not t.is_tower)  # speed=1, at (1,0)
        with pytest.raises(MoveError, match="out of movement range"):
            move_token(game_move, tank.id, 5, 0)

    def test_move_to_occupied_hex_raises(self, game_move):
        other = make_token("soldier", Owner.PLAYER, 0, 0)
        game_move.tokens.append(other)
        tank = next(t for t in game_move.tokens if not t.is_tower and t.token_type == "tank")
        with pytest.raises(MoveError, match="occupied"):
            move_token(game_move, tank.id, 0, 0)


class TestMovementResetOnPhaseChange:
    def test_moved_tokens_cleared_on_advance(self, game_move):
        tank = next(t for t in game_move.tokens if not t.is_tower)
        move_token(game_move, tank.id, 2, 0)
        assert tank.id in game_move.moved_tokens
        advance_phase(game_move)  # MOVE → ATTACK
        assert len(game_move.moved_tokens) == 0

    def test_token_can_move_again_next_turn(self, game_move):
        tank = next(t for t in game_move.tokens if not t.is_tower)
        move_token(game_move, tank.id, 2, 0)
        # Cycle through remaining phases to start a new turn
        advance_phase(game_move)  # MOVE → ATTACK
        advance_phase(game_move)  # ATTACK → BUY
        advance_phase(game_move)  # BUY → SPAWN (turn 2)
        advance_phase(game_move)  # SPAWN → MOVE
        assert game_move.phase == Phase.MOVE
        assert len(game_move.moved_tokens) == 0
        # Tank is now at (2,0); move it to (1,0) — should succeed
        move_token(game_move, tank.id, 1, 0)
        assert tank.q == 1 and tank.r == 0
