import * as vscode from 'vscode';
import * as fs from 'fs';
import * as path from 'path';
import { runHexFile, setCurrentHex } from './extension';

export class HexViewerProvider implements vscode.CustomTextEditorProvider {
    constructor(private readonly context: vscode.ExtensionContext) {}

    public async resolveCustomTextEditor(
        document: vscode.TextDocument,
        webviewPanel: vscode.WebviewPanel,
        _token: vscode.CancellationToken
    ): Promise<void> {
        // Редактор узоров не даёт activeTextEditor, поэтому запоминаем файл
        // здесь — иначе F5 не знает, что запускать.
        setCurrentHex(document.fileName);
        webviewPanel.webview.options = {
            enableScripts: true,
        };

        // Read file content
        const content = document.getText();
        const patterns = this.parseHexFile(content);

        // Generate HTML
        webviewPanel.webview.html = this.getHtml(webviewPanel.webview, patterns, document.fileName);

        // Вебвью — источник правды, пока открыт редактор. Документ может
        // измениться снаружи (git, другая вкладка), поэтому при внешней
        // правке перечитываем узоры. Свои же автосохранения не отражаем
        // обратно: иначе вебвью затирало локальные координаты линий.
        let applyingOwnEdit = false;
        const changeSubscription = vscode.workspace.onDidChangeTextDocument(e => {
            if (e.document !== document) return;
            if (applyingOwnEdit) return;
            const newPatterns = this.parseHexFile(document.getText());
            webviewPanel.webview.postMessage({
                type: 'update',
                patterns: newPatterns,
                fromSelf: false,
            });
        });

        webviewPanel.onDidDispose(() => {
            changeSubscription.dispose();
        });

        const applyContent = async (text: string): Promise<void> => {
            // BOM не пишем: иначе первый узор не прочитается при следующем
            // открытии файла.
            const clean = text.charCodeAt(0) === 0xfeff ? text.slice(1) : text;
            if (clean === document.getText()) return;
            applyingOwnEdit = true;
            try {
                const edit = new vscode.WorkspaceEdit();
                edit.replace(
                    document.uri,
                    new vscode.Range(0, 0, document.lineCount, 0),
                    clean
                );
                await vscode.workspace.applyEdit(edit);
                await document.save();
            } finally {
                applyingOwnEdit = false;
            }
        };

        // Handle messages from webview
        webviewPanel.webview.onDidReceiveMessage(async (message) => {
            switch (message.type) {
                case 'run':
                    await runHexFile(document.fileName);
                    break;
                case 'exportSvg': {
                    const svgPath = await vscode.window.showSaveDialog({
                        filters: { 'SVG': ['svg'] },
                        defaultUri: vscode.Uri.file(document.fileName.replace(/\.hex$/i, '.svg')),
                    });
                    if (svgPath) {
                        fs.writeFileSync(svgPath.fsPath, message.svg);
                        vscode.window.showInformationMessage(`SVG сохранён: ${svgPath.fsPath}`);
                    }
                    break;
                }
                case 'save':
                    // Рисование сразу сохраняется в файл — без кнопки.
                    await applyContent(String(message.content ?? ''));
                    break;
                case 'ready':
                    // Вебвью готов — можно прислать актуальное состояние.
                    break;
            }
        });
    }

    private parseHexFile(content: string): HexPattern[] {
        // BOM от Блокнота/PowerShell ломал первый узор.
        const clean = content.charCodeAt(0) === 0xfeff ? content.slice(1) : content;
        const lines = clean.split(/\r?\n/);
        const patterns: HexPattern[] = [];

        for (const line of lines) {
            const trimmed = line.trim();
            if (!trimmed || trimmed.startsWith('#') || trimmed.startsWith('//')) continue;

            const parts = trimmed.split(/\s+/);
            if (parts.length >= 2) {
                patterns.push({ start: parts[0], angles: parts[1] });
            }
        }

        return patterns;
    }

