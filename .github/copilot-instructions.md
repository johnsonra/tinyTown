# Tiny Town – Copilot Instructions

## Project Overview

Tiny Town is a turn-based browser strategy game built with Python (server) and a web frontend. The game design spec lives in `prompt.md`. The Python virtual environment is `ttenv/` (Python 3.13, based on Anaconda).

## Running the Project

```bash
# Activate the virtual environment
ttenv\Scripts\activate          # Windows

# Install dependencies (first time)
pip install -r requirements.txt

# Start the server (from the repo root)
uvicorn server.main:socket_app --reload --port 8000
```

Then open `http://localhost:8000` in a browser to play.

## Project Structure

```
server/
  main.py            # FastAPI app + Socket.IO mount
  game/
    hex_grid.py      # Axial hex math (Hex, distance, hexes_in_range, …)
    models.py        # Dataclasses: Game, Token, DNATower, Phase, Owner
    tokens.py        # Token factories (make_tank, make_soldier, …) + unlock logic
    towers.py        # DNA tower income, level-up, triangle bonus
    turn_engine.py   # 4-phase turn orchestration (spawn/move/attack/buy)
    enemy_ai.py      # Enemy movement and target selection
    db.py            # SQLite persistence via aiosqlite
    events.py        # Socket.IO event handlers + new-game factory
static/
  index.html         # Game shell + UI panel
  game.js            # Phaser 3 scene + Socket.IO client
tinytown.db          # SQLite database (created on first run)
```

## Game Design Rules (from prompt.md)

These are authoritative game rules — do not deviate from them without updating `prompt.md`.

### Board
- Hex tile grid, no size limit, scrollable and zoomable.
- Starting state: 1 tank + 1 level-1 DNA tower.

### Turn Structure (in order)
1. **Spawn enemies** – player chooses which enemy tokens to spawn; they appear 5–6 tiles from any DNA tower.
2. **Move** – player moves their tokens first, then non-player tokens move in spawn order.
3. **Attack** – all combatants simultaneously choose targets and deal damage.
4. **Buy** – new player tokens spawn within 3 tiles of a DNA tower.

### Token Stats

| Token        | Cost  | HP           | Strength       | Range | Speed | Reward | Unlock     |
|--------------|-------|--------------|----------------|-------|-------|--------|------------|
| Tank         | $20   | d6           | = initial HP   | 3     | 1     | $10    | —          |
| Soldier      | $15   | d4           | = initial HP   | 1     | 2     | $5     | —          |
| Airship      | $47   | 20           | 20             | 3     | 3     | $30    | DNA lvl 4+ |
| Sharp Shooter| $100  | d12          | = initial HP   | 10    | 5     | $60    | DNA lvl 5  |

- **Airship** has the `flying` trait — cannot be hit by soldiers.
- Damage is resolved simultaneously (two tokens can destroy each other in the same turn).

### Enemy AI
- **Movement**: prefer empty hexes within movement range from which they can attack a target; secondarily maximize distance from player tokens. Break ties randomly.
- **Targeting**: closest target in range; ties broken by weakest token; still-tied targets chosen randomly.

### DNA Towers

| Level | DNA/turn | $/turn | Level-up cost |
|-------|----------|--------|---------------|
| 1     | 5        | $15    | 50 DNA        |
| 2     | 10       | $20    | 100 DNA       |
| 3     | 25       | $30    | 142 DNA       |
| 4     | 50       | $70    | 191 DNA       |
| 5     | 80       | $100   | —             |

- Initial tower cost: 10 DNA.
- Towers in a triangle formation (each adjacent to two others) generate **2× DNA and 2× money**.

## Architecture Notes

- **Multiplayer** is a future goal — design server-side state and token ownership with this in mind from the start.
- The hex grid, token state, and game logic should be kept server-side (Python); the browser client is a rendering/input layer.
- Each token's HP is rolled at purchase time (randomized); strength is fixed to that rolled value for its lifetime.
