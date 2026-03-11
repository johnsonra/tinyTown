/**
 * Tiny Town – Phaser 3 client
 *
 * Architecture:
 *   - Socket.IO connects to the server on load.
 *   - "new_game" is emitted on first connection.
 *   - All authoritative state comes from "game_state" events.
 *   - The Phaser scene is purely a renderer + input layer.
 */

// ---------------------------------------------------------------------------
// Hex math (mirrors server/game/hex_grid.py – axial coords)
// ---------------------------------------------------------------------------
const HEX_SIZE = 40; // pixel radius

function hexToPixel(q, r) {
  const x = HEX_SIZE * (3 / 2) * q;
  const y = HEX_SIZE * (Math.sqrt(3) / 2 * q + Math.sqrt(3) * r);
  return { x, y };
}

function hexDistance(aq, ar, bq, br) {
  const dq = aq - bq, dr = ar - br, ds = -dq - dr;
  return Math.max(Math.abs(dq), Math.abs(dr), Math.abs(ds));
}

function hexesInRange(cq, cr, n) {
  const results = [];
  for (let q = -n; q <= n; q++) {
    const r1 = Math.max(-n, -q - n);
    const r2 = Math.min(n, -q + n);
    for (let r = r1; r <= r2; r++) {
      results.push({ q: cq + q, r: cr + r });
    }
  }
  return results;
}

// ---------------------------------------------------------------------------
// Socket.IO connection
// ---------------------------------------------------------------------------
const socket = io();
let gameState = null;
let gameId = null;

socket.on("connect", () => {
  socket.emit("new_game");
});

socket.on("game_state", (state) => {
  gameState = state;
  gameId = state.id;
  if (scene) scene.onGameState(state);
  updateUI(state);
});

socket.on("error", (data) => {
  console.warn("[server error]", data.message);
  showError(data.message);
});

// ---------------------------------------------------------------------------
// Info panel helpers (token / tower selection)
// ---------------------------------------------------------------------------
let selectedTower = null;

const TOKEN_ICONS = {
  tank: "🚂",
  soldier: "🪖",
  airship: "✈",
  sharp_shooter: "🎯",
};

function showTokenInfo(token) {
  const panel = document.getElementById("info-panel");
  if (!token) {
    panel.style.display = "none";
    panel.classList.remove("tower");
    return;
  }
  panel.style.display = "flex";
  panel.classList.remove("tower");
  const ownerLabel = token.owner === "player" ? "Player" : "Enemy";
  const typeName = token.type.replace("_", " ");
  document.getElementById("info-title").textContent =
    `${TOKEN_ICONS[token.type] || ""} ${typeName} (${ownerLabel})`;
  document.getElementById("info-hp").textContent = `${token.hp} / ${token.max_hp}`;
  document.getElementById("info-str").textContent = token.strength;
  document.getElementById("info-spd").textContent = token.speed;
  document.getElementById("info-rng").textContent = token.range;
  // Show token rows, hide tower-only rows
  document.getElementById("info-str-row").style.display = "flex";
  document.getElementById("info-spd-row").style.display = "flex";
  document.getElementById("info-rng-row").style.display = "flex";
  document.getElementById("info-dna-row").style.display = "none";
  document.getElementById("info-money-row").style.display = "none";
  document.getElementById("info-cost-row").style.display = "none";
  document.getElementById("level-up-btn").style.display = "none";
}

