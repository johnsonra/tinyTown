"""SQLite persistence for game state using aiosqlite."""
from __future__ import annotations

import json
import aiosqlite

from server.game.models import Game, Owner, Phase, Token

DB_PATH = "tinytown.db"

# Bump this whenever the schema changes to force a DB reset on next startup.
_SCHEMA_VERSION = 2


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        # Check schema version; wipe and recreate if stale.
        await db.execute(
            "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY)"
        )
        async with db.execute("SELECT version FROM schema_version") as cur:
            row = await cur.fetchone()
        current_version = row[0] if row else 0

        if current_version < _SCHEMA_VERSION:
            await db.execute("DROP TABLE IF EXISTS tokens")
            await db.execute("DROP TABLE IF EXISTS towers")
            await db.execute("DROP TABLE IF EXISTS games")
            await db.execute("DELETE FROM schema_version")
            await db.execute(
                "INSERT INTO schema_version (version) VALUES (?)", (_SCHEMA_VERSION,)
            )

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
                cost INTEGER NOT NULL DEFAULT 0,
                reward INTEGER NOT NULL DEFAULT 0,
                flying INTEGER NOT NULL DEFAULT 0,
                spawn_order INTEGER NOT NULL DEFAULT 0,
                level INTEGER NOT NULL DEFAULT 1,
                max_level INTEGER NOT NULL DEFAULT 1,
                dna_per_turn INTEGER NOT NULL DEFAULT 0,
                money_per_turn INTEGER NOT NULL DEFAULT 0,
                dna_cost INTEGER NOT NULL DEFAULT 0,
                is_tower INTEGER NOT NULL DEFAULT 0,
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
                 speed, attack_range, cost, reward, flying, spawn_order,
                 level, max_level, dna_per_turn, money_per_turn, dna_cost, is_tower)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (t.id, game.id, t.token_type, t.owner.value, t.q, t.r,
                  t.hp, t.max_hp, t.strength, t.speed, t.attack_range,
                  t.cost, t.reward, int(t.flying), t.spawn_order,
                  t.level, t.max_level, t.dna_per_turn, t.money_per_turn,
                  t.dna_cost, int(t.is_tower)))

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
                    token_type=t["token_type"],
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
                    level=t["level"],
                    max_level=t["max_level"],
                    dna_per_turn=t["dna_per_turn"],
                    money_per_turn=t["money_per_turn"],
                    dna_cost=t["dna_cost"],
                    is_tower=bool(t["is_tower"]),
                ))

        return game