    private getHtml(webview: vscode.Webview, patterns: HexPattern[], fileName: string): string {
        const patternsJson = JSON.stringify(patterns);
        const nonce = this.getNonce();

        return `<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Hex Editor</title>
    <style>
        body {
            font-family: var(--vscode-font-family);
            background: var(--vscode-editor-background);
            color: var(--vscode-foreground);
            margin: 0;
            padding: 0;
            overflow: hidden;
            height: 100vh;
        }
        .app {
            display: flex;
            flex-direction: column;
            height: 100vh;
        }
        .toolbar {
            display: flex;
            align-items: center;
            padding: 8px 12px;
            background: var(--vscode-panel-background);
            border-bottom: 1px solid var(--vscode-panel-border);
            gap: 8px;
        }
        .toolbar button {
            background: var(--vscode-button-background);
            color: var(--vscode-button-foreground);
            border: none;
            padding: 6px 12px;
            cursor: pointer;
            border-radius: 4px;
            font-size: 13px;
        }
        .toolbar button:hover {
            background: var(--vscode-button-hoverBackground);
        }
        .toolbar button.active {
            outline: 2px solid var(--vscode-focusBorder, #58a6ff);
            outline-offset: -2px;
        }
        .toolbar .group { display: inline-flex; gap: 4px; }
        .toolbar .sep {
            width: 1px; height: 20px; background: var(--vscode-panel-border);
            display: inline-block; margin: 0 4px;
        }
        .toolbar .grow { flex: 1; }
        .toolbar .zoom-label {
            min-width: 58px;
            font-variant-numeric: tabular-nums;
            color: var(--vscode-descriptionForeground);
        }
        body[data-palette="cardinal"] .toolbar .palettes button { opacity: .75; }
        body[data-palette="cardinal"] #palCardinal,
        body[data-palette="compact"] #palCompact,
        body[data-palette="hex"] #palHex { opacity: 1; }
        .main {
            display: flex;
            flex: 1;
            overflow: hidden;
        }
        .canvas-container {
            flex: 1;
            position: relative;
            background: #0d1117;
            overflow: hidden;
        }
        canvas {
            cursor: crosshair;
            display: block;
            width: 100%;
            height: 100%;
        }
        .sidebar {
            width: 280px;
            background: var(--vscode-panel-background);
            border-left: 1px solid var(--vscode-panel-border);
            display: flex;
            flex-direction: column;
        }
        .panel {
            padding: 12px;
            border-bottom: 1px solid var(--vscode-panel-border);
        }
        .panel h3 {
            font-size: 11px;
            text-transform: uppercase;
            color: var(--vscode-descriptionForeground);
            margin-bottom: 8px;
        }
        .pattern-list {
            list-style: none;
            padding: 0;
            margin: 0;
            max-height: 200px;
            overflow-y: auto;
        }
        .pattern-item {
            padding: 6px 8px;
            margin-bottom: 2px;
            background: var(--vscode-list-hoverBackground);
            border-radius: 3px;
            font-family: var(--vscode-editor-font-family);
            font-size: 12px;
            cursor: pointer;
            border-left: 3px solid transparent;
        }
        .pattern-item:hover {
            background: var(--vscode-list-activeSelectionBackground);
        }
        .pattern-item.selected {
            border-left-color: var(--vscode-focusBorder);
        }
        .output {
            padding: 12px;
            font-family: var(--vscode-editor-font-family);
            font-size: 12px;
            white-space: pre-wrap;
            overflow-y: auto;
            flex: 1;
        }
        .status {
            padding: 6px 12px;
            background: var(--vscode-statusBar-background);
            color: var(--vscode-statusBar-foreground);
            font-size: 12px;
        }
        .hint {
            position: absolute;
            top: 16px;
            left: 16px;
            background: rgba(13, 17, 23, 0.9);
            padding: 12px;
            border-radius: 6px;
            border: 1px solid #30363d;
            max-width: 280px;
            font-size: 12px;
            line-height: 1.5;
            color: #c9d1d9;
        }
        .hint kbd {
            background: #21262d;
            padding: 2px 6px;
            border-radius: 3px;
            font-family: var(--vscode-editor-font-family);
            border: 1px solid #30363d;
        }
    </style>
</head>
<body>
    <div class="app">
        <div class="toolbar">
            <span class="group">
                <button id="toolDraw" class="active" onclick="setTool('draw')" title="Рисовать узор">✏ Рисовать</button>
                <button id="toolErase" onclick="setTool('erase')" title="Щёлкни по узору, чтобы удалить">⌫ Удалить узор</button>
            </span>
            <span class="sep"></span>
            <span class="group">
                <button onclick="undo()" title="Отменить (Ctrl+Z)">↶ Отменить</button>
                <button onclick="redo()" title="Вернуть (Ctrl+Y)">↷ Вернуть</button>
            </span>
            <span class="sep"></span>
            <span class="group palettes" title="Сколько направлений рисовать">
                <button id="palHex" class="active" onclick="setPalette('hex')">6 направлений</button>
                <button id="palCardinal" onclick="setPalette('cardinal')">4 главных</button>
                <button id="palCompact" onclick="setPalette('compact')">компактно</button>
            </span>
            <span class="sep"></span>
            <span class="group" title="Камера: колесо мыши — зум, средняя кнопка или пробел+ЛКМ — сдвиг">
                <button onclick="zoomAt(1/1.15)" title="Отдалить (-)">−</button>
                <button id="zoomLabel" class="zoom-label" onclick="resetCamera()" title="Сбросить масштаб (Ctrl+0)">100%</button>
                <button onclick="zoomAt(1.15)" title="Приблизить (+)">+</button>
                <button onclick="fitAll()" title="Показать всё (Ctrl+9)">⛶</button>
            </span>
            <span class="grow"></span>
            <button onclick="runProgram()">▶ Запустить</button>
            <button onclick="clearAll()">Очистить</button>
            <button onclick="exportHex()">⬇ Экспорт</button>
        </div>
        <div class="main">
            <div class="canvas-container" id="canvasContainer">
                <canvas id="grid"></canvas>
                <div class="hint">
                    <strong>Как рисовать:</strong><br>
                    • <kbd>Зажми</kbd> и веди мышку<br>
                    • <kbd>Отпусти</kbd> — паттерн готов<br>
                    • <kbd>Backspace</kbd> — отменить<br>
                    • <kbd>Enter</kbd> — добавить<br>
                    <br>
                    <span style="color: #58a6ff">Синий</span> — известный узор<br>
                    <span style="color: #7f7f7f">Серый</span> — неизвестный
                </div>
            </div>
            <div class="sidebar">
                <div class="panel">
                    <h3>Программа</h3>
                    <ul class="pattern-list" id="programList">
                        <li style="color: var(--vscode-descriptionForeground); font-style: italic;">Нет узоров</li>
                    </ul>
                </div>
                <div class="panel">
                    <h3>Вывод</h3>
                    <div class="output" id="output"></div>
                </div>
            </div>
        </div>
        <div class="status" id="status">Готов</div>
    </div>

    <script nonce="${nonce}">
        // VS Code API: без этого postMessage не существовал, поэтому кнопки
        // «Запустить» и сохранение молча ничего не делали. Если API вдруг
        // недоступен (например, страница открыта вне VS Code), рисование
        // всё равно должно работать — поэтому заглушка, а не падение.
        const vscode = (typeof acquireVsCodeApi === "function")
            ? acquireVsCodeApi()
            : { postMessage() {} };

        // Hex geometry
        const HEX_RADIUS = 30;
        const SQRT3 = Math.sqrt(3);
        const DIRECTIONS = ["north_east", "east", "south_east", "south_west", "west", "north_west"];
        const DIR_INDEX = Object.fromEntries(DIRECTIONS.map((name, index) => [name, index]));
        const AXIAL = [
            [1, -1], [1, 0], [0, 1],
            [-1, 1], [-1, 0], [0, -1]
        ];
        const DIR_BY_ANGLE = ["east", "south_east", "south_west", "west", "north_west", "north_east"];

        // State
        const state = {
            vertices: [],
            directions: [],
            current: null,
            pointer: null,
            drawing: false,
            patterns: ${patternsJson},
            selected: -1,
            lastMouse: null,
        };

        // Отправка изменений в расширение: вебвью не может писать в файл сам,
        // поэтому каждое добавление узора уходит сообщением.
        function sendSave() {
            const text = state.patterns.map(signatureOf).join("\\n") + (state.patterns.length ? "\\n" : "");
            vscode.postMessage({ type: "save", content: text, count: state.patterns.length });
        }

        // Инструменты
        let tool = "draw";

        function setTool(next) {
            tool = next;
            for (const id of ["toolDraw", "toolErase"]) {
                const el = document.getElementById(id);
                if (el) el.classList.toggle("active", id === "tool" + next.charAt(0).toUpperCase() + next.slice(1));
            }
        }

        function setPalette(name) {
            document.body.dataset.palette = name;
            for (const id of ["palHex", "palCardinal", "palCompact"]) {
                const el = document.getElementById(id);
                if (el) el.classList.toggle("active", id === "pal" + name.charAt(0).toUpperCase() + name.slice(1));
            }
            draw();
        }

        // Canvas setup
        const canvas = document.getElementById('grid');
        const ctx = canvas.getContext('2d');
        let width = 0;
        let height = 0;

        function resize() {
            const container = document.getElementById('canvasContainer');
            // Пока VS Code не разложил панель, clientWidth = 0. Раньше в этот
            // момент canvas получал нулевой размер и оставался пустым: окно
            // вебвью не посылает window.resize при первом показе.
            const nextWidth = container.clientWidth || window.innerWidth || 800;
            const nextHeight = container.clientHeight || window.innerHeight || 600;
            // Сравниваем с текущими CSS-размерами, а не с canvas.width:
            // canvas.width умножен на devicePixelRatio, из-за чего проверка
            // «размер не изменился» не срабатывала и сетка считалась
            // по старым (большим) размерам — справа и снизу оставался край.
            if (nextWidth === width && nextHeight === height) return;
            width = Math.max(1, nextWidth);
            height = Math.max(1, nextHeight);
            const ratio = window.devicePixelRatio || 1;
            canvas.width = Math.round(width * ratio);
            canvas.height = Math.round(height * ratio);
            canvas.style.width = width + 'px';
            canvas.style.height = height + 'px';
            ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
            draw();
        }

        // Пересчитывать размер при любом изменении контейнера и при
        // появлении вебвью на экране.
        function scheduleResize() {
            resize();
            requestAnimationFrame(resize);
            setTimeout(resize, 50);
            setTimeout(resize, 200);
        }

        if (typeof ResizeObserver !== 'undefined') {
            const container = document.getElementById('canvasContainer');
            new ResizeObserver(() => resize()).observe(container);
        }
        document.addEventListener('visibilitychange', scheduleResize);

        // Geometry helpers
        // --- камера ------------------------------------------------------
        // zoom = масштаб, panX/panY = сдвиг в пикселях экрана.
        // Всё рисование идёт через эту камеру, поэтому колесо и
        // перетаскивание не требуют пересчёта координат узлов.
        const camera = { zoom: 1, panX: 0, panY: 0 };
        const MIN_ZOOM = 0.25;
        const MAX_ZOOM = 4;

        // Базовые координаты клетки в пикселях (без камеры).
        function cellToBase(q, r) {
            return {
                x: SQRT3 * HEX_RADIUS * (q + r / 2),
                y: 1.5 * HEX_RADIUS * r,
            };
        }

        // Применить камеру к базовой точке.
        function applyCamera(baseX, baseY) {
            return {
                x: baseX * camera.zoom + width / 2 + camera.panX,
                y: baseY * camera.zoom + height / 2 + camera.panY,
            };
        }

        function axialToPixel(q, r) {
            const base = cellToBase(q, r);
            return applyCamera(base.x, base.y);
        }

        // Клетка по экранной точке без округления — нужно, чтобы понять,
        // какие клетки вообще видны.
        function pixelToAxialExact(x, y) {
            const baseX = (x - width / 2 - camera.panX) / camera.zoom;
            const baseY = (y - height / 2 - camera.panY) / camera.zoom;
            const r = (2 / 3) * baseY / HEX_RADIUS;
            const q = baseX / (SQRT3 * HEX_RADIUS) - r / 2;
            return { q, r };
        }

        function pixelToAxial(x, y) {
            const exact = pixelToAxialExact(x, y);
            return axialRound(exact.q, exact.r);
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

        // Перебор клеток в прямоугольнике экрана.
        function visibleCells() {
            const corners = [
                pixelToAxialExact(0, 0),
                pixelToAxialExact(width, 0),
                pixelToAxialExact(0, height),
                pixelToAxialExact(width, height),
            ];
            const qs = corners.map((c) => c.q);
            const rs = corners.map((c) => c.r);
            const minR = Math.floor(Math.min(...rs)) - 2;
            const maxR = Math.ceil(Math.max(...rs)) + 2;
            const minQ = Math.floor(Math.min(...qs)) - 2;
            const maxQ = Math.ceil(Math.max(...qs)) + 2;

            const cells = [];
            for (let r = minR; r <= maxR; r++) {
                for (let q = minQ; q <= maxQ; q++) {
                    const p = axialToPixel(q, r);
                    if (p.x < -HEX_RADIUS * 2 || p.x > width + HEX_RADIUS * 2) continue;
                    if (p.y < -HEX_RADIUS * 2 || p.y > height + HEX_RADIUS * 2) continue;
                    cells.push({ q, r, x: p.x, y: p.y });
                }
            }
            return cells;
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
            return \`\${cell.q},\${cell.r}\`;
        }

        function lineKey(cell, direction) {
            return \`\${cell.q},\${cell.r},\${direction}\`;
        }

        // Drawing
        function draw() {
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

            drawHexGrid();
            drawGuideDots();
            drawCommittedPatterns();
            drawCurrentPattern();
        }

        function drawHexGrid() {
            // Сетка строится по тем клеткам, что реально видны на экране.
            // Раньше диапазон считался от центра без учёта камеры, поэтому
            // при сдвиге/зуме появлялась видимая граница — «край сетки».
            // Теперь сетка бесконечна: сколько экрана — столько и клеток.
            for (const cell of visibleCells()) {
                ctx.beginPath();
                ctx.arc(cell.x, cell.y, 2.2, 0, Math.PI * 2);
                ctx.fillStyle = "rgba(170, 190, 210, 0.34)";
                ctx.fill();
            }
        }

        // Шесть узлов вокруг текущей точки. Здесь же — выбор палитры
        // направлений: «6 направлений» (весь гекс) или «4 главных».
        // Радиус попадания в узел. Клетка гекса — примерно HEX_RADIUS.
        // 0.55 значит «курсор рядом с точкой, но не обязательно точно на ней»:
        // слишком маленький радиус заставляет целиться, слишком большой —
        // снова рисует где попало.
        const SELECT_RADIUS = HEX_RADIUS * 0.55;

        function guideCircles() {
            if (!state.drawing || !state.current) return [];
            const anchor = state.current;
            const used = new Set(state.vertices.map(cellKey));
            const seen = linesSeen();
            const out = [];
            for (let index = 0; index < 6; index++) {
                const direction = DIRECTIONS[index];
                if (document.body.dataset.palette === "cardinal" && index % 2 === 1) {
                    // «4 главных»: оставляем восток, юг, запад, север.
                    continue;
                }
                const target = addDir(anchor, direction);
                // Возврат в стартовую клетку — это замыкание контура,
                // поэтому он должен быть доступен, даже если клетка занята.
                const closesLoop =
                    state.vertices.length > 2 &&
                    sameCell(target, state.vertices[0]);
                if (!closesLoop && used.has(cellKey(target))) continue;
                if (!closesLoop) {
                    if (seen.has(lineKey(anchor, direction))) continue;
                    if (seen.has(lineKey(target, opposite(direction)))) continue;
                }
                const point = axialToPixel(target.q, target.r);
                out.push({ x: point.x, y: point.y, direction, target });
            }
            return out;
        }

        function drawGuideDots() {
            if (!state.pointer) return;
            const center = pixelToAxial(state.pointer.x, state.pointer.y);
            const used = new Set(state.vertices.map(cellKey));
            const anchor = state.drawing && state.current ? state.current : center;
            const anchorScreen = axialToPixel(anchor.q, anchor.r);

            // Во время рисования показываем ровно те узлы, куда можно шагнуть.
            if (state.drawing && state.current) {
                for (const circle of guideCircles()) {
                    const distance = Math.hypot(
                        circle.x - state.pointer.x,
                        circle.y - state.pointer.y
                    );
                    const hot = distance <= SELECT_RADIUS;
                    ctx.beginPath();
                    ctx.arc(circle.x, circle.y, hot ? 6.5 : 4, 0, Math.PI * 2);
                    ctx.fillStyle = hot
                        ? "rgba(88, 166, 255, 0.95)"
                        : "rgba(210, 200, 200, 0.45)";
                    ctx.fill();
                    if (hot) {
                        ctx.beginPath();
                        ctx.arc(circle.x, circle.y, 11, 0, Math.PI * 2);
                        ctx.strokeStyle = "rgba(88, 166, 255, 0.55)";
                        ctx.lineWidth = 1.5;
                        ctx.stroke();
                    }
                }
                return;
            }

            for (let dq = -3; dq <= 3; dq++) {
                for (let dr = -3; dr <= 3; dr++) {
                    const cell = { q: anchor.q + dq, r: anchor.r + dr };
                    if (hexDistance(anchor, cell) > 3) continue;
                    if (used.has(cellKey(cell))) continue;

                    const p = axialToPixel(cell.q, cell.r);
                    const delta = Math.hypot(p.x - anchorScreen.x, p.y - anchorScreen.y);
                    const scaled = Math.max(0, Math.min(1, 1 - (delta - HEX_RADIUS) / (3 * HEX_RADIUS)));
                    if (scaled <= 0.01) continue;

                    const alpha = 0.16 + 0.72 * scaled;
                    const radius = 1.4 + 2.6 * scaled;

                    ctx.beginPath();
                    ctx.arc(p.x, p.y, radius, 0, Math.PI * 2);
                    ctx.fillStyle = \`rgba(210, 200, 200, \${alpha})\`;
                    ctx.fill();
                }
            }
        }

        function drawCommittedPatterns() {
            state.patterns.forEach((pattern, index) => {
                // Раньше узоры без координат молча пропускались: после
                // перечитывания файла линии исчезали, а подписи в списке
                // оставались. Теперь точки считаются из углов, если
                // сохранённых координат нет.
                const points = patternPoints(pattern, index);
                if (points.length < 2) return;
                drawPolyline(points, "action", 0.78);
            });
        }

        function drawCurrentPattern() {
            if (state.vertices.length < 2) {
                if (state.vertices.length === 1) {
                    const p = axialToPixel(state.vertices[0].q, state.vertices[0].r);
                    drawStartDot(p.x, p.y, 1);
                }
                return;
            }
            const points = state.vertices.map((cell) => axialToPixel(cell.q, cell.r));
            const kind = state.drawing ? "live" : "action";
            drawPolyline(points, kind, 1);
        }

        function drawPolyline(points, kind, alpha = 1) {
            if (points.length < 2) {
                if (points.length === 1) drawStartDot(points[0].x, points[0].y, 1);
                return;
            }

            const colors = {
                action: { inner: "#fecbe6", outer: "#7385de", glow: "#7385de" },
                live: { inner: "#fecbe6", outer: "#64c8ff", glow: "#64c8ff" },
            };
            const palette = colors[kind] || colors.action;

            // Glow
            ctx.save();
            ctx.beginPath();
            ctx.moveTo(points[0].x, points[0].y);
            for (let i = 1; i < points.length; i++) {
                ctx.lineTo(points[i].x, points[i].y);
            }
            ctx.strokeStyle = \`rgba(100, 200, 255, \${0.22 * alpha})\`;
            ctx.lineWidth = 14;
            ctx.lineCap = "round";
            ctx.lineJoin = "round";
            ctx.shadowColor = \`rgba(100, 200, 255, \${0.45 * alpha})\`;
            ctx.shadowBlur = 18;
            ctx.stroke();
            ctx.restore();

            // Main stroke
            ctx.beginPath();
            ctx.moveTo(points[0].x, points[0].y);
            for (let i = 1; i < points.length; i++) {
                ctx.lineTo(points[i].x, points[i].y);
            }
            const gradient = ctx.createLinearGradient(
                points[0].x, points[0].y,
                points[points.length - 1].x, points[points.length - 1].y
            );
            gradient.addColorStop(0, palette.outer);
            gradient.addColorStop(1, palette.inner);
            ctx.strokeStyle = gradient;
            ctx.lineWidth = 5.5;
            ctx.lineCap = "round";
            ctx.lineJoin = "round";
            ctx.stroke();

            // Dots
            for (let i = 1; i < points.length; i++) {
                ctx.beginPath();
                ctx.arc(points[i].x, points[i].y, i === points.length - 1 ? 4.5 : 2.6, 0, Math.PI * 2);
                ctx.fillStyle = i === points.length - 1 ? palette.inner : "rgba(210, 200, 200, 0.5)";
                ctx.fill();
            }
            drawStartDot(points[0].x, points[0].y, 1);
        }

        function drawStartDot(x, y, scale) {
            ctx.save();
            ctx.beginPath();
            ctx.arc(x, y, 9 * scale, 0, Math.PI * 2);
            ctx.fillStyle = "rgba(91, 123, 215, 0.18)";
            ctx.fill();
            ctx.beginPath();
            ctx.arc(x, y, 5.2 * scale, 0, Math.PI * 2);
            ctx.fillStyle = "#5b7bd7";
            ctx.shadowColor = "rgba(91, 123, 215, 0.9)";
            ctx.shadowBlur = 12;
            ctx.fill();
            ctx.restore();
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

            // Возврат в стартовую клетку разрешён: так замыкается контур.
            // Раньше любое совпадение с уже пройденной клеткой блокировалось,
            // поэтому замкнуть фигуру было невозможно.
            const isClosingLoop =
                state.vertices.length > 2 &&
                sameCell(target, state.vertices[0]);

            if (!isClosingLoop) {
                const seen = linesSeen();
                if (seen.has(lineKey(state.current, direction))) return false;
                if (seen.has(lineKey(target, opposite(direction)))) return false;
                if (state.vertices.some((cell) => sameCell(cell, target))) return false;
            }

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
            const circles = guideCircles();
            if (!circles.length) return false;

            // Шаг делается только когда курсор рядом с узлом-целью.
            // Раньше при промахе срабатывал «жест»: направление бралось по
            // вектору от текущей точки, поэтому линия рисовалась в любом
            // месте, где бы ни шёл курсор. Теперь жест убран — только
            // точное попадание в подсвеченный узел.
            let best = null;
            let bestScore = Infinity;
            for (const circle of circles) {
                const distance = Math.hypot(circle.x - pointer.x, circle.y - pointer.y);
                if (distance > SELECT_RADIUS) continue;
                if (distance < bestScore) {
                    bestScore = distance;
                    best = circle;
                }
            }
            if (!best) return false;
            return appendDirection(best.direction);
        }

        function resetStroke() {
            state.vertices = [];
            state.directions = [];
            state.current = null;
            state.drawing = false;
            draw();
        }

        // Events
        //
        // Камера:
        //   колесо мыши      — приблизить/отдалить к курсору
        //   средняя кнопка   — тащить холст
        //   пробел + ЛКМ     — тоже тащить (не мешает рисованию)
        //   Ctrl+0 / кнопка 1:1 — сбросить
        let panning = false;
        let panStart = { x: 0, y: 0, panX: 0, panY: 0 };
        let spaceDown = false;

        function zoomAt(factor, anchorX, anchorY) {
            const ax = typeof anchorX === "number" ? anchorX : width / 2;
            const ay = typeof anchorY === "number" ? anchorY : height / 2;
            const next = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, camera.zoom * factor));
            if (next === camera.zoom) return;
            // держим точку под курсором на месте
            const ratio = next / camera.zoom;
            camera.panX = ax - width / 2 - (ax - width / 2 - camera.panX) * ratio;
            camera.panY = ay - height / 2 - (ay - height / 2 - camera.panY) * ratio;
            camera.zoom = next;
            updateZoomLabel();
            draw();
        }

        function resetCamera() {
            camera.zoom = 1;
            camera.panX = 0;
            camera.panY = 0;
            updateZoomLabel();
            draw();
        }

        function fitAll() {
            // Подогнать все узоры под окно.
            const cells = [];
            state.patterns.forEach((pattern, index) => {
                const origin = originForIndex(index);
                let cell = { q: origin.q, r: origin.r };
                cells.push(cell);
                let direction = pattern.start;
                for (const angle of (pattern.angles || "").split("")) {
                    cell = addDir(cell, direction);
                    cells.push(cell);
                    direction = rotateDir(direction, angle);
                }
                cells.push(addDir(cell, direction));
            });
            if (!cells.length) {
                resetCamera();
                return;
            }
            const minQ = Math.min(...cells.map((c) => c.q));
            const maxQ = Math.max(...cells.map((c) => c.q));
            const minR = Math.min(...cells.map((c) => c.r));
            const maxR = Math.max(...cells.map((c) => c.r));
            const spanQ = Math.max(1, maxQ - minQ);
            const spanR = Math.max(1, maxR - minR);
            const pad = 2;
            const zoomX = width / (SQRT3 * HEX_RADIUS * (spanQ + spanR / 2 + pad * 2));
            const zoomY = height / (1.5 * HEX_RADIUS * (spanR + pad * 2));
            camera.zoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, Math.min(zoomX, zoomY)));
            const midQ = (minQ + maxQ) / 2;
            const midR = (minR + maxR) / 2;
            camera.panX = -SQRT3 * HEX_RADIUS * (midQ + midR / 2) * camera.zoom;
            camera.panY = -1.5 * HEX_RADIUS * midR * camera.zoom;
            updateZoomLabel();
            draw();
        }

        function updateZoomLabel() {
            const label = document.getElementById("zoomLabel");
            if (label) label.textContent = Math.round(camera.zoom * 100) + "%";
        }

        canvas.addEventListener("wheel", (event) => {
            event.preventDefault();
            const rect = canvas.getBoundingClientRect();
            const factor = event.deltaY < 0 ? 1.12 : 1 / 1.12;
            zoomAt(factor, event.clientX - rect.left, event.clientY - rect.top);
        }, { passive: false });

        canvas.addEventListener("pointerdown", (event) => {
            const rect = canvas.getBoundingClientRect();
            const pos = { x: event.clientX - rect.left, y: event.clientY - rect.top };

            // Панорама: средняя кнопка или пробел + левая.
            if (event.button === 1 || (event.button === 0 && spaceDown)) {
                event.preventDefault();
                panning = true;
                panStart = { x: pos.x, y: pos.y, panX: camera.panX, panY: camera.panY };
                canvas.setPointerCapture?.(event.pointerId);
                return;
            }

            if (event.button !== 0) return;
            const cell = pixelToAxial(pos.x, pos.y);

            if (state.directions.length && !state.drawing) {
                resetStroke();
            } else if (!state.directions.length) {
                state.vertices = [];
                state.current = null;
            }

            state.drawing = true;
            state.pointer = pos;
            state.vertices = [cell];
            state.directions = [];
            state.current = cell;
            draw();
        });

        canvas.addEventListener("pointermove", (event) => {
            const rect = canvas.getBoundingClientRect();
            const pos = { x: event.clientX - rect.left, y: event.clientY - rect.top };

            if (panning) {
                camera.panX = panStart.panX + (pos.x - panStart.x);
                camera.panY = panStart.panY + (pos.y - panStart.y);
                draw();
                return;
            }

            state.pointer = pos;
            if (state.drawing) {
                extendTowards(pos);
            }
            draw();
        });

        function finishDrawing() {
            if (panning) {
                panning = false;
                return;
            }
            if (!state.drawing) return;
            state.drawing = false;
            if (!state.directions.length) {
                resetStroke();
                return;
            }
            draw();
            const pattern = currentPattern();
            if (pattern) {
                addPattern(pattern);
            }
        }

        canvas.addEventListener("pointerup", finishDrawing);
        canvas.addEventListener("pointercancel", finishDrawing);

        // Удаление: в режиме «Удалить узор» щелчок по узору убирает его.
        // Ищем ближайший узел к точке клика.
        canvas.addEventListener("click", (event) => {
            if (tool !== "erase") return;
            const rect = canvas.getBoundingClientRect();
            const pos = { x: event.clientX - rect.left, y: event.clientY - rect.top };
            removeNearest(pos);
        });

        function removeNearest(pos) {
            let bestIndex = -1;
            let bestDistance = Infinity;
            state.patterns.forEach((pattern, index) => {
                const points = patternPoints(pattern);
                for (const point of points) {
                    const distance = Math.hypot(point.x - pos.x, point.y - pos.y);
                    if (distance < bestDistance) {
                        bestDistance = distance;
                        bestIndex = index;
                    }
                }
            });
            if (bestIndex >= 0 && bestDistance < HEX_RADIUS * 1.2) {
                deletePattern(bestIndex);
            }
        }

        window.addEventListener("keydown", (event) => {
            if (event.target instanceof HTMLInputElement) return;
            const mod = event.ctrlKey || event.metaKey;

            // --- камера ---
            if (event.code === "Space") {
                // пробел + ЛКМ = тащить холст
                spaceDown = true;
                canvas.style.cursor = "grab";
                event.preventDefault();
                return;
            }
            if (mod && event.key === "0") {
                event.preventDefault();
                resetCamera();
                return;
            }
            if (mod && event.key === "9") {
                event.preventDefault();
                fitAll();
                return;
            }
            if (event.key === "+" || event.key === "=") {
                event.preventDefault();
                zoomAt(1.15);
                return;
            }
            if (event.key === "-" || event.key === "_") {
                event.preventDefault();
                zoomAt(1 / 1.15);
                return;
            }

            if (mod && event.key.toLowerCase() === "z" && !event.shiftKey) {
                event.preventDefault();
                undo();
                return;
            }
            if (mod && (event.key.toLowerCase() === "y" ||
                (event.key.toLowerCase() === "z" && event.shiftKey))) {
                event.preventDefault();
                redo();
                return;
            }
            if (event.key === "Enter" && !mod) {
                event.preventDefault();
                const pattern = currentPattern();
                if (pattern) addPattern(pattern);
            } else if (event.key === "Backspace") {
                event.preventDefault();
                if (state.directions.length) {
                    state.vertices.pop();
                    state.directions.pop();
                    state.current = state.vertices[state.vertices.length - 1] || null;
                    draw();
                } else {
                    deleteLast();
                }
            } else if (event.key === "Escape") {
                resetStroke();
            }
        });

        window.addEventListener("keyup", (event) => {
            if (event.code === "Space") {
                spaceDown = false;
                canvas.style.cursor = "crosshair";
            }
        });

        window.addEventListener("blur", () => {
            spaceDown = false;
            panning = false;
            canvas.style.cursor = "crosshair";
        });

        window.addEventListener("resize", resize);

        // Обновления из расширения (файл изменился снаружи).
        //
        // Раньше это затирало локальное состояние и после каждого
        // автосохранения: расширение присылало разобранные узоры без
        // координат, линии исчезали, а подписи в списке оставались.
        // Теперь снаружи принимаем только реально другое содержимое,
        // и подписи рисуем по сохранённым координатам.
        window.addEventListener("message", (event) => {
            const message = event.data;
            if (!message || message.type !== "update") return;
            if (!Array.isArray(message.patterns)) return;
            if (message.fromSelf) return;

            const incoming = message.patterns.map((p) => ({ ...p }));
            const current = state.patterns.map(signatureOf).join("\\n");
            const next = incoming.map(signatureOf).join("\\n");
            if (current === next) return;   // это наше же сохранение — не трогаем

            // Снаружи пришли только подписи. Пытаемся сохранить координаты
            // по совпадению подписи, чтобы линии не пропадали.
            const kept = [...state.patterns];
            state.patterns = incoming.map((pattern) => {
                const index = kept.findIndex((p) => signatureOf(p) === signatureOf(pattern));
                if (index >= 0) {
                    const match = kept.splice(index, 1)[0];
                    return { ...pattern, _vertices: match._vertices };
                }
                return pattern;
            });
            state.selected = state.patterns.length - 1;
            renderProgramList();
            updateStatus();
            draw();
        });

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
            return \`\${pattern.start} \${pattern.angles}\`;
        }

        // Точки узора в пикселях: сохранённые координаты или пересчёт из
        // углов, если файл пришёл извне.
        function patternPoints(pattern, index) {
            if (pattern._vertices && pattern._vertices.length >= 2) {
                return pattern._vertices.map((cell) => axialToPixel(cell.q, cell.r));
            }
            const origin = originForIndex(typeof index === "number" ? index : 0);
            return patternPolyline(pattern.start, pattern.angles, origin);
        }

        function patternPolyline(start, angles, origin) {
            let cell = origin ? { q: origin.q, r: origin.r } : { q: 0, r: 0 };
            const points = [axialToPixel(cell.q, cell.r)];
            let direction = start;
            const steps = (angles || "").split("");
            for (const angle of steps) {
                cell = addDir(cell, direction);
                points.push(axialToPixel(cell.q, cell.r));
                direction = rotateDir(direction, angle);
            }
            cell = addDir(cell, direction);
            points.push(axialToPixel(cell.q, cell.r));
            return points;
        }

        // Разложить узоры из файла (без координат) в аккуратный столбец,
        // иначе все они рисуются из одной точки и накладываются.
        function layoutOrigins(count) {
            const origins = [];
            let q = 0;
            let r = 0;
            for (let i = 0; i < count; i++) {
                origins.push({ q, r });
                r += 4;
                if (r > 14) {
                    r = -12;
                    q += 6;
                }
            }
            return origins;
        }

        let layoutCache = { key: "", origins: [] };

        function originForIndex(index) {
            const key = state.patterns.map(signatureOf).join("|");
            if (layoutCache.key !== key) {
                layoutCache = { key, origins: layoutOrigins(state.patterns.length) };
            }
            return layoutCache.origins[index] || { q: 0, r: 0 };
        }

        function rotateDir(direction, angle) {
            const turn = { w: 0, q: -1, e: 1, a: -2, d: 2, s: 3 }[angle] ?? 0;
            const index = (DIR_INDEX[direction] + turn + 6) % 6;
            return DIRECTIONS[index];
        }
        function addPattern(pattern) {
            if (!pattern) return;
            const stored = { ...pattern };
            if (state.vertices.length > 1) {
                stored._vertices = state.vertices.map((cell) => ({ q: cell.q, r: cell.r }));
            }
            state.patterns.push(stored);
            state.selected = state.patterns.length - 1;
            renderProgramList();
            resetStroke();
            updateStatus();
            recordHistory();
            sendSave();
        }

        /* ------------------------------------------------------------------ */
        /* История (Undo/Redo) и удаление                                      */
        /* ------------------------------------------------------------------ */
        const history = { undo: [], redo: [] };

        function snapshot() {
            return JSON.stringify(state.patterns);
        }

        function recordHistory() {
            history.undo.push(snapshot());
            if (history.undo.length > 200) history.undo.shift();
            history.redo.length = 0;
        }

        function undo() {
            if (!history.undo.length) return;
            history.redo.push(snapshot());
            state.patterns = JSON.parse(history.undo.pop());
            state.selected = state.patterns.length - 1;
            renderProgramList();
            updateStatus();
            draw();
            sendSave();
        }

        function redo() {
            if (!history.redo.length) return;
            history.undo.push(snapshot());
            state.patterns = JSON.parse(history.redo.pop());
            state.selected = state.patterns.length - 1;
            renderProgramList();
            updateStatus();
            draw();
            sendSave();
        }

        function deletePattern(index) {
            if (index < 0 || index >= state.patterns.length) return;
            recordHistory();
            state.patterns.splice(index, 1);
            state.selected = Math.min(index, state.patterns.length - 1);
            renderProgramList();
            updateStatus();
            draw();
            sendSave();
        }

        function deleteLast() {
            deletePattern(state.patterns.length - 1);
        }

        function clearAll() {
            if (!state.patterns.length) return;
            recordHistory();
            state.patterns = [];
            state.selected = -1;
            resetStroke();
            renderProgramList();
            document.getElementById("output").textContent = "";
            updateStatus();
            draw();
            sendSave();
        }

        function renderProgramList() {
            const list = document.getElementById("programList");
            if (state.patterns.length === 0) {
                list.innerHTML = '<li style="color: var(--vscode-descriptionForeground); font-style: italic;">Нет узоров</li>';
                return;
            }
            list.innerHTML = state.patterns.map((pattern, index) => \`
                <li class="pattern-item" onclick="selectPattern(\${index})">
                    <span style="display: inline-block; width: 22px; height: 22px; line-height: 22px; text-align: center; background: #4e4e4e; color: #ccc; border-radius: 50%; font-size: 11px; margin-right: 8px;">\${index + 1}</span>
                    <span style="font-family: monospace; color: #58a6ff;">\${signatureOf(pattern)}</span>
                </li>
            \`).join('');
        }

        function selectPattern(index) {
            state.selected = index;
            renderProgramList();
        }

        function updateStatus() {
            const count = state.patterns.length;
            document.getElementById("status").textContent = \`\${count} узор\${count !== 1 ? 'ов' : ''}\`;
        }

        function runProgram() {
            const output = document.getElementById("output");
            if (!state.patterns.length) {
                output.textContent = "Нет программы для запуска";
                return;
            }
            // Сначала сохраняем нарисованное, чтобы запустился именно
            // актуальный файл, а не то, что было на диске.
            sendSave();
            setTimeout(() => vscode.postMessage({ type: "run" }), 120);
        }

        function exportHex() {
            if (!state.patterns.length) {
                alert("Нет узоров для экспорта");
                return;
            }
            const text = state.patterns.map(signatureOf).join("\\n") + "\\n";
            const blob = new Blob([text], { type: "text/plain" });
            const url = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = url;
            link.download = "program.hex";
            link.click();
            URL.revokeObjectURL(url);
        }

        // Init
        scheduleResize();
        renderProgramList();
        draw();
    </script>
</body>
</html>`;
    }

    private getNonce(): string {
        let text = '';
        const possible = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
        for (let i = 0; i < 32; i++) {
            text += possible.charAt(Math.floor(Math.random() * possible.length));
        }
        return text;
    }
}

interface HexPattern {
    start: string;
    angles: string;
}