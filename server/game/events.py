"""Socket.IO event handlers — bridge between frontend and turn engine.

Client → Server events:
  new_game          {}
  join_game         {"game_id": str}
  spawn_enemies     {"game_id": str, "spawns": [{"type": str}, ...]}
  player_move       {"game_id": str, "token_id": str, "q": int, "r": int}
  end_move_phase    {"game_id": str}   ← player signals done moving; triggers enemy moves
  end_phase         {"game_id": str}   ← advance to next phase (spawn/attack/buy)
  player_buy        {"game_id": str, "type": str, "q": int, "r": int}
  level_up_tower    {"game_id": str, "tower_id": str}

Server → Client events (emitted to the game room):
  game_state        full Game.to_dict() snapshot
  phase_change      {"phase": str}
  error             {"message": str}
"""
from __future__ import annotations

import uuid

import socketio

from server.game.db import init_db, load_game, save_game
from server.game.models import DNATower, Game, Owner, Phase
from server.game.tokens import FACTORIES, TokenType
from server.game.towers import can_level_up, level_up_tower
from server.game.turn_engine import (
    BuyError,
    MoveError,
    SpawnError,
    TowerBuyError,
    advance_phase,
    buy_token,
    buy_tower,
    move_token,
    run_attack_phase,
    run_enemy_moves,
    spawn_enemies,
)

# In-memory cache: game_id → Game (avoids hitting SQLite on every event)
_games: dict[str, Game] = {}


async def _get_game(game_id: str) -> Game | None:
    if game_id in _games:
        return _games[game_id]
    game = await load_game(game_id)
    if game:
        _games[game_id] = game
    return game


async def _save(game: Game) -> None:
    _games[game.id] = game
    await save_game(game)


def register_events(sio: socketio.AsyncServer) -> None:
    @sio.event
    async def connect(sid, environ):
        print(f"[connect] {sid}")

    @sio.event
    async def disconnect(sid):
        print(f"[disconnect] {sid}")

    # ------------------------------------------------------------------
    # new_game
    # ------------------------------------------------------------------
    @sio.on("new_game")
    async def on_new_game(sid, data=None):
        await init_db()
        game = _create_new_game(sid)
        await _save(game)
        await sio.enter_room(sid, game.id)
        await sio.emit("game_state", game.to_dict(), room=game.id)

    # ------------------------------------------------------------------
    # join_game
    # ------------------------------------------------------------------
    @sio.on("join_game")
    async def on_join_game(sid, data):
        game_id = data.get("game_id")
        game = await _get_game(game_id)
        if game is None:
            await sio.emit("error", {"message": "Game not found"}, to=sid)
            return
        await sio.enter_room(sid, game_id)
        await sio.emit("game_state", game.to_dict(), to=sid)

    # ------------------------------------------------------------------
    # spawn_enemies
    # ------------------------------------------------------------------
    @sio.on("spawn_enemies")
    async def on_spawn_enemies(sid, data):
        game = await _get_game(data["game_id"])
        if game is None:
            return
        try:
            spawn_enemies(game, data.get("spawns", []))
        except SpawnError as e:
            await sio.emit("error", {"message": str(e)}, to=sid)
            return
        await _save(game)
        await sio.emit("game_state", game.to_dict(), room=game.id)

    # ------------------------------------------------------------------
    # player_move  (individual token move)
    # ------------------------------------------------------------------
    @sio.on("player_move")
    async def on_player_move(sid, data):
        game = await _get_game(data["game_id"])
        if game is None:
            return
        try:
            move_token(game, data["token_id"], data["q"], data["r"])
        except MoveError as e:
            await sio.emit("error", {"message": str(e)}, to=sid)
            return
        await _save(game)
        await sio.emit("game_state", game.to_dict(), room=game.id)

    # ------------------------------------------------------------------
    # end_move_phase  (player done moving; advance to attack phase)
    # ------------------------------------------------------------------
    @sio.on("end_move_phase")
    async def on_end_move_phase(sid, data):
        game = await _get_game(data["game_id"])
        if game is None:
            return
        if game.phase != Phase.MOVE:
            await sio.emit("error", {"message": "Not in move phase"}, to=sid)
            return
        advance_phase(game)  # MOVE → ATTACK
        await _save(game)
        await sio.emit("game_state", game.to_dict(), room=game.id)

    # ------------------------------------------------------------------
    # end_phase  (advance: SPAWN→MOVE, ATTACK→BUY, BUY→SPAWN)
    # ------------------------------------------------------------------
    @sio.on("end_phase")
    async def on_end_phase(sid, data):
        game = await _get_game(data["game_id"])
        if game is None:
            return
        if game.phase == Phase.ATTACK:
            destroyed = run_attack_phase(game)
        advance_phase(game)
        if game.phase == Phase.MOVE:
            run_enemy_moves(game)
        await _save(game)
        await sio.emit("game_state", game.to_dict(), room=game.id)

    # ------------------------------------------------------------------
    # player_buy
    # ------------------------------------------------------------------
    @sio.on("player_buy")
    async def on_player_buy(sid, data):
        game = await _get_game(data["game_id"])
        if game is None:
            return
        try:
            buy_token(game, data["type"], data["q"], data["r"])
        except BuyError as e:
            await sio.emit("error", {"message": str(e)}, to=sid)
            return
        await _save(game)
        await sio.emit("game_state", game.to_dict(), room=game.id)

    # ------------------------------------------------------------------
    # level_up_tower
    # ------------------------------------------------------------------
    @sio.on("level_up_tower")
    async def on_level_up_tower(sid, data):
        game = await _get_game(data["game_id"])
        if game is None:
            return
        tower = next((t for t in game.towers if t.id == data["tower_id"]), None)
        if tower is None:
            await sio.emit("error", {"message": "Tower not found"}, to=sid)
            return
        if not level_up_tower(tower, game):
            await sio.emit("error", {"message": "Not enough DNA or already max level"}, to=sid)
            return
        await _save(game)
        await sio.emit("game_state", game.to_dict(), room=game.id)


    # ------------------------------------------------------------------
    # buy_tower
    # ------------------------------------------------------------------
    @sio.on("buy_tower")
    async def on_buy_tower(sid, data):
        game = await _get_game(data["game_id"])
        if game is None:
            return
        try:
            buy_tower(game, data["q"], data["r"])
        except TowerBuyError as e:
            await sio.emit("error", {"message": str(e)}, to=sid)
            return
        await _save(game)
        await sio.emit("game_state", game.to_dict(), room=game.id)


def _create_new_game(player_sid: str) -> Game:
    """Create a fresh game with starting tank + level-1 DNA tower."""
    from server.game.tokens import make_tank

    game_id = str(uuid.uuid4())
    game = Game(
        id=game_id,
        players=[player_sid],
        money=50,   # starting money
        dna=0,
        phase=Phase.SPAWN,
        turn=1,
    )

    # Starting DNA tower at origin
    tower = DNATower(id=str(uuid.uuid4()), q=0, r=0, level=1)
    game.towers.append(tower)

    # Starting tank adjacent to the tower
    from server.game.models import Owner
    tank = make_tank(Owner.PLAYER, 1, 0)
    game.tokens.append(tank)

    return game
