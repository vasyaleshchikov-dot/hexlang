// Hexlang Desktop App - Electron integration
const { ipcRenderer } = require('electron');

let currentFile = null;
let isModified = false;

// Initialize
window.addEventListener('DOMContentLoaded', () => {
    if (window.editor) {
        window.editor.initEditor();
    }
    setupAppEvents();
    setupToolbar();
});

function setupAppEvents() {
    // File opened from main process
    ipcRenderer.on('file-opened', (event, { path: filePath, content }) => {
        currentFile = filePath;
        isModified = false;
        updateTitle();
        if (window.editor) {
            window.editor.loadProgram(content);
        }
        setStatus(`Opened: ${filePath}`);
    });
    
    // Menu commands
    ipcRenderer.on('menu-new', () => {
        newFile();
    });
    
    ipcRenderer.on('menu-save', () => {
        saveFile();
    });
    
    ipcRenderer.on('menu-save-as', () => {
        saveFileAs();
    });
    
    ipcRenderer.on('menu-undo', () => {
        // TODO: Implement undo
        setStatus('Undo not yet implemented');
    });
    
    ipcRenderer.on('menu-redo', () => {
        // TODO: Implement redo
        setStatus('Redo not yet implemented');
    });
    
    ipcRenderer.on('menu-clear', () => {
        if (window.editor) {
            window.editor.state.patterns = [];
            window.editor.state.selected = -1;
            window.editor.resetStroke();
            window.editor.renderProgramList();
            window.editor.updateCount();
        }
        setStatus('Cleared all patterns');
    });
    
    ipcRenderer.on('menu-run', () => {
        runProgram();
    });
    
    ipcRenderer.on('menu-run-trace', () => {
        runProgram(true);
    });
    
    ipcRenderer.on('menu-export-svg', () => {
        exportSvg();
    });
    
    ipcRenderer.on('menu-export-png', () => {
        exportPng();
    });
    
    ipcRenderer.on('menu-zoom-in', () => {
        if (window.editor) {
            window.editor.state.zoom = Math.min(window.editor.state.zoom * 1.2, 3.0);
            window.editor.draw();
        }
    });
    
    ipcRenderer.on('menu-zoom-out', () => {
        if (window.editor) {
            window.editor.state.zoom = Math.max(window.editor.state.zoom / 1.2, 0.3);
            window.editor.draw();
        }
    });
    
    ipcRenderer.on('menu-zoom-reset', () => {
        if (window.editor) {
            window.editor.state.zoom = 1.0;
            window.editor.state.offset = { x: 0, y: 0 };
            window.editor.draw();
        }
    });
}

function setupToolbar() {
    // New
    document.getElementById('btnNew')?.addEventListener('click', newFile);
    
    // Open
    document.getElementById('btnOpen')?.addEventListener('click', () => {
        // Triggered from main process menu
        ipcRenderer.send('show-open-dialog');
    });
    
    // Save
    document.getElementById('btnSave')?.addEventListener('click', saveFile);
    
    // Run
    document.getElementById('btnRun')?.addEventListener('click', () => runProgram());
    document.getElementById('btnRunTrace')?.addEventListener('click', () => runProgram(true));
    
    // Export
    document.getElementById('btnExportSvg')?.addEventListener('click', exportSvg);
    document.getElementById('btnExportPng')?.addEventListener('click', exportPng);
    
    // Zoom
    document.getElementById('btnZoomIn')?.addEventListener('click', () => {
        if (window.editor) {
            window.editor.state.zoom = Math.min(window.editor.state.zoom * 1.2, 3.0);
            window.editor.draw();
        }
    });
    
    document.getElementById('btnZoomOut')?.addEventListener('click', () => {
        if (window.editor) {
            window.editor.state.zoom = Math.max(window.editor.state.zoom / 1.2, 0.3);
            window.editor.draw();
        }
    });
    
    document.getElementById('btnZoomReset')?.addEventListener('click', () => {
        if (window.editor) {
            window.editor.state.zoom = 1.0;
            window.editor.state.offset = { x: 0, y: 0 };
            window.editor.draw();
        }
    });
    
    // Clear
    document.getElementById('btnClear')?.addEventListener('click', () => {
        if (window.editor) {
            window.editor.state.patterns = [];
            window.editor.state.selected = -1;
            window.editor.resetStroke();
        }
        setStatus('Cleared all patterns');
    });
    
    // Undo
    document.getElementById('btnUndo')?.addEventListener('click', () => {
        setStatus('Undo not yet implemented');
    });
    
    // Delete last
    document.getElementById('btnDeleteLast')?.addEventListener('click', () => {
        if (window.editor && window.editor.state.patterns.length) {
            window.editor.removePattern(window.editor.state.patterns.length - 1);
        }
    });
    
    // Clear output
    document.getElementById('btnClearOutput')?.addEventListener('click', () => {
        document.getElementById('outputContent').innerHTML = '';
    });
}