function showTowerInfo(tower) {
  const panel = document.getElementById("info-panel");
  if (!tower) {
    panel.style.display = "none";
    panel.classList.remove("tower");
    return;
  }
  panel.style.display = "flex";
  panel.classList.add("tower");
  document.getElementById("info-title").textContent = `🏛 DNA Tower (Level ${tower.level})`;
  document.getElementById("info-hp").textContent = "—";
  // Hide token-only rows
  document.getElementById("info-str-row").style.display = "none";
  document.getElementById("info-spd-row").style.display = "none";
  document.getElementById("info-rng-row").style.display = "none";
  // Show tower rows
  document.getElementById("info-dna-row").style.display = "flex";
  document.getElementById("info-money-row").style.display = "flex";
  document.getElementById("info-cost-row").style.display = "flex";
  document.getElementById("info-dna-rate").textContent = tower.dna_per_turn + " 🧬";
  document.getElementById("info-money-rate").textContent = "$" + tower.money_per_turn;
  document.getElementById("info-upgrade").textContent =
    tower.level_up_cost ? tower.level_up_cost + " 🧬" : "Max Level";
  const canLevel = tower.level_up_cost !== null && gameState && gameState.dna >= tower.level_up_cost;
  const lvlBtn = document.getElementById("level-up-btn");
  lvlBtn.style.display = "block";
  lvlBtn.disabled = !canLevel;
  // Also disable level-up outside buy phase
  if (gameState && gameState.phase !== "buy") lvlBtn.disabled = true;
}

document.getElementById("level-up-btn").addEventListener("click", () => {
  if (!gameId || !selectedTower) return;
  socket.emit("level_up_tower", { game_id: gameId, tower_id: selectedTower.id });
});

// ---------------------------------------------------------------------------
// UI panel helpers
// ---------------------------------------------------------------------------
function updateUI(state) {
  document.getElementById("money").textContent = "$" + state.money;
  document.getElementById("dna").textContent = state.dna + " 🧬";
  document.getElementById("phase-label").textContent = state.phase.toUpperCase();
  document.getElementById("turn-label").textContent = state.turn;

  const maxLevel = state.towers.reduce((m, t) => Math.max(m, t.level), 0);
  const inBuy = state.phase === "buy";
  const inSpawn = state.phase === "spawn";
  const airshipUnlocked = maxLevel >= 4;
  const ssUnlocked = maxLevel >= 5;

  // Token type buttons: active during BUY (buy player tokens) or SPAWN (spawn enemies)
  document.getElementById("buy-tank").disabled = !inBuy && !inSpawn;
  document.getElementById("buy-soldier").disabled = !inBuy && !inSpawn;
  document.getElementById("buy-airship").disabled = (!inBuy && !inSpawn) || !airshipUnlocked;
  document.getElementById("buy-sharpshooter").disabled = (!inBuy && !inSpawn) || !ssUnlocked;

  // Buy Tower: only in BUY phase with enough DNA
  document.getElementById("buy-tower").disabled = !inBuy || state.dna < 10;

  // Labels and shop header change based on phase
  if (inSpawn) {
    document.getElementById("shop-label").textContent = "SPAWN ENEMIES";
    document.getElementById("buy-tank").textContent = "Spawn Tank";
    document.getElementById("buy-soldier").textContent = "Spawn Soldier";
    document.getElementById("buy-airship").textContent =
      airshipUnlocked ? "Spawn Airship" : "Airship 🔒";
    document.getElementById("buy-sharpshooter").textContent =
      ssUnlocked ? "Spawn Sharp Shooter" : "Sharp Shooter 🔒";
  } else {
    document.getElementById("shop-label").textContent = "BUY UNITS";
    document.getElementById("buy-tank").textContent = "Tank $20";
    document.getElementById("buy-soldier").textContent = "Soldier $15";
    document.getElementById("buy-airship").textContent =
      airshipUnlocked ? "Airship $47" : "Airship $47 🔒";
    document.getElementById("buy-sharpshooter").textContent =
      ssUnlocked ? "Sharp Shooter $100" : "Sharp Shooter $100 🔒";
  }

  // Refresh tower info panel if a tower is selected (e.g. after level up)
  if (selectedTower) {
    const updated = state.towers.find(t => t.id === selectedTower.id);
    if (updated) {
      selectedTower = updated;
      showTowerInfo(updated);
    }
  }
}

function showError(msg) {
  const el = document.createElement("div");
  el.style.cssText = "position:fixed;top:10px;left:50%;transform:translateX(-50%);" +
    "background:#e94560;color:#fff;padding:8px 16px;border-radius:4px;z-index:999;font-family:monospace";
  el.textContent = msg;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), 3000);
}

// ---------------------------------------------------------------------------
// Token / Tower buttons
// ---------------------------------------------------------------------------
let pendingBuyType = null;

