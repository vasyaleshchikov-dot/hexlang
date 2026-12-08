/* Hexlang visual editor.
 *
 * The drawing behaviour follows Hex Casting's spell grid:
 *  - only dots near the cursor are shown (radius 3);
 *  - a drag from a dot picks one of six directions by angle, not by hitting
 *    the next dot;
 *  - pulling back over the previous segment undoes it;
 *  - releasing the mouse finishes the pattern.
 *
 * The palette and stroke ratios come from Hex Casting's PatternColors and
 * StrokeSettings, but this is an independent editor with no Minecraft code.
 */

"use strict";

// ---------------------------------------------------------------------------
// Hex geometry
// ---------------------------------------------------------------------------
const HEX_RADIUS = 30;          // distance between adjacent dot centres
const GUIDE_RADIUS = 3;         // Hex Casting's cursor dot radius
const SQRT3 = Math.sqrt(3);
const DIRECTIONS = ["north_east", "east", "south_east", "south_west", "west", "north_west"];
const DIR_INDEX = Object.fromEntries(DIRECTIONS.map((name, index) => [name, index]));
const AXIAL = [
  [1, -1], // north_east
  [1, 0],  // east
  [0, 1],  // south_east
  [-1, 1], // south_west
  [-1, 0], // west
  [0, -1], // north_west
];

// Angle 0 is east; positive angles turn clockwise on screen (canvas Y down).
const DIR_BY_ANGLE = ["east", "south_east", "south_west", "west", "north_west", "north_east"];

const COLORS = {
  // Hex Casting PatternColors
  startingDot: "#5b7bd7",
  gridDots: "rgba(210, 200, 200, 0.50)",
  evaluated: "#7385de",
  evaluatedFade: "#fecbe6",
  unknown: "#7f7f7f",
  unknownFade: "#cccccc",
  error: "#de6262",
  errorFade: "#ffc7a0",
  // UI accents
  guideCore: "#d2c8c8",
  guideEdge: "#7d8fa3",
  live: "#64c8ff",
  liveFade: "#fecbe6",
};

function axialToPixel(q, r, radius = HEX_RADIUS) {
  return {
    x: SQRT3 * radius * (q + r / 2),
    y: 1.5 * radius * r,
  };
}

function pixelToAxial(x, y, radius = HEX_RADIUS) {
  const q = (SQRT3 / 3 * x - y / 3) / radius;
  const r = (2 / 3 * y) / radius;
  return { q, r };
}

function axialRound(q, r) {
  const x = q;
  const z = r;
  const y = -x - z;
  let rx = Math.round(x);
  let ry = Math.round(y);
  let rz = Math.round(z);
  const dx = Math.abs(rx - x);
  const dy = Math.abs(ry - y);
  const dz = Math.abs(rz - z);
  if (dx > dy && dx > dz) rx = -ry - rz;
  else if (dy > dz) ry = -rx - rz;
  else rz = -rx - ry;
  return { q: rx, r: rz };
}

function addDir(cell, direction) {
  const [dq, dr] = AXIAL[DIR_INDEX[direction]];
  return { q: cell.q + dq, r: cell.r + dr };
}

function opposite(direction) {
  return DIRECTIONS[(DIR_INDEX[direction] + 3) % 6];
}

function angleBetween(previous, current) {
  const from = DIR_INDEX[previous];
  const to = DIR_INDEX[current];
  if (from === undefined || to === undefined) return null;
  const delta = (to - from + 6) % 6;
  return { 0: "w", 1: "e", 2: "d", 3: "s", 4: "a", 5: "q" }[delta] || null;
}

function kotlinRound(value) {
  // Kotlin's roundToInt rounds halves away from zero; JS Math.round does not
  // for negative values, which matters for exactly vertical drags.
  return Math.sign(value) * Math.floor(Math.abs(value) + 0.5);
}

function directionFromAngle(angle) {
  const step = Math.PI / 3;
  const index = ((kotlinRound(angle / step) % 6) + 6) % 6;
  return DIR_BY_ANGLE[index];
}

function hexDistance(a, b) {
  const dq = a.q - b.q;
  const dr = a.r - b.r;
  return (Math.abs(dq) + Math.abs(dr) + Math.abs(dq + dr)) / 2;
}

function sameCell(a, b) {
  return a && b && a.q === b.q && a.r === b.r;
}

function cellKey(cell) {
  return `${cell.q},${cell.r}`;
}

function lineKey(cell, direction) {
  return `${cell.q},${cell.r},${direction}`;
}

