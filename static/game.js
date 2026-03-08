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
// UI panel helpers
// ---------------------------------------------------------------------------
function updateUI(state) {
  document.getElementById("money").textContent = "$" + state.money;
  document.getElementById("dna").textContent = state.dna + " 🧬";
  document.getElementById("phase-label").textContent = state.phase.toUpperCase();

  const maxLevel = state.towers.reduce((m, t) => Math.max(m, t.level), 0);
  document.getElementById("buy-airship").disabled = maxLevel < 4;
  document.getElementById("buy-airship").textContent =
    maxLevel >= 4 ? "Airship $47" : "Airship $47 🔒";
  document.getElementById("buy-sharpshooter").disabled = maxLevel < 5;
  document.getElementById("buy-sharpshooter").textContent =
    maxLevel >= 5 ? "Sharp Shooter $100" : "Sharp Shooter $100 🔒";

  // Disable shop outside buy phase
  const inBuy = state.phase === "buy";
  ["buy-tank","buy-soldier","buy-airship","buy-sharpshooter"].forEach(id => {
    const btn = document.getElementById(id);
    if (id !== "buy-airship" && id !== "buy-sharpshooter") {
      btn.disabled = !inBuy;
    } else if (btn.disabled === false) {
      btn.disabled = !inBuy;
    }
  });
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
// Buy buttons
// ---------------------------------------------------------------------------
let pendingBuyType = null;

function bindBuyBtn(id, type) {
  document.getElementById(id).addEventListener("click", () => {
    pendingBuyType = type;
    if (scene) scene.enterBuyMode(type);
  });
}
bindBuyBtn("buy-tank", "tank");
bindBuyBtn("buy-soldier", "soldier");
bindBuyBtn("buy-airship", "airship");
bindBuyBtn("buy-sharpshooter", "sharp_shooter");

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
    this._hexGraphics = null;   // hex grid layer
    this._tokenGraphics = null; // token layer
    this._overlayGraphics = null; // highlights
    this._selectedToken = null; // { id, q, r, speed, range, owner }
    this._buyMode = null;       // token type string or null
    this._isDragging = false;
    this._dragStart = null;
  }

  preload() {}

  create() {
    scene = this;

    // Layers (drawn in order)
    this._hexGraphics = this.add.graphics();
    this._overlayGraphics = this.add.graphics();
    this._tokenGraphics = this.add.graphics();

    // Camera pan with right-click drag
    this.input.on("pointerdown", (p) => {
      if (p.rightButtonDown()) {
        this._isDragging = true;
        this._dragStart = { x: p.x, y: p.y, cx: this.cameras.main.scrollX, cy: this.cameras.main.scrollY };
      }
    });
    this.input.on("pointermove", (p) => {
      if (this._isDragging && this._dragStart) {
        this.cameras.main.scrollX = this._dragStart.cx - (p.x - this._dragStart.x);
        this.cameras.main.scrollY = this._dragStart.cy - (p.y - this._dragStart.y);
      }
    });
    this.input.on("pointerup", () => { this._isDragging = false; });

    // Zoom with mouse wheel
    this.input.on("wheel", (_p, _go, _dx, dy) => {
      const cam = this.cameras.main;
      cam.zoom = Phaser.Math.Clamp(cam.zoom - dy * 0.001, 0.3, 3);
    });

    // Hex click
    this.input.on("pointerup", (p) => {
      if (p.rightButtonReleased() || !gameState) return;
      const world = this.cameras.main.getWorldPoint(p.x, p.y);
      const hex = pixelToHex(world.x, world.y);
      this._onHexClick(hex.q, hex.r);
    });

    if (gameState) this.onGameState(gameState);
  }

  onGameState(state) {
    this._drawHexGrid(state);
    this._drawTokens(state);
    this._clearOverlay();
  }

  _drawHexGrid(state) {
    const g = this._hexGraphics;
    g.clear();

    // Determine which hexes to draw: all occupied + 3-ring buffer
    const visible = new Set();
    const add = (q, r) => visible.add(`${q},${r}`);

    state.tokens.forEach(t => {
      hexesInRange(t.q, t.r, 3).forEach(h => add(h.q, h.r));
    });
    state.towers.forEach(t => {
      hexesInRange(t.q, t.r, 5).forEach(h => add(h.q, h.r));
    });
    // Minimum board size
    hexesInRange(0, 0, 8).forEach(h => add(h.q, h.r));

    visible.forEach(key => {
      const [q, r] = key.split(",").map(Number);
      const { x, y } = hexToPixel(q, r);
      drawHexOutline(g, x, y, 0x3a5a3a, 0x2d4a2d);
    });

    // Draw towers
    state.towers.forEach(t => {
      const { x, y } = hexToPixel(t.q, t.r);
      g.fillStyle(0xf5a623, 1);
      g.fillCircle(x, y, HEX_SIZE * 0.35);
      // Level label drawn via text
      const existing = this.children.getByName(`tower_${t.id}`);
      if (!existing) {
        this.add.text(x - 6, y - 8, `L${t.level}`, {
          fontSize: "12px", color: "#000", fontFamily: "monospace"
        }).setName(`tower_${t.id}`).setDepth(2);
      }
    });
  }

  _drawTokens(state) {
    const g = this._tokenGraphics;
    g.clear();

    // Remove stale text labels
    this.children.list
      .filter(c => c.name && c.name.startsWith("tok_"))
      .forEach(c => c.destroy());

    state.tokens.forEach(t => {
      const { x, y } = hexToPixel(t.q, t.r);
      const color = t.owner === "player" ? 0x4fc3f7 : 0xe94560;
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

  enterBuyMode(type) {
    this._buyMode = type;
    this._selectedToken = null;
    this._showBuyRange();
  }

  _onHexClick(q, r) {
    if (!gameState) return;
    const phase = gameState.phase;

    if (this._buyMode && phase === "buy") {
      socket.emit("player_buy", { game_id: gameId, type: this._buyMode, q, r });
      this._buyMode = null;
      this._clearOverlay();
      return;
    }

    if (phase === "move") {
      const clickedToken = gameState.tokens.find(
        t => t.q === q && t.r === r && t.owner === "player"
      );
      if (clickedToken && !this._selectedToken) {
        this._selectedToken = clickedToken;
        this._showMoveRange(clickedToken);
        return;
      }
      if (this._selectedToken) {
        // Move selected token here
        socket.emit("player_move", {
          game_id: gameId,
          token_id: this._selectedToken.id,
          q, r,
        });
        this._selectedToken = null;
        this._clearOverlay();
        return;
      }
    }

    if (phase === "attack") {
      const tok = gameState.tokens.find(t => t.q === q && t.r === r && t.owner === "player");
      if (tok) {
        this._clearOverlay();
        this._showAttackRange(tok);
      }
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

const TOKEN_ICONS = {
  tank: "🚂",
  soldier: "🪖",
  airship: "✈",
  sharp_shooter: "🎯",
};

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
