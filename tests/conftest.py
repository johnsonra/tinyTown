"""Shared fixtures for Tiny Town tests."""
import uuid
import pytest

from server.game.models import Game, Owner, Phase
from server.game.token_defs import make_token


def new_id() -> str:
    return str(uuid.uuid4())


def make_game(phase: Phase = Phase.SPAWN, money: int = 100, dna: int = 50) -> Game:
    """Return a bare Game with one DNA tower at the origin."""
    g = Game(id=new_id(), players=["p1"], money=money, dna=dna, phase=phase)
    g.tokens.append(make_token("dna_tower", Owner.PLAYER, 0, 0))
    return g


@pytest.fixture
def game_spawn():
    return make_game(Phase.SPAWN)


@pytest.fixture
def game_move():
    g = make_game(Phase.MOVE)
    g.tokens.append(make_token("tank", Owner.PLAYER, 1, 0))
    return g


@pytest.fixture
def game_buy():
    return make_game(Phase.BUY)
