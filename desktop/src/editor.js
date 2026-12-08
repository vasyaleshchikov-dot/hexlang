// Hexlang Desktop Editor - Core drawing logic
// Based on hexlang/editor/editor.js but adapted for desktop app

const HEX_RADIUS = 30;
const GUIDE_RADIUS = 3;
const SQRT3 = Math.sqrt(3);
const DIRECTIONS = ["north_east", "east", "south_east", "south_west", "west", "north_west"];
const DIR_INDEX = Object.fromEntries(DIRECTIONS.map((name, index) => [name, index]));
const AXIAL = [
    [1, -1], [1, 0], [0, 1],
    [-1, 1], [-1, 0], [0, -1]
];

const DIR_BY_ANGLE = ["east", "south_east", "south_west", "west", "north_west", "north_east"];

const COLORS = {
    startingDot: "#5b7bd7",
    gridDots: "rgba(210, 200, 200, 0.50)",
    evaluated: "#7385de",
    evaluatedFade: "#fecbe6",
    unknown: "#7f7f7f",
    unknownFade: "#cccccc",
    error: "#de6262",
    errorFade: "#ffc7a0",
    guideCore: "#d2c8c8",
    guideEdge: "#7d8fa3",
    live: "#64c8ff",
    liveFade: "#fecbe6",
};

// Editor state
const state = {
    vertices: [],
    directions: [],
    current: null,
    pointer: null,
    hover: null,
    drawing: false,
    patterns: [],
    selected: -1,
    currentKind: "empty",
    currentInfo: null,
    lastSignature: "",
    autoAdd: true,
    zoom: 1.0,
    offset: { x: 0, y: 0 },
};

// Canvas setup
let canvas, ctx;

function initEditor() {
    canvas = document.getElementById('editorCanvas');
    ctx = canvas.getContext('2d');
    resizeCanvas();
    setupEvents();
    draw();
}

function resizeCanvas() {
    const container = canvas.parentElement;
    const rect = container.getBoundingClientRect();
    canvas.width = rect.width;
    canvas.height = rect.height;
    draw();
}

// Geometry helpers
function axialToPixel(q, r, radius = HEX_RADIUS) {
    return {
        x: SQRT3 * radius * (q + r / 2),
        y: 1.5 * radius * r,
    };
}

