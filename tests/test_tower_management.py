"""Tests for DNA tower buying and leveling."""
import pytest

from server.game.models import Owner, Phase
from server.game.token_defs import make_token
from server.game.turn_engine import BuyError, UpgradeError, buy_token, upgrade_token

from tests.conftest import make_game

TOWER_DNA_COST = 10  # matches tokens.yaml dna_cost[0] for dna_tower


class TestBuyTower:
    def test_buy_tower_succeeds_in_buy_phase(self, game_buy):
        initial_count = len(game_buy.towers)
        buy_token(game_buy, "dna_tower", 1, 0)
        assert len(game_buy.towers) == initial_count + 1

    def test_buy_tower_costs_10_dna(self, game_buy):
        dna_before = game_buy.dna
        buy_token(game_buy, "dna_tower", 1, 0)
        assert game_buy.dna == dna_before - TOWER_DNA_COST

    def test_buy_tower_cost_constant_is_10(self):
        assert TOWER_DNA_COST == 10

    def test_buy_tower_new_tower_is_level_1(self, game_buy):
        buy_token(game_buy, "dna_tower", 1, 0)
        new_tower = next(t for t in game_buy.towers if (t.q, t.r) == (1, 0))
        assert new_tower.level == 1

    def test_buy_tower_placed_at_requested_hex(self, game_buy):
        buy_token(game_buy, "dna_tower", 1, 0)
        assert any(t.q == 1 and t.r == 0 for t in game_buy.towers)

    def test_buy_tower_fails_outside_buy_phase(self, game_spawn):
        with pytest.raises(BuyError, match="Not in buy phase"):
            buy_token(game_spawn, "dna_tower", 1, 0)

    def test_buy_tower_fails_in_move_phase(self):
        g = make_game(Phase.MOVE)
        with pytest.raises(BuyError, match="Not in buy phase"):
            buy_token(g, "dna_tower", 1, 0)

    def test_buy_tower_fails_with_insufficient_dna(self):
        g = make_game(Phase.BUY, dna=5)  # need 10
        with pytest.raises(BuyError, match="Not enough DNA"):
            buy_token(g, "dna_tower", 1, 0)

    def test_buy_tower_fails_outside_3_tiles_of_existing_tower(self, game_buy):
        with pytest.raises(BuyError, match="within 3 tiles"):
            buy_token(game_buy, "dna_tower", 10, 0)

    def test_buy_tower_fails_on_existing_tower_hex(self, game_buy):
        with pytest.raises(BuyError, match="occupied"):
            buy_token(game_buy, "dna_tower", 0, 0)

    def test_buy_tower_fails_on_occupied_token_hex(self, game_buy):
        game_buy.tokens.append(make_token("tank", Owner.PLAYER, 1, 0))
        with pytest.raises(BuyError, match="occupied"):
            buy_token(game_buy, "dna_tower", 1, 0)

    def test_buy_tower_exactly_3_tiles_away_succeeds(self, game_buy):
        buy_token(game_buy, "dna_tower", 3, 0)
        assert any(t.q == 3 and t.r == 0 for t in game_buy.towers)

    def test_buy_tower_4_tiles_away_fails(self, game_buy):
        with pytest.raises(BuyError, match="within 3 tiles"):
            buy_token(game_buy, "dna_tower", 4, 0)


class TestLevelUpTower:
    def test_level_up_increments_level(self, game_buy):
        tower = game_buy.towers[0]
        game_buy.dna = tower.level_up_cost + 10
        upgrade_token(game_buy, tower.id)
        assert tower.level == 2

    def test_level_up_costs_dna(self, game_buy):
        tower = game_buy.towers[0]
        cost = tower.level_up_cost  # 50 for level 1→2
        game_buy.dna = cost + 20
        dna_before = game_buy.dna
        upgrade_token(game_buy, tower.id)
        assert game_buy.dna == dna_before - cost

    def test_level_up_does_not_cost_money(self, game_buy):
        tower = game_buy.towers[0]
        game_buy.dna = tower.level_up_cost
        money_before = game_buy.money
        upgrade_token(game_buy, tower.id)
        assert game_buy.money == money_before

    def test_level_up_raises_on_insufficient_dna(self, game_buy):
        tower = game_buy.towers[0]
        game_buy.dna = tower.level_up_cost - 1
        with pytest.raises(UpgradeError, match="Not enough DNA"):
            upgrade_token(game_buy, tower.id)

    def test_level_up_does_not_change_level_on_failure(self, game_buy):
        tower = game_buy.towers[0]
        game_buy.dna = 0
        with pytest.raises(UpgradeError):
            upgrade_token(game_buy, tower.id)
        assert tower.level == 1

    def test_level_up_to_max_level_5(self, game_buy):
        tower = game_buy.towers[0]
        costs = [50, 100, 142, 191]  # levels 1→2, 2→3, 3→4, 4→5
        for cost in costs:
            game_buy.dna = cost
            upgrade_token(game_buy, tower.id)
        assert tower.level == 5

    def test_level_up_at_max_level_raises(self, game_buy):
        tower = game_buy.towers[0]
        tower.level = 5
        game_buy.dna = 999
        with pytest.raises(UpgradeError, match="max level"):
            upgrade_token(game_buy, tower.id)

    def test_level_up_at_max_level_does_not_change_level(self, game_buy):
        tower = game_buy.towers[0]
        tower.level = 5
        game_buy.dna = 999
        with pytest.raises(UpgradeError):
            upgrade_token(game_buy, tower.id)
        assert tower.level == 5

    def test_dna_income_increases_with_level(self, game_buy):
        tower = game_buy.towers[0]
        dna_l1 = tower.dna_per_turn
        game_buy.dna = tower.level_up_cost
        upgrade_token(game_buy, tower.id)
        assert tower.dna_per_turn > dna_l1

    def test_money_income_increases_with_level(self, game_buy):
        tower = game_buy.towers[0]
        money_l1 = tower.money_per_turn
        game_buy.dna = tower.level_up_cost
        upgrade_token(game_buy, tower.id)
        assert tower.money_per_turn > money_l1

    def test_level_up_adds_hp(self, game_buy):
        tower = game_buy.towers[0]
        hp_before = tower.hp
        game_buy.dna = tower.level_up_cost
        upgrade_token(game_buy, tower.id)
        assert tower.hp > hp_before

    def test_level_up_preserves_damage(self, game_buy):
        tower = game_buy.towers[0]
        tower.hp -= 3  # deal 3 damage
        damage = tower.max_hp - tower.hp
        game_buy.dna = tower.level_up_cost
        upgrade_token(game_buy, tower.id)
        assert tower.max_hp - tower.hp == damage
