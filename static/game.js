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
// Token shape / color drawing helpers
// ---------------------------------------------------------------------------

function parseHexColor(str) {
  if (typeof str === "number") return str;
  return parseInt(String(str).replace("#", ""), 16);
}

const _TOKEN_RADIUS      = HEX_SIZE * 0.32; // combat tokens
const _TOWER_RADIUS      = HEX_SIZE * 0.35; // towers
const _SELECTION_RADIUS  = HEX_SIZE * 0.44; // selection ring (drawn first, slightly larger)

/**
 * Draw a filled shape centred at (x, y) using the supplied Phaser Graphics object.
 * `r` is the bounding radius used consistently across all shapes.
 */
function drawTokenShape(g, shape, x, y, r) {
  switch (shape) {
    case "square":
      g.fillRect(x - r, y - r, r * 2, r * 2);
      break;
    case "triangle":
      g.fillTriangle(
        x,         y - r * 1.15,
        x - r,     y + r * 0.65,
        x + r,     y + r * 0.65
      );
      break;
    case "diamond":
      g.fillPoints([
        { x,         y: y - r * 1.3 },
        { x: x + r,  y },
        { x,         y: y + r * 1.3 },
        { x: x - r,  y },
      ], true);
      break;
    case "star": {
      const pts = [];
      const outer = r * 1.2;
      const inner = r * 0.48;
      for (let i = 0; i < 10; i++) {
        const angle = (i * Math.PI / 5) - Math.PI / 2;
        const rad = i % 2 === 0 ? outer : inner;
        pts.push({ x: x + Math.cos(angle) * rad, y: y + Math.sin(angle) * rad });
      }
      g.fillPoints(pts, true);
      break;
    }
    default: // "circle"
      g.fillCircle(x, y, r);
  }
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

// Map of token name → TokenDef (populated from state.token_defs on first game_state)
let tokenDefsMap = {};

let selectedTower = null;

function showTokenInfo(token) {
  const panel = document.getElementById("info-panel");
  if (!token) {
    panel.style.display = "none";
    panel.classList.remove("tower");
    return;
  }
  panel.style.display = "flex";
  const isTower = token.is_tower;
  panel.classList.toggle("tower", !!isTower);

  const ownerLabel = token.owner === "player" ? "Player" : "Enemy";
  const td = tokenDefsMap[token.type];
  const displayName = td ? td.display_name : token.type.replace(/_/g, " ");
  const icon = td?.icon || "❓";
  const levelSuffix = token.max_level > 1 ? ` (L${token.level}/${token.max_level})` : "";
  document.getElementById("info-title").textContent =
    `${icon} ${displayName}${levelSuffix} (${ownerLabel})`;
  document.getElementById("info-hp").textContent = `${token.hp} / ${token.max_hp}`;

  if (isTower) {
    document.getElementById("info-str-row").style.display = "none";
    document.getElementById("info-spd-row").style.display = "none";
    document.getElementById("info-rng-row").style.display = "none";
    document.getElementById("info-dna-row").style.display = "flex";
    document.getElementById("info-money-row").style.display = "flex";
    document.getElementById("info-dna-rate").textContent = token.dna_per_turn + " 🧬";
    document.getElementById("info-money-rate").textContent = "$" + token.money_per_turn;
  } else {
    document.getElementById("info-str-row").style.display = "flex";
    document.getElementById("info-spd-row").style.display = "flex";
    document.getElementById("info-rng-row").style.display = "flex";
    document.getElementById("info-dna-row").style.display = "none";
    document.getElementById("info-money-row").style.display = "none";
    document.getElementById("info-str").textContent = token.strength;
    document.getElementById("info-spd").textContent = token.speed;
    document.getElementById("info-rng").textContent = token.range;
  }

  // Upgrade button — visible for any player-owned multi-level token
  const lvlBtn = document.getElementById("level-up-btn");
  if (token.owner === "player" && token.max_level > 1 && token.level_up_cost !== null) {
    document.getElementById("info-cost-row").style.display = "flex";
    const costLabel = isTower ? `${token.level_up_cost} 🧬` : `$${token.level_up_cost}`;
    document.getElementById("info-upgrade").textContent = costLabel;
    lvlBtn.style.display = "block";
    const hasResources = gameState && (isTower
      ? gameState.dna >= token.level_up_cost
      : gameState.money >= token.level_up_cost);
    lvlBtn.disabled = !hasResources || !gameState || gameState.phase !== "buy";
  } else {
    document.getElementById("info-cost-row").style.display =
      (token.max_level > 1) ? "flex" : "none";
    if (token.max_level > 1)
      document.getElementById("info-upgrade").textContent = "Max Level";
    lvlBtn.style.display = "none";
  }
}

document.getElementById("level-up-btn").addEventListener("click", () => {
  const target = selectedTower || (scene && scene._infoToken);
  if (!gameId || !target) return;
  socket.emit("upgrade_token", { game_id: gameId, token_id: target.id });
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

  document.getElementById("shop-label").textContent = inSpawn ? "SPAWN ENEMIES" : "BUY UNITS";

  // Update each dynamically-generated shop button
  document.querySelectorAll("#shop-btns .shop-btn").forEach(btn => {
    const tokenName = btn.dataset.tokenName;
    const td = tokenDefsMap[tokenName];
    if (!td) return;
    const unlocked = maxLevel >= td.unlock_level;
    const active = inBuy || (inSpawn && !td.is_tower);
    let affordable = true;
    if (td.is_tower && inBuy) affordable = state.dna >= td.dna_cost;

    btn.disabled = !active || !unlocked || (td.is_tower && !affordable);

    if (inSpawn && !td.is_tower) {
      btn.textContent = unlocked ? `Spawn ${td.display_name}` : `${td.display_name} 🔒`;
    } else if (td.is_tower) {
      btn.textContent = `${td.display_name} ${td.dna_cost}🧬`;
    } else {
      const costStr = td.cost ? ` $${td.cost}` : "";
      btn.textContent = unlocked ? `${td.display_name}${costStr}` : `${td.display_name}${costStr} 🔒`;
    }
  });

  // Refresh info panel for the selected tower/token
  if (selectedTower) {
    const updated = state.tokens.find(t => t.id === selectedTower.id);
    if (updated) {
      selectedTower = updated;
      showTokenInfo(updated);
    } else {
      selectedTower = null;
      showTokenInfo(null);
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
// Shop button factory (called once token_defs are available in game_state)
// ---------------------------------------------------------------------------
let pendingBuyType = null;

function buildShopButtons(tokenDefs) {
  // Refresh the name→def lookup on every call (supports reconnects)
  tokenDefsMap = {};
  tokenDefs.forEach(td => { tokenDefsMap[td.name] = td; });

  const container = document.getElementById("shop-btns");
  if (container.dataset.built === "1") return;
  container.dataset.built = "1";
  container.innerHTML = "";

  const combatDefs = tokenDefs.filter(td => !td.is_tower);
  const towerDefs  = tokenDefs.filter(td =>  td.is_tower);

  combatDefs.forEach(td => {
    const btn = document.createElement("button");
    btn.className = "shop-btn";
    btn.dataset.tokenName = td.name;
    btn.id = `buy-${td.name}`;
    btn.disabled = true;
    btn.textContent = `${td.display_name} $${td.cost}`;
    btn.addEventListener("click", () => {
      if (!gameState) return;
      if (gameState.phase === "spawn") {
        socket.emit("spawn_enemies", { game_id: gameId, spawns: [{ type: td.name }] });
      } else if (gameState.phase === "buy") {
        pendingBuyType = td.name;
        if (scene) scene.enterBuyMode(td.name);
      }
    });
    container.appendChild(btn);
  });

  if (towerDefs.length > 0) {
    const hr = document.createElement("hr");
    hr.style.cssText = "border-color:#0f3460; margin: 2px 0";
    container.appendChild(hr);
    towerDefs.forEach(td => {
      const btn = document.createElement("button");
      btn.className = "shop-btn tower-btn";
      btn.dataset.tokenName = td.name;
      btn.id = `buy-${td.name}`;
      btn.disabled = true;
      btn.textContent = `${td.display_name} ${td.dna_cost}🧬`;
      btn.addEventListener("click", () => {
        if (!gameState || gameState.phase !== "buy") return;
        pendingBuyType = td.name;
        if (scene) scene.enterBuyMode(td.name);
      });
      container.appendChild(btn);
    });
  }
}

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

    // WASD pan + Q/E rotate — use native window events so focus on the canvas isn't required
    this._keysDown = new Set();
    const onKeyDown = (e) => {
      const active = document.activeElement;
      if (active && (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA')) return;
      this._keysDown.add(e.key.toLowerCase());
    };
    const onKeyUp = (e) => this._keysDown.delete(e.key.toLowerCase());
    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keyup', onKeyUp);
    this.events.on('shutdown', () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('keyup', onKeyUp);
    });
  }

  update(_time, delta) {
    if (!this._keysDown || this._keysDown.size === 0) return;

    const cam = this.cameras.main;
    const dt = delta / 1000;
    const panSpeed = 400 / cam.zoom; // px/s, scales with zoom so it feels consistent
    const rotSpeed = Math.PI / 2;    // rad/s (~90°/s)
    const keys = this._keysDown;

    // Pan: rotate the screen-space delta into world space so W always means "up on screen"
    let dx = 0, dy = 0;
    if (keys.has('a')) dx -= panSpeed * dt;
    if (keys.has('d')) dx += panSpeed * dt;
    if (keys.has('w')) dy -= panSpeed * dt;
    if (keys.has('s')) dy += panSpeed * dt;
    if (dx !== 0 || dy !== 0) {
      const cos = Math.cos(cam.rotation);
      const sin = Math.sin(cam.rotation);
      cam.scrollX += dx * cos - dy * sin;
      cam.scrollY += dx * sin + dy * cos;
    }

    if (keys.has('q')) cam.rotation -= rotSpeed * dt;
    if (keys.has('e')) cam.rotation += rotSpeed * dt;
  }

  onGameState(state) {
    if (state.token_defs) buildShopButtons(state.token_defs);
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

    // Draw towers — shape and color are level-driven (from token_defs)
    state.towers.forEach(t => {
      const { x, y } = hexToPixel(t.q, t.r);
      const td = tokenDefsMap[t.type];
      const shape = td?.shape_per_level?.[t.level - 1] ?? "circle";
      const color = parseHexColor(td?.player_color_per_level?.[t.level - 1] ?? "#4caf50");

      // White selection ring — visible regardless of fill color
      if (selectedTower && selectedTower.id === t.id) {
        g.fillStyle(0xffffff, 1);
        drawTokenShape(g, shape, x, y, _SELECTION_RADIUS);
      }
      g.fillStyle(color, 1);
      drawTokenShape(g, shape, x, y, _TOWER_RADIUS);

      // Icon label (replaces the old "L1 / L2" text)
      this.add.text(x - 7, y - 9, td?.icon ?? "🏛", {
        fontSize: "14px", color: "#fff", fontFamily: "monospace"
      }).setName(`tower_${t.id}`).setDepth(2);

      // HP bar for towers
      const barW = HEX_SIZE * 0.7;
      const pct = t.hp / t.max_hp;
      g.fillStyle(0x333333, 0.6);
      g.fillRect(x - barW / 2, y + HEX_SIZE * 0.35, barW, 4);
      g.fillStyle(pct > 0.5 ? 0x4caf50 : 0xff5722, 1);
      g.fillRect(x - barW / 2, y + HEX_SIZE * 0.35, barW * pct, 4);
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
      if (t.is_tower) return; // towers are rendered in _drawHexGrid
      const { x, y } = hexToPixel(t.q, t.r);
      const hasMoved = movedSet.has(t.id);
      const hasAttackTarget = this._assignedAttackers.has(t.id);

      const td = tokenDefsMap[t.type];
      const shape = td?.shape_per_level?.[t.level - 1] ?? "circle";

      let color;
      if (t.owner === "player") {
        // Grey out tokens that have already acted this phase
        color = (hasMoved || hasAttackTarget)
          ? 0x607d8b
          : parseHexColor(td?.player_color_per_level?.[t.level - 1] ?? "#4caf50");
      } else {
        color = 0xe94560; // enemies always red
      }

      g.fillStyle(color, 1);
      drawTokenShape(g, shape, x, y, _TOKEN_RADIUS);

      // HP bar
      const barW = HEX_SIZE * 0.7;
      const pct = t.hp / t.max_hp;
      g.fillStyle(0x333, 0.6);
      g.fillRect(x - barW / 2, y + HEX_SIZE * 0.35, barW, 4);
      g.fillStyle(pct > 0.5 ? 0x4caf50 : 0xff5722, 1);
      g.fillRect(x - barW / 2, y + HEX_SIZE * 0.35, barW * pct, 4);

      const label = tokenDefsMap[t.type]?.icon || "?";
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
    const td = tokenDefsMap[type];
    if (td && td.is_tower) {
      this._showTowerBuyRange();
    } else {
      this._showBuyRange();
    }
  }

  _onHexClick(q, r) {
    if (!gameState) return;
    const phase = gameState.phase;

    // --- Any buy mode (token or tower) ---
    if (this._buyMode && phase === "buy") {
      socket.emit("player_buy", { game_id: gameId, type: this._buyMode, q, r });
      this._buyMode = null;
      this._clearOverlay();
      return;
    }

    // --- Tower click (any phase) ---
    const clickedTower = gameState.towers.find(t => t.q === q && t.r === r);
    if (clickedTower) {
      if (selectedTower?.id === clickedTower.id) {
        selectedTower = null;
        showTokenInfo(null);
        this._clearOverlay();
        return;
      }
      selectedTower = clickedTower;
      showTokenInfo(clickedTower);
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