function newFile() {
    currentFile = null;
    isModified = false;
    if (window.editor) {
        window.editor.state.patterns = [];
        window.editor.state.selected = -1;
        window.editor.resetStroke();
    }
    updateTitle();
    setStatus('New file created');
}

async function saveFile() {
    if (!currentFile) {
        saveFileAs();
        return;
    }
    
    if (window.editor) {
        const content = window.editor.getProgramText();
        const result = await ipcRenderer.invoke('save-file', { path: currentFile, content });
        if (result.success) {
            isModified = false;
            updateTitle();
            setStatus(`Saved: ${currentFile}`);
        } else {
            setStatus(`Error saving: ${result.error}`);
        }
    }
}

async function saveFileAs() {
    const result = await ipcRenderer.invoke('show-save-dialog');
    if (!result.canceled) {
        currentFile = result.filePath;
        if (!currentFile.endsWith('.hex')) {
            currentFile += '.hex';
        }
        saveFile();
    }
}

async function runProgram(trace = false) {
    if (!window.editor || !window.editor.state.patterns.length) {
        setStatus('No patterns to run');
        return;
    }
    
    // Save temporary file
    const temp = require('os').tmpdir();
    const tempFile = require('path').join(temp, 'hexlang_temp.hex');
    const content = window.editor.getProgramText();
    require('fs').writeFileSync(tempFile, content);
    
    setStatus('Running...', 'busy');
    
    try {
        const result = await ipcRenderer.invoke('run-hexlang', tempFile);
        if (result.success) {
            appendOutput(result.output, 'success');
            setStatus(`Done · ${result.output.split('\n').length} lines`, 'success');
        } else {
            appendOutput(result.output, 'error');
            setStatus('Error', 'error');
        }
    } catch (error) {
        appendOutput(error.toString(), 'error');
        setStatus('Error', 'error');
    }
}

function exportSvg() {
    if (!window.editor || !window.editor.state.patterns.length) {
        setStatus('No patterns to export');
        return;
    }
    
    // Generate SVG
    const patterns = window.editor.state.patterns;
    let svgContent = '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="600">';
    svgContent += '<rect width="100%" height="100%" fill="#0d1117"/>';
    
    // Simple layout
    const cols = Math.ceil(Math.sqrt(patterns.length));
    const cellW = 800 / cols;
    
    patterns.forEach((pattern, i) => {
        const col = i % cols;
        const row = Math.floor(i / cols);
        const cx = col * cellW + cellW / 2;
        const cy = row * 200 + 100;
        
        // Draw pattern (simplified)
        const sig = window.editor.signatureOf(pattern);
        svgContent += `<text x="${cx}" y="${cy}" fill="#58a6ff" font-family="monospace" font-size="12" text-anchor="middle">${sig}</text>`;
    });
    
    svgContent += '</svg>';
    
    // Save file
    const fs = require('fs');
    const path = require('path');
    const { dialog } = require('electron');
    
    // This needs to be done in main process
    ipcRenderer.send('export-svg', svgContent);
}

function exportPng() {
    setStatus('PNG export not yet implemented');
}

function appendOutput(text, type = '') {
    const output = document.getElementById('outputContent');
    const div = document.createElement('div');
    div.className = type;
    div.textContent = text;
    output.appendChild(div);
    output.scrollTop = output.scrollHeight;
}

function setStatus(text, type = '') {
    const status = document.getElementById('statusText');
    const statusBar = document.querySelector('.status-bar');
    status.textContent = text;
    statusBar.className = 'status-bar';
    if (type) {
        statusBar.classList.add(type);
    }
}

function updateTitle() {
    const title = currentFile ? require('path').basename(currentFile) : 'Untitled.hex';
    document.getElementById('fileInfo').textContent = title + (isModified ? ' *' : '');
    document.title = `${title}${isModified ? ' *' : ''} - Hexlang Editor`;
}

// Callbacks for editor
window.appCallbacks = {
    onRun: runProgram,
};

// Handle drag and drop
document.addEventListener('dragover', (e) => {
    e.preventDefault();
    e.stopPropagation();
});

document.addEventListener('drop', (e) => {
    e.preventDefault();
    e.stopPropagation();
    
    const files = e.dataTransfer.files;
    if (files.length > 0) {
        const file = files[0];
        if (file.name.endsWith('.hex')) {
            const reader = new FileReader();
            reader.onload = (event) => {
                currentFile = file.path || file.name;
                isModified = false;
                updateTitle();
                if (window.editor) {
                    window.editor.loadProgram(event.target.result);
                }
                setStatus(`Opened: ${file.name}`);
            };
            reader.readAsText(file);
        }
    }
});