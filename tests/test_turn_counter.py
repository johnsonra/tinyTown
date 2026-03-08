"""Tests for the turn counter feature."""
from server.game.models import Phase
from server.game.turn_engine import advance_phase, run_attack_phase

from tests.conftest import make_game


class TestTurnCounterInitial:
    def test_turn_starts_at_one(self):
        g = make_game()
        assert g.turn == 1

    def test_turn_in_to_dict(self):
        g = make_game()
        d = g.to_dict()
        assert "turn" in d
        assert d["turn"] == 1


class TestTurnCounterAdvance:
    def test_turn_does_not_increment_after_spawn_phase(self):
        g = make_game(Phase.SPAWN)
        advance_phase(g)
        assert g.turn == 1

    def test_turn_does_not_increment_after_move_phase(self):
        g = make_game(Phase.MOVE)
        advance_phase(g)
        assert g.turn == 1

    def test_turn_does_not_increment_after_attack_phase(self):
        g = make_game(Phase.ATTACK)
        advance_phase(g)
        assert g.turn == 1

    def test_turn_increments_after_buy_phase(self):
        g = make_game(Phase.BUY)
        advance_phase(g)
        assert g.turn == 2

    def test_turn_increments_each_full_cycle(self):
        g = make_game(Phase.SPAWN)
        for _ in range(4):
            advance_phase(g)
        assert g.turn == 2
        for _ in range(4):
            advance_phase(g)
        assert g.turn == 3

    def test_turn_reflected_in_to_dict_after_increment(self):
        g = make_game(Phase.BUY)
        advance_phase(g)
        assert g.to_dict()["turn"] == 2

    def test_phase_resets_to_spawn_after_buy(self):
        g = make_game(Phase.BUY)
        advance_phase(g)
        assert g.phase == Phase.SPAWN