function bindTokenBtn(id, type) {
  document.getElementById(id).addEventListener("click", () => {
    if (!gameState) return;
    if (gameState.phase === "spawn") {
      // Directly spawn one enemy of this type at a random valid position
      socket.emit("spawn_enemies", { game_id: gameId, spawns: [{ type }] });
    } else if (gameState.phase === "buy") {
      pendingBuyType = type;
      if (scene) scene.enterBuyMode(type);
    }
  });
}
bindTokenBtn("buy-tank", "tank");
bindTokenBtn("buy-soldier", "soldier");
bindTokenBtn("buy-airship", "airship");
bindTokenBtn("buy-sharpshooter", "sharp_shooter");

document.getElementById("buy-tower").addEventListener("click", () => {
  if (!gameState || gameState.phase !== "buy") return;
  pendingBuyType = null;
  if (scene) scene.enterTowerBuyMode();
});

document.getElementById("end-phase-btn").addEventListener("click", () => {
  if (!gameId) return;
  if (gameState && gameState.phase === "move") {
    socket.emit("end_move_phase", { game_id: gameId });
  } else {
    socket.emit("end_phase", { game_id: gameId });
  }
});

// ---------------------------------------------------------------------------
// Phaser scene
// ---------------------------------------------------------------------------
let scene = null;

class GameScene extends Phaser.Scene {
  constructor() {
    super({ key: "GameScene" });
    this._hexGraphics = null;
    this._tokenGraphics = null;
    this._overlayGraphics = null;
    this._selectedToken = null; // player token selected for a move/attack action
    this._attackTarget = null;  // enemy token selected as attack target
    this._infoToken = null;     // any token whose info is currently displayed
    this._assignedAttackers = new Set(); // player token IDs assigned a target this attack phase
    this._buyMode = null;       // token type string, "tower", or null
    this._isDragging = false;
    this._dragStart = null;
  }

  preload() {}

  create() {
    scene = this;

    this._hexGraphics = this.add.graphics();
    this._overlayGraphics = this.add.graphics();
    this._tokenGraphics = this.add.graphics();

    // Camera pan with right-click drag; left-click fires hex selection immediately on press
    this.input.on("pointerdown", (p) => {
      if (p.rightButtonDown()) {
        this._isDragging = true;
        this._dragStart = { x: p.x, y: p.y, cx: this.cameras.main.scrollX, cy: this.cameras.main.scrollY };
      } else if (gameState) {
        const world = this.cameras.main.getWorldPoint(p.x, p.y);
        const hex = pixelToHex(world.x, world.y);
        this._onHexClick(hex.q, hex.r);
      }
    });
    this.input.on("pointermove", (p) => {
      if (this._isDragging && this._dragStart) {
        this.cameras.main.scrollX = this._dragStart.cx - (p.x - this._dragStart.x);
        this.cameras.main.scrollY = this._dragStart.cy - (p.y - this._dragStart.y);
      }
    });
    this.input.on("pointerup", () => { this._isDragging = false; });

    // Zoom toward cursor position with mouse wheel
    this.input.on("wheel", (p, _go, _dx, dy) => {
      const cam = this.cameras.main;
      const hw = cam.width / 2;
      const hh = cam.height / 2;
      const oldZoom = cam.zoom;
      const newZoom = Phaser.Math.Clamp(oldZoom - dy * 0.001, 0.3, 3);

      // Compute world point under cursor directly from camera properties
      // (avoids cam.getWorldPoint which reads the render matrix, updated only on next frame)
      const worldX = (p.x - hw) / oldZoom + cam.scrollX + hw;
      const worldY = (p.y - hh) / oldZoom + cam.scrollY + hh;

      cam.zoom = newZoom;

      // Solve for the new scroll that keeps the same world point under the cursor
      cam.scrollX = worldX - (p.x - hw) / newZoom - hw;
      cam.scrollY = worldY - (p.y - hh) / newZoom - hh;
    });

    if (gameState) this.onGameState(gameState);
  }