// ---------------------------------------------------------------------------
// Drawing state
// ---------------------------------------------------------------------------
const canvas = document.getElementById("grid");
const ctx = canvas.getContext("2d");

const state = {
  vertices: [],          // absolute axial cells of the current stroke
  directions: [],        // direction of each segment
  current: null,         // last cell of the stroke
  pointer: null,         // pixel position of the mouse
  hover: null,           // axial cell under the mouse
  drawing: false,
  patterns: [],          // [{start, angles, per_world}]
  selected: -1,
  currentKind: "empty",  // empty | pending | number | action | unknown
  currentInfo: null,
  lastSignature: "",
  autoAdd: true,
};

function patternStart() {
  return state.directions.length ? state.directions[0] : null;
}

function patternAngles() {
  const angles = [];
  for (let i = 1; i < state.directions.length; i += 1) {
    const angle = angleBetween(state.directions[i - 1], state.directions[i]);
    if (angle === null) return null;
    angles.push(angle);
  }
  return angles.join("");
}

function currentPattern() {
  const start = patternStart();
  if (!start) return null;
  const angles = patternAngles();
  if (angles === null) return null;
  return { start, angles, per_world: false };
}

function signatureOf(pattern) {
  return `${pattern.start} ${pattern.angles}`;
}

// ---------------------------------------------------------------------------
// Canvas sizing and coordinate conversion
// ---------------------------------------------------------------------------
function resizeCanvas() {
  const rect = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  const width = Math.max(320, Math.round(rect.width));
  const height = Math.round(width * 0.86);
  if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    canvas.style.height = `${height}px`;
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  draw();
}

function canvasSize() {
  const dpr = window.devicePixelRatio || 1;
  return { width: canvas.width / dpr, height: canvas.height / dpr };
}

function origin() {
  const { width, height } = canvasSize();
  return { x: width / 2, y: height / 2 };
}

function pointToScreen(q, r) {
  const o = origin();
  const p = axialToPixel(q, r);
  return { x: p.x + o.x, y: p.y + o.y };
}

function screenToAxial(x, y) {
  const o = origin();
  const raw = pixelToAxial(x - o.x, y - o.y);
  return axialRound(raw.q, raw.r);
}

function pointerPosition(event) {
  const rect = canvas.getBoundingClientRect();
  return { x: event.clientX - rect.left, y: event.clientY - rect.top };
}

// ---------------------------------------------------------------------------
// Guide dots (only around the cursor, like Hex Casting)
// ---------------------------------------------------------------------------
function drawGuideDots() {
  if (!state.pointer) return;
  const center = screenToAxial(state.pointer.x, state.pointer.y);
  const used = new Set(state.vertices.map(cellKey));
  // While dragging, the anchor is the current pen position, not the raw
  // cursor cell, so the six candidate dots sit around the pen.
  const anchor = state.drawing && state.current ? state.current : center;
  const anchorScreen = pointToScreen(anchor.q, anchor.r);

  for (let dq = -GUIDE_RADIUS; dq <= GUIDE_RADIUS; dq += 1) {
    for (let dr = -GUIDE_RADIUS; dr <= GUIDE_RADIUS; dr += 1) {
      const cell = { q: anchor.q + dq, r: anchor.r + dr };
      if (hexDistance(anchor, cell) > GUIDE_RADIUS) continue;
      if (used.has(cellKey(cell))) continue;

      const p = pointToScreen(cell.q, cell.r);
      const delta = Math.hypot(p.x - anchorScreen.x, p.y - anchorScreen.y);
      // 1 right under the cursor, 0 at the edge of the guide radius.
      const scaled = Math.max(
        0,
        Math.min(1, 1 - (delta - HEX_RADIUS) / (GUIDE_RADIUS * HEX_RADIUS))
      );
      if (scaled <= 0.01) continue;

      const alpha = 0.16 + 0.72 * scaled;
      const radius = 1.4 + 2.6 * scaled;
      const color = mixHex(COLORS.guideEdge, COLORS.guideCore, scaled);

      ctx.beginPath();
      ctx.arc(p.x, p.y, radius, 0, Math.PI * 2);
      ctx.fillStyle = withAlpha(color, alpha);
      ctx.fill();

      if (scaled > 0.55) {
        ctx.beginPath();
        ctx.arc(p.x, p.y, radius + 3, 0, Math.PI * 2);
        ctx.strokeStyle = withAlpha(color, 0.12 * scaled);
        ctx.lineWidth = 1;
        ctx.stroke();
      }
    }
  }
}

