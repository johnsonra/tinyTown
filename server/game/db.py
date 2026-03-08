"""SQLite persistence for game state using aiosqlite."""
from __future__ import annotations

import json
import aiosqlite

from server.game.models import DNATower, Game, Owner, Phase, Token, TokenType

DB_PATH = "tinytown.db"


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS games (
                id TEXT PRIMARY KEY,
                players TEXT NOT NULL,
                money INTEGER NOT NULL DEFAULT 0,
                dna INTEGER NOT NULL DEFAULT 0,
                phase TEXT NOT NULL DEFAULT 'spawn',
                turn INTEGER NOT NULL DEFAULT 1,
                spawn_counter INTEGER NOT NULL DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS tokens (
                id TEXT PRIMARY KEY,
                game_id TEXT NOT NULL,
                token_type TEXT NOT NULL,
                owner TEXT NOT NULL,
                q INTEGER NOT NULL,
                r INTEGER NOT NULL,
                hp INTEGER NOT NULL,
                max_hp INTEGER NOT NULL,
                strength INTEGER NOT NULL,
                speed INTEGER NOT NULL,
                attack_range INTEGER NOT NULL,
                cost INTEGER NOT NULL,
                reward INTEGER NOT NULL,
                flying INTEGER NOT NULL DEFAULT 0,
                spawn_order INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (game_id) REFERENCES games(id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS towers (
                id TEXT PRIMARY KEY,
                game_id TEXT NOT NULL,
                q INTEGER NOT NULL,
                r INTEGER NOT NULL,
                level INTEGER NOT NULL DEFAULT 1,
                FOREIGN KEY (game_id) REFERENCES games(id)
            )
        """)
        await db.commit()


async def save_game(game: Game) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT OR REPLACE INTO games (id, players, money, dna, phase, turn, spawn_counter)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (game.id, json.dumps(game.players), game.money, game.dna,
              game.phase.value, game.turn, game._spawn_counter))

        await db.execute("DELETE FROM tokens WHERE game_id = ?", (game.id,))
        for t in game.tokens:
            await db.execute("""
                INSERT INTO tokens
                (id, game_id, token_type, owner, q, r, hp, max_hp, strength,
                 speed, attack_range, cost, reward, flying, spawn_order)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (t.id, game.id, t.token_type.value, t.owner.value, t.q, t.r,
                  t.hp, t.max_hp, t.strength, t.speed, t.attack_range,
                  t.cost, t.reward, int(t.flying), t.spawn_order))

        await db.execute("DELETE FROM towers WHERE game_id = ?", (game.id,))
        for tw in game.towers:
            await db.execute("""
                INSERT INTO towers (id, game_id, q, r, level)
                VALUES (?, ?, ?, ?, ?)
            """, (tw.id, game.id, tw.q, tw.r, tw.level))

        await db.commit()


async def load_game(game_id: str) -> Game | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute("SELECT * FROM games WHERE id = ?", (game_id,)) as cur:
            row = await cur.fetchone()
        if row is None:
            return None

        game = Game(
            id=row["id"],
            players=json.loads(row["players"]),
            money=row["money"],
            dna=row["dna"],
            phase=Phase(row["phase"]),
            turn=row["turn"],
        )
        game._spawn_counter = row["spawn_counter"]

        async with db.execute("SELECT * FROM tokens WHERE game_id = ?", (game_id,)) as cur:
            for t in await cur.fetchall():
                game.tokens.append(Token(
                    id=t["id"],
                    token_type=TokenType(t["token_type"]),
                    owner=Owner(t["owner"]),
                    q=t["q"], r=t["r"],
                    hp=t["hp"], max_hp=t["max_hp"],
                    strength=t["strength"],
                    speed=t["speed"],
                    attack_range=t["attack_range"],
                    cost=t["cost"],
                    reward=t["reward"],
                    flying=bool(t["flying"]),
                    spawn_order=t["spawn_order"],
                ))

        async with db.execute("SELECT * FROM towers WHERE game_id = ?", (game_id,)) as cur:
            for tw in await cur.fetchall():
                game.towers.append(DNATower(
                    id=tw["id"],
                    q=tw["q"], r=tw["r"],
                    level=tw["level"],
                ))

        return game
