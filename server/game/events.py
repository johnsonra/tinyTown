"""Socket.IO event handlers — bridge between frontend and turn engine.

Client → Server events:
  new_game          {}
  join_game         {"game_id": str}
  spawn_enemies     {"game_id": str, "spawns": [{"type": str}, ...]}
  player_move       {"game_id": str, "token_id": str, "q": int, "r": int}
  end_move_phase    {"game_id": str}   ← player signals done moving; triggers enemy moves
  end_phase         {"game_id": str}   ← advance to next phase (spawn/attack/buy)
  player_buy        {"game_id": str, "type": str, "q": int, "r": int}
  upgrade_token     {"game_id": str, "token_id": str}

Server → Client events (emitted to the game room):
  game_state        full Game.to_dict() snapshot (includes token_defs)
  error             {"message": str}
"""
from __future__ import annotations

import uuid

import socketio

from server.game.db import init_db, load_game, save_game
from server.game.models import Game, Owner, Phase
from server.game.token_defs import make_token
from server.game.turn_engine import (
    BuyError,
    MoveError,
    SpawnError,
    UpgradeError,
    advance_phase,
    buy_token,
    move_token,
    run_attack_phase,
    run_enemy_moves,
    spawn_enemies,
    upgrade_token,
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
            run_attack_phase(game)
        advance_phase(game)
        if game.phase == Phase.MOVE:
            run_enemy_moves(game)
        await _save(game)
        await sio.emit("game_state", game.to_dict(), room=game.id)

    # ------------------------------------------------------------------
    # player_buy  (buy a combat token or a new tower)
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
    # upgrade_token  (level up any player token, including towers)
    # ------------------------------------------------------------------
    @sio.on("upgrade_token")
    async def on_upgrade_token(sid, data):
        game = await _get_game(data["game_id"])
        if game is None:
            return
        try:
            upgrade_token(game, data["token_id"])
        except UpgradeError as e:
            await sio.emit("error", {"message": str(e)}, to=sid)
            return
        await _save(game)
        await sio.emit("game_state", game.to_dict(), room=game.id)


def _create_new_game(player_sid: str) -> Game:
    """Create a fresh game with a starting tank and a level-1 DNA tower."""
    game_id = str(uuid.uuid4())
    game = Game(
        id=game_id,
        players=[player_sid],
        money=50,
        dna=0,
        phase=Phase.SPAWN,
        turn=1,
    )

    # Starting DNA tower at origin (placed directly into tokens)
    tower = make_token("dna_tower", Owner.PLAYER, 0, 0)
    game.tokens.append(tower)

    # Starting tank adjacent to the tower
    tank = make_token("tank", Owner.PLAYER, 1, 0)
    game.tokens.append(tank)

    return game