// ---------------------------------------------------------------------------
// Pattern rendering
// ---------------------------------------------------------------------------
function strokePalette(kind) {
  if (kind === "unknown") {
    return { inner: COLORS.unknownFade, outer: COLORS.unknown, glow: COLORS.unknown };
  }
  if (kind === "error") {
    return { inner: COLORS.errorFade, outer: COLORS.error, glow: COLORS.error };
  }
  if (kind === "live") {
    return { inner: COLORS.liveFade, outer: COLORS.live, glow: COLORS.live };
  }
  return { inner: COLORS.evaluatedFade, outer: COLORS.evaluated, glow: COLORS.evaluated };
}

function smoothSegment(a, b, index) {
  // A tiny deterministic bend, similar in spirit to Hex Casting's "zappy"
  // stroke, but cheap and stable.
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const length = Math.hypot(dx, dy) || 1;
  const nx = -dy / length;
  const ny = dx / length;
  const wobble = Math.sin((index + 1) * 12.9898 + 4.1414) * 1.6;
  const mx = (a.x + b.x) / 2 + nx * wobble;
  const my = (a.y + b.y) / 2 + ny * wobble;
  return { mx, my };
}

function drawPolyline(points, palette, alpha = 1, glowing = true) {
  if (points.length < 2) {
    if (points.length === 1) drawStartDot(points[0].x, points[0].y, 1);
    return;
  }

  if (glowing) {
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(points[0].x, points[0].y);
    for (let i = 1; i < points.length; i += 1) {
      const { mx, my } = smoothSegment(points[i - 1], points[i], i);
      ctx.quadraticCurveTo(mx, my, points[i].x, points[i].y);
    }
    ctx.strokeStyle = withAlpha(palette.glow, 0.22 * alpha);
    ctx.lineWidth = 14;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.shadowColor = withAlpha(palette.glow, 0.45 * alpha);
    ctx.shadowBlur = 18;
    ctx.stroke();
    ctx.restore();
  }

  // Outer stroke: Hex Casting's outerWidth is the full stroke.
  ctx.beginPath();
  ctx.moveTo(points[0].x, points[0].y);
  for (let i = 1; i < points.length; i += 1) {
    const { mx, my } = smoothSegment(points[i - 1], points[i], i);
    ctx.quadraticCurveTo(mx, my, points[i].x, points[i].y);
  }
  const gradient = ctx.createLinearGradient(
    points[0].x, points[0].y,
    points[points.length - 1].x, points[points.length - 1].y
  );
  gradient.addColorStop(0, withAlpha(palette.outer, 0.95 * alpha));
  gradient.addColorStop(1, withAlpha(palette.inner, 0.95 * alpha));
  ctx.strokeStyle = gradient;
  ctx.lineWidth = 5.5;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.stroke();

  // Inner highlight: innerWidth = outerWidth * 2/5.
  ctx.beginPath();
  ctx.moveTo(points[0].x, points[0].y);
  for (let i = 1; i < points.length; i += 1) {
    const { mx, my } = smoothSegment(points[i - 1], points[i], i);
    ctx.quadraticCurveTo(mx, my, points[i].x, points[i].y);
  }
  ctx.strokeStyle = withAlpha(palette.inner, 0.55 * alpha);
  ctx.lineWidth = 2.2;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.stroke();

  // Dots at the vertices: startDotRadius and gridDotsRadius in Hex Casting
  // are 0.8 and 0.4 of (stroke * 2/5).
  for (let i = 1; i < points.length; i += 1) {
    ctx.beginPath();
    ctx.arc(points[i].x, points[i].y, i === points.length - 1 ? 4.5 : 2.6, 0, Math.PI * 2);
    ctx.fillStyle = i === points.length - 1
      ? withAlpha(palette.inner, 0.95 * alpha)
      : withAlpha(COLORS.gridDots, alpha);
    ctx.fill();
  }
  drawStartDot(points[0].x, points[0].y, 1, alpha);
}

function drawCommittedPatterns() {
  for (const pattern of state.patterns) {
    if (!pattern._vertices || pattern._vertices.length < 2) continue;
    const points = pattern._vertices.map((cell) => pointToScreen(cell.q, cell.r));
    drawPolyline(points, strokePalette(pattern._kind || "action"), 0.78, true);
  }
}

function drawCurrentPattern() {
  if (state.vertices.length < 2) {
    if (state.vertices.length === 1) {
      const p = pointToScreen(state.vertices[0].q, state.vertices[0].r);
      drawStartDot(p.x, p.y, 1);
    }
    return;
  }
  const points = state.vertices.map((cell) => pointToScreen(cell.q, cell.r));
  const kind = state.drawing ? "live" : (state.currentKind || "action");
  drawPolyline(points, strokePalette(kind), 1, true);
}

