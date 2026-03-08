"""Tests for DNA tower buying and leveling."""
import uuid

import pytest

from server.game.models import DNATower, Owner, Phase
from server.game.tokens import make_tank
from server.game.towers import can_level_up, level_up_tower
from server.game.turn_engine import TOWER_DNA_COST, TowerBuyError, buy_tower

from tests.conftest import make_game


class TestBuyTower:
    def test_buy_tower_succeeds_in_buy_phase(self, game_buy):
        initial_count = len(game_buy.towers)
        buy_tower(game_buy, 1, 0)
        assert len(game_buy.towers) == initial_count + 1

    def test_buy_tower_costs_10_dna(self, game_buy):
        dna_before = game_buy.dna
        buy_tower(game_buy, 1, 0)
        assert game_buy.dna == dna_before - TOWER_DNA_COST

    def test_buy_tower_cost_constant_is_10(self):
        assert TOWER_DNA_COST == 10

    def test_buy_tower_new_tower_is_level_1(self, game_buy):
        buy_tower(game_buy, 1, 0)
        new_tower = next(t for t in game_buy.towers if (t.q, t.r) == (1, 0))
        assert new_tower.level == 1

    def test_buy_tower_placed_at_requested_hex(self, game_buy):
        buy_tower(game_buy, 1, 0)
        assert any(t.q == 1 and t.r == 0 for t in game_buy.towers)

    def test_buy_tower_fails_outside_buy_phase(self, game_spawn):
        with pytest.raises(TowerBuyError, match="Not in buy phase"):
            buy_tower(game_spawn, 1, 0)

    def test_buy_tower_fails_in_move_phase(self):
        g = make_game(Phase.MOVE)
        with pytest.raises(TowerBuyError, match="Not in buy phase"):
            buy_tower(g, 1, 0)

    def test_buy_tower_fails_with_insufficient_dna(self):
        g = make_game(Phase.BUY, dna=5)  # need 10
        with pytest.raises(TowerBuyError, match="Not enough DNA"):
            buy_tower(g, 1, 0)

    def test_buy_tower_fails_outside_3_tiles_of_existing_tower(self, game_buy):
        # Existing tower at (0,0); hex (10,0) is far away
        with pytest.raises(TowerBuyError, match="within 3 tiles"):
            buy_tower(game_buy, 10, 0)

    def test_buy_tower_fails_on_existing_tower_hex(self, game_buy):
        with pytest.raises(TowerBuyError, match="tower already exists"):
            buy_tower(game_buy, 0, 0)

    def test_buy_tower_fails_on_occupied_token_hex(self, game_buy):
        game_buy.tokens.append(make_tank(Owner.PLAYER, 1, 0))
        with pytest.raises(TowerBuyError, match="occupied by a token"):
            buy_tower(game_buy, 1, 0)

    def test_buy_tower_exactly_3_tiles_away_succeeds(self, game_buy):
        # (3,0) is exactly 3 tiles from (0,0)
        buy_tower(game_buy, 3, 0)
        assert any(t.q == 3 and t.r == 0 for t in game_buy.towers)

    def test_buy_tower_4_tiles_away_fails(self, game_buy):
        # (4,0) is 4 tiles from (0,0)
        with pytest.raises(TowerBuyError, match="within 3 tiles"):
            buy_tower(game_buy, 4, 0)


class TestLevelUpTower:
    def test_level_up_increments_level(self, game_buy):
        tower = game_buy.towers[0]
        game_buy.dna = tower.level_up_cost + 10
        level_up_tower(tower, game_buy)
        assert tower.level == 2

    def test_level_up_costs_dna(self, game_buy):
        tower = game_buy.towers[0]
        cost = tower.level_up_cost  # 50 for level 1→2
        game_buy.dna = cost + 20
        dna_before = game_buy.dna
        level_up_tower(tower, game_buy)
        assert game_buy.dna == dna_before - cost

    def test_level_up_does_not_cost_money(self, game_buy):
        tower = game_buy.towers[0]
        game_buy.dna = tower.level_up_cost
        money_before = game_buy.money
        level_up_tower(tower, game_buy)
        assert game_buy.money == money_before

    def test_level_up_returns_true_on_success(self, game_buy):
        tower = game_buy.towers[0]
        game_buy.dna = tower.level_up_cost
        assert level_up_tower(tower, game_buy) is True

    def test_level_up_returns_false_with_insufficient_dna(self, game_buy):
        tower = game_buy.towers[0]
        game_buy.dna = tower.level_up_cost - 1
        assert level_up_tower(tower, game_buy) is False

    def test_level_up_does_not_change_level_on_failure(self, game_buy):
        tower = game_buy.towers[0]
        game_buy.dna = 0
        level_up_tower(tower, game_buy)
        assert tower.level == 1

    def test_level_up_to_max_level_5(self, game_buy):
        tower = game_buy.towers[0]
        costs = [50, 100, 142, 191]  # levels 1→2, 2→3, 3→4, 4→5
        for cost in costs:
            game_buy.dna = cost
            assert level_up_tower(tower, game_buy) is True
        assert tower.level == 5

    def test_level_up_at_max_level_returns_false(self, game_buy):
        tower = game_buy.towers[0]
        tower.level = 5
        game_buy.dna = 999
        assert level_up_tower(tower, game_buy) is False

    def test_level_up_at_max_level_does_not_change_level(self, game_buy):
        tower = game_buy.towers[0]
        tower.level = 5
        game_buy.dna = 999
        level_up_tower(tower, game_buy)
        assert tower.level == 5

    def test_can_level_up_false_when_insufficient_dna(self, game_buy):
        tower = game_buy.towers[0]
        game_buy.dna = 0
        assert can_level_up(tower, game_buy) is False

    def test_can_level_up_false_at_max_level(self, game_buy):
        tower = game_buy.towers[0]
        tower.level = 5
        game_buy.dna = 999
        assert can_level_up(tower, game_buy) is False

    def test_dna_income_increases_with_level(self, game_buy):
        tower = game_buy.towers[0]
        dna_l1 = tower.dna_per_turn
        game_buy.dna = tower.level_up_cost
        level_up_tower(tower, game_buy)
        assert tower.dna_per_turn > dna_l1

    def test_money_income_increases_with_level(self, game_buy):
        tower = game_buy.towers[0]
        money_l1 = tower.money_per_turn
        game_buy.dna = tower.level_up_cost
        level_up_tower(tower, game_buy)
        assert tower.money_per_turn > money_l1