  onGameState(state) {
    this._drawHexGrid(state);
    if (state.phase !== 'attack') this._assignedAttackers.clear();
    this._drawTokens(state);
    this._clearOverlay();

    // Update all tracked token refs — tokens may have moved, changed HP, or been destroyed
    const find = id => state.tokens.find(t => t.id === id) || null;
    if (this._selectedToken) {
      this._selectedToken = find(this._selectedToken.id);
      if (!this._selectedToken) this._attackTarget = null;
    }
    if (this._attackTarget) this._attackTarget = find(this._attackTarget.id);
    if (this._infoToken)    this._infoToken    = find(this._infoToken.id);

    // Restore info panel
    if (this._infoToken) {
      showTokenInfo(this._infoToken);
    } else if (!selectedTower) {
      showTokenInfo(null);
    }

    // Restore any active overlay (move range, attack range, or simple highlight)
    this._redrawOverlay();
  }

  _drawHexGrid(state) {
    const g = this._hexGraphics;
    g.clear();

    // Remove stale tower labels so they can be redrawn with current level
    this.children.list
      .filter(c => c.name && c.name.startsWith("tower_"))
      .forEach(c => c.destroy());

    const visible = new Set();
    const add = (q, r) => visible.add(`${q},${r}`);

    state.tokens.forEach(t => {
      hexesInRange(t.q, t.r, 3).forEach(h => add(h.q, h.r));
    });
    state.towers.forEach(t => {
      hexesInRange(t.q, t.r, 5).forEach(h => add(h.q, h.r));
    });
    hexesInRange(0, 0, 8).forEach(h => add(h.q, h.r));

    visible.forEach(key => {
      const [q, r] = key.split(",").map(Number);
      const { x, y } = hexToPixel(q, r);
      drawHexOutline(g, x, y, 0x3a5a3a, 0x2d4a2d);
    });

    // Draw towers with up-to-date level label
    state.towers.forEach(t => {
      const { x, y } = hexToPixel(t.q, t.r);
      // Highlight selected tower
      if (selectedTower && selectedTower.id === t.id) {
        g.fillStyle(0xffd700, 1);
        g.fillCircle(x, y, HEX_SIZE * 0.42);
      }
      g.fillStyle(0xf5a623, 1);
      g.fillCircle(x, y, HEX_SIZE * 0.35);
      this.add.text(x - 6, y - 8, `L${t.level}`, {
        fontSize: "12px", color: "#000", fontFamily: "monospace"
      }).setName(`tower_${t.id}`).setDepth(2);
    });
  }

  _drawTokens(state) {
    const g = this._tokenGraphics;
    g.clear();

    this.children.list
      .filter(c => c.name && c.name.startsWith("tok_"))
      .forEach(c => c.destroy());

    const movedSet = new Set(state.moved_tokens || []);

    state.tokens.forEach(t => {
      const { x, y } = hexToPixel(t.q, t.r);
      const hasMoved = movedSet.has(t.id);
      const hasAttackTarget = this._assignedAttackers.has(t.id);
      // Grey out player tokens that have already moved or been assigned an attack target
      const color = t.owner === "player"
        ? (hasMoved || hasAttackTarget ? 0x607d8b : 0x4fc3f7)
        : 0xe94560;
      g.fillStyle(color, 1);
      g.fillCircle(x, y, HEX_SIZE * 0.3);

      // HP bar
      const barW = HEX_SIZE * 0.7;
      const pct = t.hp / t.max_hp;
      g.fillStyle(0x333, 0.6);
      g.fillRect(x - barW / 2, y + HEX_SIZE * 0.35, barW, 4);
      g.fillStyle(pct > 0.5 ? 0x4caf50 : 0xff5722, 1);
      g.fillRect(x - barW / 2, y + HEX_SIZE * 0.35, barW * pct, 4);

      const label = TOKEN_ICONS[t.type] || "?";
      this.add.text(x - 6, y - 8, label, {
        fontSize: "14px", color: "#fff", fontFamily: "monospace"
      }).setName(`tok_${t.id}`).setDepth(3);
    });
  }

  _clearOverlay() {
    this._overlayGraphics.clear();
  }