function drawStartDot(x, y, scale, alpha = 1) {
  ctx.save();
  ctx.beginPath();
  ctx.arc(x, y, 9 * scale, 0, Math.PI * 2);
  ctx.fillStyle = `rgba(91, 123, 215, ${0.18 * alpha})`;
  ctx.fill();
  ctx.beginPath();
  ctx.arc(x, y, 5.2 * scale, 0, Math.PI * 2);
  ctx.fillStyle = withAlpha(COLORS.startingDot, alpha);
  ctx.shadowColor = `rgba(91, 123, 215, ${0.9 * alpha})`;
  ctx.shadowBlur = 12;
  ctx.fill();
  ctx.restore();
}

function draw() {
  const { width, height } = canvasSize();
  ctx.clearRect(0, 0, width, height);

  // Subtle vignette, no full lattice: Hex Casting only shows dots near the
  // cursor, so the empty grid stays quiet.
  const vignette = ctx.createRadialGradient(
    width / 2, height / 2, 20,
    width / 2, height / 2, Math.max(width, height) * 0.7
  );
  vignette.addColorStop(0, "rgba(24, 36, 50, 0.35)");
  vignette.addColorStop(1, "rgba(8, 13, 18, 0)");
  ctx.fillStyle = vignette;
  ctx.fillRect(0, 0, width, height);

  drawGuideDots();
  drawCommittedPatterns();
  drawCurrentPattern();
}

// ---------------------------------------------------------------------------
// Stroke editing, following HexPattern.tryAppendDir
// ---------------------------------------------------------------------------
function linesSeen() {
  const seen = new Set();
  for (let i = 0; i < state.directions.length; i += 1) {
    const from = state.vertices[i];
    const to = state.vertices[i + 1];
    const dir = state.directions[i];
    seen.add(lineKey(from, dir));
    seen.add(lineKey(to, opposite(dir)));
  }
  return seen;
}

function appendDirection(direction) {
  if (!state.current) return false;
  const target = addDir(state.current, direction);
  const last = state.directions[state.directions.length - 1];

  // Pulling back over the last segment removes it, exactly like Hex Casting.
  if (last && direction === opposite(last)) {
    state.vertices.pop();
    state.directions.pop();
    state.current = target;
    if (!state.directions.length) {
      state.vertices = [state.current];
    }
    return true;
  }

  // No segment may be drawn twice, in either direction.
  const seen = linesSeen();
  if (seen.has(lineKey(state.current, direction))) return false;
  if (seen.has(lineKey(target, opposite(direction)))) return false;
  if (state.vertices.some((cell) => sameCell(cell, target))) return false;

  if (!state.directions.length) {
    state.vertices.push(target);
    state.directions.push(direction);
    state.current = target;
    return true;
  }

  const angle = angleBetween(last, direction);
  if (angle === null) return false;

  state.vertices.push(target);
  state.directions.push(direction);
  state.current = target;
  return true;
}

function extendTowards(pointer) {
  if (!state.current) return false;
  const anchor = pointToScreen(state.current.q, state.current.r);
  const dx = pointer.x - anchor.x;
  const dy = pointer.y - anchor.y;
  const distance = Math.hypot(dx, dy);
  // Hex Casting: snapDist = hexSize^2 * 2 * clamp(gridSnapThreshold, .5, 1).
  // Default gridSnapThreshold is 0.5, so the drag must travel one hex.
  const snapDistance = HEX_RADIUS * Math.sqrt(2 * 0.5);
  if (distance < snapDistance) return false;

  const direction = directionFromAngle(Math.atan2(dy, dx));
  return appendDirection(direction);
}

function resetStroke() {
  state.vertices = [];
  state.directions = [];
  state.current = null;
  state.drawing = false;
  state.currentKind = "empty";
  state.currentInfo = null;
  state.lastSignature = "";
  draw();
  refreshCurrent();
}