function pixelToAxial(x, y, radius = HEX_RADIUS) {
    const q = (SQRT3 / 3 * x - y / 3) / radius;
    const r = (2 / 3 * y) / radius;
    return axialRound(q, r);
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

function directionFromAngle(angle) {
    const step = Math.PI / 3;
    const index = ((Math.round(angle / step) % 6) + 6) % 6;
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

// Drawing
function draw() {
    if (!ctx) return;
    const width = canvas.width;
    const height = canvas.height;
    
    ctx.clearRect(0, 0, width, height);
    
    // Background vignette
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

function drawGuideDots() {
    if (!state.pointer) return;
    const center = screenToAxial(state.pointer.x, state.pointer.y);
    const used = new Set(state.vertices.map(cellKey));
    const anchor = state.drawing && state.current ? state.current : center;
    const anchorScreen = pointToScreen(anchor.q, anchor.r);
    
    for (let dq = -GUIDE_RADIUS; dq <= GUIDE_RADIUS; dq++) {
        for (let dr = -GUIDE_RADIUS; dr <= GUIDE_RADIUS; dr++) {
            const cell = { q: anchor.q + dq, r: anchor.r + dr };
            if (hexDistance(anchor, cell) > GUIDE_RADIUS) continue;
            if (used.has(cellKey(cell))) continue;
            
            const p = pointToScreen(cell.q, cell.r);
            const delta = Math.hypot(p.x - anchorScreen.x, p.y - anchorScreen.y);
            const scaled = Math.max(0, Math.min(1, 1 - (delta - HEX_RADIUS) / (GUIDE_RADIUS * HEX_RADIUS)));
            if (scaled <= 0.01) continue;
            
            const alpha = 0.16 + 0.72 * scaled;
            const radius = 1.4 + 2.6 * scaled;
            const color = mixHex(COLORS.guideEdge, COLORS.guideCore, scaled);
            
            ctx.beginPath();
            ctx.arc(p.x, p.y, radius, 0, Math.PI * 2);
            ctx.fillStyle = withAlpha(color, alpha);
            ctx.fill();
        }
    }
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

function drawPolyline(points, palette, alpha = 1, glowing = true) {
    if (points.length < 2) {
        if (points.length === 1) drawStartDot(points[0].x, points[0].y, 1);
        return;
    }
    
    if (glowing) {
        ctx.save();
        ctx.beginPath();
        ctx.moveTo(points[0].x, points[0].y);
        for (let i = 1; i < points.length; i++) {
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
    
    // Outer stroke
    ctx.beginPath();
    ctx.moveTo(points[0].x, points[0].y);
    for (let i = 1; i < points.length; i++) {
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
    
    // Inner highlight
    ctx.beginPath();
    ctx.moveTo(points[0].x, points[0].y);
    for (let i = 1; i < points.length; i++) {
        const { mx, my } = smoothSegment(points[i - 1], points[i], i);
        ctx.quadraticCurveTo(mx, my, points[i].x, points[i].y);
    }
    ctx.strokeStyle = withAlpha(palette.inner, 0.55 * alpha);
    ctx.lineWidth = 2.2;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.stroke();
    
    // Dots at vertices
    for (let i = 1; i < points.length; i++) {
        ctx.beginPath();
        ctx.arc(points[i].x, points[i].y, i === points.length - 1 ? 4.5 : 2.6, 0, Math.PI * 2);
        ctx.fillStyle = i === points.length - 1
            ? withAlpha(palette.inner, 0.95 * alpha)
            : withAlpha(COLORS.gridDots, alpha);
        ctx.fill();
    }
    drawStartDot(points[0].x, points[0].y, 1, alpha);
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

function smoothSegment(a, b, index) {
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

// Coordinate conversion
function pointToScreen(q, r) {
    const o = origin();
    const p = axialToPixel(q, r);
    return { 
        x: (p.x + o.x) * state.zoom + state.offset.x, 
        y: (p.y + o.y) * state.zoom + state.offset.y 
    };
}

function screenToAxial(x, y) {
    const o = origin();
    const adjustedX = (x - state.offset.x) / state.zoom - o.x;
    const adjustedY = (y - state.offset.y) / state.zoom - o.y;
    const raw = pixelToAxial(adjustedX, adjustedY);
    return axialRound(raw.q, raw.r);
}

function origin() {
    const width = canvas.width;
    const height = canvas.height;
    return { x: width / 2, y: height / 2 };
}

function pointerPosition(event) {
    const rect = canvas.getBoundingClientRect();
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
}

// Stroke editing
function linesSeen() {
    const seen = new Set();
    for (let i = 0; i < state.directions.length; i++) {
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
    
    if (last && direction === opposite(last)) {
        state.vertices.pop();
        state.directions.pop();
        state.current = target;
        if (!state.directions.length) {
            state.vertices = [state.current];
        }
        return true;
    }
    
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
    updateUI();
}

// Events
function setupEvents() {
    canvas.addEventListener("pointerdown", (event) => {
        if (event.button !== undefined && event.button !== 0) return;
        const pos = pointerPosition(event);
        const cell = screenToAxial(pos.x, pos.y);
        if (state.directions.length && !state.drawing) {
            resetStroke();
        } else if (!state.directions.length) {
            state.vertices = [];
            state.current = null;
            state.currentKind = "empty";
            state.currentInfo = null;
            state.lastSignature = "";
        }
        try {
            canvas.setPointerCapture(event.pointerId);
        } catch {}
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
        updateUI();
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
        updateUI();
    });
    
    canvas.addEventListener("pointerup", finishDrawing);
    canvas.addEventListener("pointercancel", finishDrawing);
    canvas.addEventListener("pointerleave", () => {
        if (state.drawing) finishDrawing();
        state.pointer = null;
        state.hover = null;
        draw();
    });
    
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
                updateUI();
            }
        } else if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
            event.preventDefault();
            runProgram();
        }
    });
    
    window.addEventListener("resize", () => {
        resizeCanvas();
    });
}

function finishDrawing() {
    if (!state.drawing) return;
    state.drawing = false;
    if (!state.directions.length) {
        resetStroke();
        return;
    }
    draw();
    if (state.autoAdd && (state.currentKind === "number" || state.currentKind === "action")) {
        const pattern = currentPattern();
        if (pattern) {
            const vertices = state.vertices;
            addPattern(pattern, vertices);
            state.vertices = vertices;
            state.current = vertices[vertices.length - 1];
            state.directions = [];
            draw();
        }
    }
}

// Pattern helpers
function patternStart() {
    return state.directions.length ? state.directions[0] : null;
}

function patternAngles() {
    const angles = [];
    for (let i = 1; i < state.directions.length; i++) {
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

// Program management
function addPattern(pattern, vertices = null) {
    if (!pattern) return;
    const stored = { ...pattern };
    if (vertices && vertices.length > 1) {
        stored._vertices = vertices.map((cell) => ({ q: cell.q, r: cell.r }));
        stored._kind = state.currentKind === "unknown" ? "unknown" : "action";
    } else {
        const built = buildVertices(pattern);
        if (built) {
            const bounds = patternBounds(built);
            const center = screenToAxial(canvas.width / 2, canvas.height / 2);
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
    renderProgramList();
    resetStroke();
    updateCount();
    updateUI();
}

function buildVertices(pattern) {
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

function rotateDir(direction, angle) {
    const steps = { w: 0, e: 1, d: 2, s: 3, a: 4, q: 5 }[angle];
    return DIRECTIONS[(DIR_INDEX[direction] + steps) % 6];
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

function occupiedCells() {
    const occupied = new Set();
    for (const pattern of state.patterns) {
        if (!pattern._vertices) continue;
        for (const cell of pattern._vertices) occupied.add(cellKey(cell));
    }
    return occupied;
}

function findFreeOffset(vertices, occupied, center = { q: 0, r: 0 }) {
    const fits = (offset) => vertices.every((cell) => !occupied.has(cellKey({
        q: cell.q + offset.q,
        r: cell.r + offset.r,
    })));
    
    if (fits(center)) return center;
    for (let radius = 1; radius <= 30; radius++) {
        for (let dq = -radius; dq <= radius; dq++) {
            for (let dr = -radius; dr <= radius; dr++) {
                if (Math.max(Math.abs(dq), Math.abs(dr), Math.abs(dq + dr)) !== radius) continue;
                const offset = { q: center.q + dq, r: center.r + dr };
                if (fits(offset)) return offset;
            }
        }
    }
    return center;
}

function removePattern(index) {
    state.patterns.splice(index, 1);
    if (state.selected >= state.patterns.length) state.selected = state.patterns.length - 1;
    renderProgramList();
    updateCount();
    draw();
}

function movePattern(delta) {
    const index = state.selected;
    const target = index + delta;
    if (index < 0 || target < 0 || target >= state.patterns.length) return;
    const [item] = state.patterns.splice(index, 1);
    state.patterns.splice(target, 0, item);
    state.selected = target;
    renderProgramList();
}

// UI updates
function updateUI() {
    const pattern = currentPattern();
    const sigEl = document.getElementById("currentPattern");
    if (!pattern) {
        sigEl.textContent = state.vertices.length ? "нужно ещё одно движение" : "нарисуй узор";
    } else {
        sigEl.textContent = signatureOf(pattern);
    }
    updateCount();
}

function updateCount() {
    const count = state.patterns.length;
    document.getElementById("patternCount").textContent = `${count} pattern${count !== 1 ? 's' : ''}`;
}

function renderProgramList() {
    const list = document.getElementById("programList");
    if (state.patterns.length === 0) {
        list.innerHTML = '<div class="empty-state">No patterns yet. Draw on the canvas.</div>';
        return;
    }
    
    list.innerHTML = state.patterns.map((pattern, index) => `
        <div class="pattern-item ${index === state.selected ? 'selected' : ''}" onclick="selectPattern(${index})">
            <span class="pattern-index">${index + 1}</span>
            <span class="pattern-sig">${signatureOf(pattern)}</span>
        </div>
    `).join('');
}

function selectPattern(index) {
    state.selected = index;
    renderProgramList();
}

// Color helpers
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

// Program operations
function getProgramText() {
    return state.patterns.map(signatureOf).join("\n") + "\n";
}

function loadProgram(text) {
    const lines = text.split("\n");
    state.patterns = [];
    for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed || trimmed.startsWith("#")) continue;
        const parts = trimmed.split(/\s+/);
        if (parts.length >= 2) {
            const pattern = { start: parts[0], angles: parts[1], per_world: false };
            const built = buildVertices(pattern);
            if (built) {
                pattern._vertices = built;
                pattern._kind = "action";
                state.patterns.push(pattern);
            }
        }
    }
    state.selected = state.patterns.length - 1;
    renderProgramList();
    updateCount();
    draw();
}

function runProgram() {
    // This will be implemented in app.js
    if (window.appCallbacks && window.appCallbacks.onRun) {
        window.appCallbacks.onRun(getProgramText());
    }
}

// Initialize
window.editor = {
    state,
    initEditor,
    getProgramText,
    loadProgram,
    addPattern,
    removePattern,
    movePattern,
    resetStroke,
    runProgram,
    updateUI,
};

// Export for app.js
window.HexEditor = window.editor;