  _showMoveRange(token) {
    const g = this._overlayGraphics;
    g.clear();
    hexesInRange(token.q, token.r, token.speed).forEach(h => {
      const { x, y } = hexToPixel(h.q, h.r);
      drawHexFilled(g, x, y, 0x4fc3f7, 0.2);
    });
  }

  _showAttackRange(token) {
    const g = this._overlayGraphics;
    hexesInRange(token.q, token.r, token.range).forEach(h => {
      const { x, y } = hexToPixel(h.q, h.r);
      drawHexFilled(g, x, y, 0xe94560, 0.15);
    });
  }

  _showAttackSelection(attacker, target) {
    const g = this._overlayGraphics;
    g.clear();
    const ap = hexToPixel(attacker.q, attacker.r);
    drawHexFilled(g, ap.x, ap.y, 0x4fc3f7, 0.35);
    const tp = hexToPixel(target.q, target.r);
    drawHexFilled(g, tp.x, tp.y, 0xe94560, 0.45);
  }

  _redrawOverlay() {
    this._clearOverlay();
    if (!gameState) return;
    const phase = gameState.phase;

    if (phase === 'move' && this._selectedToken) {
      // _showMoveRange clears internally then draws — safe to call after _clearOverlay
      this._showMoveRange(this._selectedToken);
    } else if (phase === 'attack' && this._selectedToken) {
      if (this._attackTarget) {
        this._showAttackSelection(this._selectedToken, this._attackTarget);
      } else {
        this._showAttackRange(this._selectedToken);
        // Draw a brighter highlight on the attacker tile so it stands out from range tiles
        const { x, y } = hexToPixel(this._selectedToken.q, this._selectedToken.r);
        drawHexFilled(this._overlayGraphics, x, y, 0x4fc3f7, 0.3);
      }
    }

    // Draw a selection highlight for the info token when it isn't already highlighted
    // by a range overlay (e.g. in spawn/buy phases, or when clicking enemies)
    if (this._infoToken) {
      const covered =
        (this._selectedToken && this._selectedToken.id === this._infoToken.id) ||
        (this._attackTarget  && this._attackTarget.id  === this._infoToken.id);
      if (!covered) {
        const { x, y } = hexToPixel(this._infoToken.q, this._infoToken.r);
        const color = this._infoToken.owner === 'player' ? 0x4fc3f7 : 0xe94560;
        drawHexFilled(this._overlayGraphics, x, y, color, 0.3);
      }
    }

    // Draw a selection highlight for the selected tower
    if (selectedTower) {
      const { x, y } = hexToPixel(selectedTower.q, selectedTower.r);
      drawHexFilled(this._overlayGraphics, x, y, 0xffd700, 0.35);
    }
  }

  _showBuyRange() {
    const g = this._overlayGraphics;
    g.clear();
    if (!gameState) return;
    gameState.towers.forEach(t => {
      hexesInRange(t.q, t.r, 3).forEach(h => {
        const { x, y } = hexToPixel(h.q, h.r);
        drawHexFilled(g, x, y, 0xf5a623, 0.2);
      });
    });
  }

  _showTowerBuyRange() {
    const g = this._overlayGraphics;
    g.clear();
    if (!gameState) return;
    gameState.towers.forEach(t => {
      hexesInRange(t.q, t.r, 3).forEach(h => {
        // Exclude hexes already occupied by towers or tokens
        const towerHere = gameState.towers.some(tw => tw.q === h.q && tw.r === h.r);
        const tokenHere = gameState.tokens.some(tk => tk.q === h.q && tk.r === h.r);
        if (!towerHere && !tokenHere) {
          const { x, y } = hexToPixel(h.q, h.r);
          drawHexFilled(g, x, y, 0xf5a623, 0.35);
        }
      });
    });
  }

  enterBuyMode(type) {
    this._buyMode = type;
    this._selectedToken = null;
    this._attackTarget = null;
    this._infoToken = null;
    this._showBuyRange();
  }