// ---------------------------------------------------------------------------
// Pointer events
// ---------------------------------------------------------------------------
canvas.addEventListener("pointerdown", (event) => {
  if (event.button !== undefined && event.button !== 0) return;
  const pos = pointerPosition(event);
  const cell = screenToAxial(pos.x, pos.y);
  if (state.directions.length && !state.drawing) {
    resetStroke();
  } else if (!state.directions.length) {
    // A finished stroke stays visible until the next press; clear it now so
    // the new pattern starts from a clean canvas.
    state.vertices = [];
    state.current = null;
    state.currentKind = "empty";
    state.currentInfo = null;
    state.lastSignature = "";
  }
  try {
    canvas.setPointerCapture(event.pointerId);
  } catch {
    // Synthetic events and some browsers do not support capture.
  }
  state.drawing = true;
  state.pointer = pos;
  state.hover = cell;
  state.vertices = [cell];
  state.directions = [];
  state.current = cell;
  state.currentKind = "pending";
  state.currentInfo = null;
  state.lastSignature = "";
  draw();
  refreshCurrent();
});

canvas.addEventListener("pointermove", (event) => {
  const pos = pointerPosition(event);
  state.pointer = pos;
  state.hover = screenToAxial(pos.x, pos.y);
  if (state.drawing) {
    if (extendTowards(pos)) {
      state.currentKind = "pending";
      state.lastSignature = "";
    }
  }
  draw();
  refreshCurrent();
});

async function finishDrawing() {
  if (!state.drawing) return;
  state.drawing = false;
  // Keep the pointer position: Hex Casting keeps showing guide dots around
  // the cursor between patterns, so the grid never looks completely empty.
  if (!state.directions.length) {
    resetStroke();
    return;
  }
  draw();
  await refreshCurrent();
  if (state.autoAdd && (state.currentKind === "number" || state.currentKind === "action")) {
    const pattern = currentPattern();
    if (pattern) {
      const vertices = state.vertices;
      addPattern(pattern, vertices);
      // Keep the finished stroke visible after the program reset.
      state.vertices = vertices;
      state.current = vertices[vertices.length - 1];
      state.directions = [];
      draw();
    }
  }
}

canvas.addEventListener("pointerup", finishDrawing);
canvas.addEventListener("pointercancel", finishDrawing);
canvas.addEventListener("pointerleave", () => {
  if (state.drawing) finishDrawing();
  state.pointer = null;
  state.hover = null;
  draw();
});

// ---------------------------------------------------------------------------
// Current pattern display
// ---------------------------------------------------------------------------
let describeToken = 0;
async function describePattern(pattern) {
  if (!pattern) return null;
  try {
    const response = await fetch("/api/describe", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ patterns: [pattern] }),
    });
    const data = await response.json();
    if (!data.ok) return null;
    return data.patterns[0];
  } catch {
    return null;
  }
}

async function refreshCurrent() {
  const pattern = currentPattern();
  const sigEl = document.getElementById("currentSig");
  const actionEl = document.getElementById("currentAction");
  if (!pattern) {
    sigEl.textContent = "—";
    sigEl.className = "empty";
    actionEl.textContent = state.vertices.length ? "нужно ещё одно движение" : "нарисуй узор";
    actionEl.className = "";
    state.currentKind = state.vertices.length ? "pending" : "empty";
    return;
  }

  const signature = signatureOf(pattern);
  sigEl.textContent = signature;
  sigEl.className = "";
  if (signature === state.lastSignature) return;
  state.lastSignature = signature;
  state.currentKind = "pending";

  const token = ++describeToken;
  const info = await describePattern(pattern);
  if (token !== describeToken) return;
  state.currentInfo = info;
  if (info && info.number !== null && info.number !== undefined) {
    actionEl.textContent = `число ${formatNumber(info.number)}`;
    actionEl.className = "number";
    sigEl.className = "number";
    state.currentKind = "number";
  } else if (info && info.action) {
    actionEl.textContent = `${info.action.name} · ${info.action.doc}`;
    actionEl.className = "";
    state.currentKind = "action";
  } else {
    actionEl.textContent = "неизвестное действие";
    actionEl.className = "unknown";
    sigEl.className = "unknown";
    state.currentKind = "unknown";
  }
  draw();
}

function formatNumber(value) {
  if (Number.isInteger(value)) return String(value);
  return String(Math.round(value * 1000000) / 1000000);
}

// ---------------------------------------------------------------------------
// Program list
// ---------------------------------------------------------------------------
function occupiedCells() {
  const occupied = new Set();
  for (const pattern of state.patterns) {
    if (!pattern._vertices) continue;
    for (const cell of pattern._vertices) occupied.add(cellKey(cell));
  }
  return occupied;
}

