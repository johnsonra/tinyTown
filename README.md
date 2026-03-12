# Tiny Town

A turn-based browser strategy game played on a hex-tile grid designed by my son and written using GitHub Copilot. Defend your DNA towers, defeat enemy combatants, and upgrade your forces.

## Getting Started

### Prerequisites

- Python 3.13 (Anaconda recommended)

### Installation

```bash
# Create / activate the virtual environment
python -m venv ttenv      # setup: only do this the first time
ttenv\Scripts\activate    # Windows

# Install dependencies (setup: only do this the first time)
pip install -r requirements.txt
```

### Running the Server

```bash
uvicorn server.main:socket_app --reload --port 8000
```

Open **http://localhost:8000** in your browser to play.

---

## How to Play

Each turn has four phases, resolved in order:

### 1. Spawn Enemies
Choose any number and combination of enemy tokens to send against yourself. Enemy tokens appear randomly **5–6 tiles away** from any DNA tower.

### 2. Move
- Move your tokens first (you choose order and destination).
- Then enemy tokens move in the order they were spawned.
- Tokens cannot pass through other tokens (unless they have **flying**).
- Each token must end its move on an empty tile.

### 3. Attack
- All combatants choose targets and deal damage **simultaneously**.
- Two tokens can destroy each other in the same exchange.
- Destroying an enemy token earns you a cash reward.
- Enemy AI targets the **closest** token in range; ties broken by weakest token, then randomly.

### 4. Buy
Purchase new tokens — they spawn within **3 tiles** of a DNA tower.

Press **End Phase →** in the side panel to advance through each phase.

---

## Tokens

| Token | Cost | HP | Strength | Range | Speed | Defeat Reward | Unlock |
|---|---|---|---|---|---|---|---|
| **Tank** | $20 | d6 | = initial HP | 3 | 1 | $10 | — |
| **Soldier** | $15 | d4 | = initial HP | 1 | 2 | $5 | — |
| **Airship** | $47 | 20 | 20 | 3 | 3 | $30 | DNA tower lvl 3+ |
| **Sharp Shooter** | $100 | d12 | = initial HP | 10 | 5 | $60 | DNA tower lvl 4 |

> **Airship** has the *flying* trait — it cannot be targeted by soldiers.

Strength is set at purchase time equal to the rolled HP and never changes.

---

## DNA Towers

DNA towers generate income every turn. Start the game with one level-1 tower.

| Level | DNA/turn | $/turn | Level-up Cost |
|---|---|---|---|
| 1 | 5 | $15 | 50 DNA |
| 2 | 10 | $20 | 100 DNA |
| 3 | 25 | $30 | 142 DNA |
| 4 | 50 | $70 | 191 DNA |
| 5 | 80 | $100 | — |

**Triangle bonus:** Three DNA towers that are each adjacent to the other two generate **2× DNA and 2× money** per turn.

---

## Starting State

- 1 × Tank
- 1 × Level-1 DNA Tower