  enterTowerBuyMode() {
    this._buyMode = "tower";
    this._selectedToken = null;
    this._attackTarget = null;
    this._infoToken = null;
    this._showTowerBuyRange();
  }

  _onHexClick(q, r) {
    if (!gameState) return;
    const phase = gameState.phase;

    // --- Tower buy mode ---
    if (this._buyMode === "tower" && phase === "buy") {
      socket.emit("buy_tower", { game_id: gameId, q, r });
      this._buyMode = null;
      this._clearOverlay();
      return;
    }

    // --- Token buy mode ---
    if (this._buyMode && this._buyMode !== "tower" && phase === "buy") {
      socket.emit("player_buy", { game_id: gameId, type: this._buyMode, q, r });
      this._buyMode = null;
      this._clearOverlay();
      return;
    }

    // --- Tower click (any phase) ---
    const clickedTower = gameState.towers.find(t => t.q === q && t.r === r);
    if (clickedTower) {
      // Re-clicking the already-selected tower deselects it
      if (selectedTower?.id === clickedTower.id) {
        selectedTower = null;
        showTowerInfo(null);
        this._clearOverlay();
        return;
      }
      selectedTower = clickedTower;
      showTowerInfo(clickedTower);
      this._selectedToken = null;
      this._attackTarget = null;
      this._infoToken = null;
      this._clearOverlay();
      const { x, y } = hexToPixel(clickedTower.q, clickedTower.r);
      drawHexFilled(this._overlayGraphics, x, y, 0xffd700, 0.35);
      return;
    }

    // --- Token interactions ---
    const clickedToken = gameState.tokens.find(t => t.q === q && t.r === r);

    if (phase === "move") {
      if (clickedToken) {
        // Re-clicking the already-selected token deselects it
        if (clickedToken.owner === "player" && this._selectedToken?.id === clickedToken.id) {
          this._selectedToken = null;
          this._infoToken = null;
          this._clearOverlay();
          showTokenInfo(null);
          return;
        }

        showTokenInfo(clickedToken);
        selectedTower = null;
        this._infoToken = clickedToken;

        if (clickedToken.owner === "player") {
          const hasMoved = (gameState.moved_tokens || []).includes(clickedToken.id);
          if (!hasMoved) {
            this._selectedToken = clickedToken;
            this._showMoveRange(clickedToken);
          } else {
            // Already moved — show info, deselect any prior selection
            this._selectedToken = null;
            this._clearOverlay();
          }
        }
        // Enemy token: show info, leave any active selection + move range intact
        return;
      }

      // Clicked empty hex
      if (this._selectedToken) {
        socket.emit("player_move", {
          game_id: gameId,
          token_id: this._selectedToken.id,
          q, r,
        });
        this._selectedToken = null;
        this._clearOverlay();
      }
      return;
    }

    if (phase === "attack") {
      console.log("[attack click] clickedToken=", clickedToken, "_selectedToken=", this._selectedToken, "_attackTarget=", this._attackTarget);
      if (clickedToken) {
        showTokenInfo(clickedToken);
        selectedTower = null;
        this._infoToken = clickedToken;

        if (clickedToken.owner === "player") {
          // Re-clicking the already-selected attacker deselects it
          if (this._selectedToken?.id === clickedToken.id) {
            if (this._attackTarget) {
              this._assignedAttackers.delete(clickedToken.id);
              this._drawTokens(gameState);
            }
            this._selectedToken = null;
            this._attackTarget = null;
            this._infoToken = null;
            this._clearOverlay();
            showTokenInfo(null);
            return;
          }
          // Selecting (or switching) the attacking token — reset any target
          this._attackTarget = null;
          this._clearOverlay();
          this._selectedToken = clickedToken;
          this._showAttackRange(clickedToken);
          const { x, y } = hexToPixel(clickedToken.q, clickedToken.r);
          drawHexFilled(this._overlayGraphics, x, y, 0x4fc3f7, 0.3);
          console.log("[attack click] showing range for player token", clickedToken.id);
        } else if (this._selectedToken && clickedToken.owner === "enemy") {
          if (this._attackTarget && this._attackTarget.id === clickedToken.id) {
            // Clicking the already-selected target deselects it, restoring range view
            this._attackTarget = null;
            this._assignedAttackers.delete(this._selectedToken.id);
            this._drawTokens(gameState);
            this._infoToken = this._selectedToken;
            showTokenInfo(this._selectedToken);
            this._clearOverlay();
            this._showAttackRange(this._selectedToken);
            const { x, y } = hexToPixel(this._selectedToken.q, this._selectedToken.r);
            drawHexFilled(this._overlayGraphics, x, y, 0x4fc3f7, 0.3);
            console.log("[attack click] deselected target, restoring range");
          } else {
            // Select this enemy as the target, highlight only attacker + target
            this._attackTarget = clickedToken;
            this._assignedAttackers.add(this._selectedToken.id);
            this._drawTokens(gameState);
            this._showAttackSelection(this._selectedToken, clickedToken);
            console.log("[attack click] selected target", clickedToken.id, "calling _showAttackSelection");
          }
        } else {
          console.log("[attack click] unhandled: owner=", clickedToken.owner, "_selectedToken=", this._selectedToken);
        }
      } else {
        // Clicked empty hex — clear selection
        this._selectedToken = null;
        this._attackTarget = null;
        this._infoToken = null;
        this._clearOverlay();
        console.log("[attack click] empty hex, cleared");
      }
      return;
    }

    // Spawn or buy phase — just show token info on click
    if (clickedToken) {
      // Re-clicking the currently displayed token hides the info panel
      if (this._infoToken?.id === clickedToken.id) {
        this._infoToken = null;
        this._clearOverlay();
        showTokenInfo(null);
        return;
      }
      showTokenInfo(clickedToken);
      selectedTower = null;
      this._infoToken = clickedToken;
      this._redrawOverlay();
    }
  }
}