function findFreeOffset(vertices, occupied, center = { q: 0, r: 0 }) {
  // Spiral outwards in axial coordinates until the whole pattern fits on
  // cells that no earlier pattern already uses. This mirrors Hex Casting's
  // usedSpots rule without forbidding a legitimate re-use by the user.
  const fits = (offset) => vertices.every((cell) => !occupied.has(cellKey({
    q: cell.q + offset.q,
    r: cell.r + offset.r,
  })));

  if (fits(center)) return center;
  for (let radius = 1; radius <= 30; radius += 1) {
    for (let dq = -radius; dq <= radius; dq += 1) {
      for (let dr = -radius; dr <= radius; dr += 1) {
        if (Math.max(Math.abs(dq), Math.abs(dr), Math.abs(dq + dr)) !== radius) continue;
        const offset = { q: center.q + dq, r: center.r + dr };
        if (fits(offset)) return offset;
      }
    }
  }
  return center;
}

function addPattern(pattern, vertices = null) {
  if (!pattern) return;
  const stored = { ...pattern };
  if (vertices && vertices.length > 1) {
    stored._vertices = vertices.map((cell) => ({ q: cell.q, r: cell.r }));
    stored._kind = state.currentKind === "unknown" ? "unknown" : "action";
  } else {
    // Generated from the library or a number: put it in the first free spot
    // so patterns do not stack on top of each other. Search outward from the
    // centre of the canvas, not from cell (0, 0).
    const built = buildVertices(pattern);
    if (built) {
      // Center the pattern's bounding box on the canvas, then nudge it to the
      // first free spot.
      const bounds = patternBounds(built);
      const center = screenToAxial(
        canvasSize().width / 2,
        canvasSize().height / 2
      );
      const offset = {
        q: center.q - Math.round((bounds.minQ + bounds.maxQ) / 2),
        r: center.r - Math.round((bounds.minR + bounds.maxR) / 2),
      };
      const free = findFreeOffset(built, occupiedCells(), offset);
      stored._vertices = built.map((cell) => ({
        q: cell.q + free.q,
        r: cell.r + free.r,
      }));
      stored._kind = state.currentKind === "number" ? "number" : "action";
    }
  }
  state.patterns.push(stored);
  state.selected = state.patterns.length - 1;
  renderProgram();
  resetStroke();
  updateCount();
}

function buildVertices(pattern) {
  // Build the same stroke the Python runtime draws: first line in `start`,
  // then turn before each following line, then one last line.
  const dirs = pattern.angles.split("");
  let direction = pattern.start;
  let cell = { q: 0, r: 0 };
  const vertices = [cell];
  for (const angle of dirs) {
    cell = addDir(cell, direction);
    vertices.push(cell);
    direction = rotateDir(direction, angle);
  }
  cell = addDir(cell, direction);
  vertices.push(cell);
  return vertices;
}

function patternBounds(vertices) {
  let minQ = Infinity, maxQ = -Infinity, minR = Infinity, maxR = -Infinity;
  for (const cell of vertices) {
    minQ = Math.min(minQ, cell.q);
    maxQ = Math.max(maxQ, cell.q);
    minR = Math.min(minR, cell.r);
    maxR = Math.max(maxR, cell.r);
  }
  return { minQ, maxQ, minR, maxR };
}

function rotateDir(direction, angle) {
  const steps = { w: 0, e: 1, d: 2, s: 3, a: 4, q: 5 }[angle];
  return DIRECTIONS[(DIR_INDEX[direction] + steps) % 6];
}

function removePattern(index) {
  state.patterns.splice(index, 1);
  if (state.selected >= state.patterns.length) state.selected = state.patterns.length - 1;
  renderProgram();
  updateCount();
}

function movePattern(delta) {
  const index = state.selected;
  const target = index + delta;
  if (index < 0 || target < 0 || target >= state.patterns.length) return;
  const [item] = state.patterns.splice(index, 1);
  state.patterns.splice(target, 0, item);
  state.selected = target;
  renderProgram();
}

function updateCount() {
  const count = state.patterns.length;
  const mod10 = count % 10;
  const mod100 = count % 100;
  let word = "узоров";
  if (mod10 === 1 && mod100 !== 11) word = "узор";
  else if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) word = "узора";
  document.getElementById("patternCount").textContent = `${count} ${word}`;
}

let renderToken = 0;
async function describePatterns(patterns) {
  if (!patterns.length) return [];
  try {
    const response = await fetch("/api/describe", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ patterns }),
    });
    const data = await response.json();
    return data.ok ? data.patterns : [];
  } catch {
    return [];
  }
}

async function renderProgram() {
  const list = document.getElementById("programList");
  list.innerHTML = "";
  const token = ++renderToken;
  const descriptions = await describePatterns(state.patterns);
  if (token !== renderToken) return;
  state.patterns.forEach((pattern, index) => {
    const info = descriptions[index];
    const li = document.createElement("li");
    if (index === state.selected) li.classList.add("selected");
    li.addEventListener("click", () => {
      state.selected = index;
      renderProgram();
    });

    const idx = document.createElement("span");
    idx.className = "idx";
    idx.textContent = String(index + 1).padStart(2, "0");

    const body = document.createElement("div");
    body.className = "body";
    const sig = document.createElement("span");
    sig.className = "sig-text";
    sig.textContent = signatureOf(pattern);
    const action = document.createElement("span");
    action.className = "action-text";
    if (info && info.number !== null && info.number !== undefined) {
      action.textContent = `число ${formatNumber(info.number)}`;
      action.classList.add("num");
    } else if (info && info.action) {
      action.textContent = info.action.name;
    } else {
      action.textContent = "неизвестный паттерн";
      action.classList.add("bad");
    }
    body.append(sig, action);

    const del = document.createElement("button");
    del.className = "del";
    del.type = "button";
    del.textContent = "×";
    del.title = "Удалить";
    del.addEventListener("click", (event) => {
      event.stopPropagation();
      removePattern(index);
    });

    li.append(idx, body, del);
    list.append(li);
  });
}

// ---------------------------------------------------------------------------
// Run / export / import
// ---------------------------------------------------------------------------
function setStatus(text, kind = "") {
  const el = document.getElementById("status");
  el.textContent = text;
  el.className = `status ${kind}`.trim();
}

async function runProgram() {
  if (!state.patterns.length) {
    setStatus("нет программы", "error");
    return;
  }
  setStatus("выполняется…", "busy");
  try {
    const response = await fetch("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ patterns: state.patterns }),
    });
    const data = await response.json();
    const output = document.getElementById("output");
    output.innerHTML = "";
    const lines = Array.isArray(data.output) ? data.output : [];
    output.textContent = lines.length ? lines.join("\n") : "";
    if (!data.ok) {
      const error = document.createElement("div");
      error.className = "err";
      error.textContent = `mishap: ${data.error}`;
      output.append(error);
      setStatus("ошибка", "error");
    } else {
      setStatus(`готово · ${data.steps} шагов`, "ok");
    }
    document.getElementById("stack").textContent =
      Array.isArray(data.stack) ? `[${data.stack.join(", ")}]` : "[]";
  } catch (error) {
    setStatus("сервер недоступен", "error");
    document.getElementById("output").textContent = String(error);
  }
}

function exportHex() {
  const text = state.patterns.map(signatureOf).join("\n") + "\n";
  const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "program.hex";
  link.click();
  URL.revokeObjectURL(url);
}

async function importHex(file) {
  const text = await file.text();
  try {
    const response = await fetch("/api/parse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const data = await response.json();
    if (!data.ok) {
      setStatus(`импорт: ${data.error}`, "error");
      return;
    }
    state.patterns = data.patterns;
    state.selected = state.patterns.length - 1;
    await renderProgram();
    updateCount();
    setStatus(`импортировано ${state.patterns.length}`, "ok");
  } catch (error) {
    setStatus(`импорт: ${error}`, "error");
  }
}

let actionsLoaded = false;
async function loadActions() {
  if (actionsLoaded) return;
  actionsLoaded = true;
  try {
    const response = await fetch("/api/patterns");
    const data = await response.json();
    if (!data.ok) return;
    const select = document.getElementById("actionSelect");
    for (const action of data.actions) {
      const option = document.createElement("option");
      option.value = `${action.start}|${action.angles}`;
      option.textContent = `${action.name} — ${action.arity} arg`;
      select.append(option);
    }
  } catch (error) {
    setStatus(`библиотека: ${error}`, "error");
  }
}

function actionSignature(action) {
  return `${action.start} ${action.angles}`;
}

async function addSelectedAction() {
  const select = document.getElementById("actionSelect");
  const raw = select.value;
  if (!raw) return;
  const [start, angles] = raw.split("|");
  const pattern = { start, angles, per_world: false };
  const info = await describePattern(pattern);
  state.currentKind = info && info.action ? "action" : "unknown";
  state.currentInfo = info;
  addPattern(pattern, null);
  select.value = "";
  setStatus(info && info.action ? info.action.name : "паттерн добавлен", "ok");
}

async function addNumberPattern() {
  const input = document.getElementById("numberInput");
  const raw = input.value.trim();
  if (!raw) return;
  try {
    const response = await fetch("/api/number", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ value: raw }),
    });
    const data = await response.json();
    if (!data.ok) {
      setStatus(`число: ${data.error}`, "error");
      return;
    }
    state.currentKind = "number";
    addPattern(data.pattern, null);
    input.value = "";
    setStatus(`число ${formatNumber(data.value)}`, "ok");
  } catch (error) {
    setStatus(`число: ${error}`, "error");
  }
}