// ---------------------------------------------------------------------------
// Hex drawing helpers
// ---------------------------------------------------------------------------
function hexCorners(cx, cy) {
  const pts = [];
  for (let i = 0; i < 6; i++) {
    const angle = (Math.PI / 180) * (60 * i);
    pts.push({ x: cx + HEX_SIZE * Math.cos(angle), y: cy + HEX_SIZE * Math.sin(angle) });
  }
  return pts;
}

function drawHexOutline(g, cx, cy, fillColor, strokeColor) {
  const pts = hexCorners(cx, cy);
  g.fillStyle(fillColor, 1);
  g.beginPath();
  g.moveTo(pts[0].x, pts[0].y);
  pts.slice(1).forEach(p => g.lineTo(p.x, p.y));
  g.closePath();
  g.fillPath();
  g.lineStyle(1, strokeColor, 1);
  g.strokePath();
}

function drawHexFilled(g, cx, cy, color, alpha) {
  const pts = hexCorners(cx, cy);
  g.fillStyle(color, alpha);
  g.beginPath();
  g.moveTo(pts[0].x, pts[0].y);
  pts.slice(1).forEach(p => g.lineTo(p.x, p.y));
  g.closePath();
  g.fillPath();
}

function pixelToHex(px, py) {
  const q = (2 / 3 * px) / HEX_SIZE;
  const r = (-1 / 3 * px + Math.sqrt(3) / 3 * py) / HEX_SIZE;
  return hexRound(q, r);
}

function hexRound(q, r) {
  const s = -q - r;
  let rq = Math.round(q), rr = Math.round(r), rs = Math.round(s);
  const dq = Math.abs(rq - q), dr = Math.abs(rr - r), ds = Math.abs(rs - s);
  if (dq > dr && dq > ds) rq = -rr - rs;
  else if (dr > ds) rr = -rq - rs;
  return { q: rq, r: rr };
}

// ---------------------------------------------------------------------------
// Boot Phaser
// ---------------------------------------------------------------------------
const config = {
  type: Phaser.AUTO,
  parent: "game-container",
  backgroundColor: "#1a2e1a",
  scale: {
    mode: Phaser.Scale.RESIZE,
    autoCenter: Phaser.Scale.CENTER_BOTH,
  },
  scene: [GameScene],
};

const game = new Phaser.Game(config);