// ---------------------------------------------------------------------------
// Wiring
// ---------------------------------------------------------------------------
document.getElementById("runBtn").addEventListener("click", runProgram);
document.getElementById("clearBtn").addEventListener("click", () => {
  state.patterns = [];
  state.selected = -1;
  resetStroke();
  renderProgram();
  updateCount();
  document.getElementById("output").textContent = "";
  document.getElementById("stack").textContent = "[]";
  setStatus("готов");
});
document.getElementById("helpBtn").addEventListener("click", () => {
  document.getElementById("helpDialog").showModal();
});
document.getElementById("closeHelp").addEventListener("click", () => {
  document.getElementById("helpDialog").close();
});
document.getElementById("undoStroke").addEventListener("click", () => {
  if (!state.directions.length) return;
  const last = state.directions[state.directions.length - 1];
  state.vertices.pop();
  state.directions.pop();
  state.current = state.vertices[state.vertices.length - 1] || null;
  state.lastSignature = "";
  draw();
  refreshCurrent();
});
document.getElementById("newPattern").addEventListener("click", resetStroke);
document.getElementById("finishPattern").addEventListener("click", () => {
  addPattern(currentPattern());
});
document.getElementById("autoAdd").addEventListener("change", (event) => {
  state.autoAdd = event.target.checked;
});
document.getElementById("deleteLast").addEventListener("click", () => {
  if (state.patterns.length) removePattern(state.patterns.length - 1);
});
document.getElementById("moveUp").addEventListener("click", () => movePattern(-1));
document.getElementById("moveDown").addEventListener("click", () => movePattern(1));
document.getElementById("exportBtn").addEventListener("click", exportHex);
document.getElementById("importBtn").addEventListener("click", () => {
  document.getElementById("importFile").click();
});
document.getElementById("importFile").addEventListener("change", (event) => {
  const file = event.target.files && event.target.files[0];
  if (file) importHex(file);
  event.target.value = "";
});
document.getElementById("numberBtn").addEventListener("click", addNumberPattern);
document.getElementById("numberInput").addEventListener("keydown", (event) => {
  if (event.key === "Enter") addNumberPattern();
});
document.getElementById("actionSelect").addEventListener("change", addSelectedAction);

window.addEventListener("keydown", (event) => {
  if (event.target instanceof HTMLInputElement) return;
  if (event.key === "Enter" && !event.ctrlKey && !event.metaKey) {
    event.preventDefault();
    addPattern(currentPattern());
  } else if (event.key === "Backspace") {
    event.preventDefault();
    if (state.directions.length) {
      state.vertices.pop();
      state.directions.pop();
      state.current = state.vertices[state.vertices.length - 1] || null;
      state.lastSignature = "";
      draw();
      refreshCurrent();
    }
  } else if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    runProgram();
  }
});

window.addEventListener("resize", resizeCanvas);
new ResizeObserver(resizeCanvas).observe(canvas);

// ---------------------------------------------------------------------------
// Tiny color helpers
// ---------------------------------------------------------------------------
function hexToRgb(hex) {
  const value = hex.replace("#", "");
  return {
    r: parseInt(value.slice(0, 2), 16),
    g: parseInt(value.slice(2, 4), 16),
    b: parseInt(value.slice(4, 6), 16),
  };
}

function withAlpha(hex, alpha) {
  const { r, g, b } = hexToRgb(hex);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function mixHex(a, b, t) {
  const ca = hexToRgb(a);
  const cb = hexToRgb(b);
  const r = Math.round(ca.r + (cb.r - ca.r) * t);
  const g = Math.round(ca.g + (cb.g - ca.g) * t);
  const bl = Math.round(ca.b + (cb.b - ca.b) * t);
  return `#${r.toString(16).padStart(2, "0")}${g.toString(16).padStart(2, "0")}${bl.toString(16).padStart(2, "0")}`;
}

// ---------------------------------------------------------------------------
// Boot
// ---------------------------------------------------------------------------
resizeCanvas();
loadActions();
refreshCurrent();
renderProgram();
updateCount();
setStatus("готов");
