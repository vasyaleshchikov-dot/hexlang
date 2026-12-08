/* Достаём HTML ровно таким, каким его отдаёт расширение, и пишем в файл.
 * Так видно реальные CSS и разметку, а не мою ручную заготовку. */
const fs = require('fs');
const path = require('path');
const Module = require('module');

const vscodeStub = {
  window: {
    createOutputChannel: () => ({ show() {}, append() {}, appendLine() {}, dispose() {} }),
    onDidChangeActiveTextEditor: () => ({ dispose() {} }),
    registerCustomEditorProvider: () => ({ dispose() {} }),
    showInformationMessage: async () => undefined,
    showWarningMessage: async () => undefined,
    showErrorMessage: async () => undefined,
    showSaveDialog: async () => undefined,
    activeTextEditor: undefined,
  },
  workspace: {
    workspaceFolders: [],
    onDidChangeTextDocument: () => ({ dispose() {} }),
    getConfiguration: () => ({ get: () => undefined }),
    applyEdit: async () => true,
    fs: { writeFile: async () => undefined },
  },
  commands: { registerCommand: () => ({ dispose() {} }), executeCommand: async () => undefined },
  Uri: { file: (p) => ({ fsPath: p }) },
  Range: class {},
  WorkspaceEdit: class { replace() {} },
  CustomTextEditorProvider: class {},
};

const originalLoad = Module._load;
Module._load = function (request) {
  if (request === 'vscode') return vscodeStub;
  return originalLoad.apply(this, arguments);
};

const { HexViewerProvider } = require('./out/hexViewer.js');

(async () => {
  const provider = new HexViewerProvider({ subscriptions: [] });
  let html = null;
  const document = {
    getText: () => '',
    fileName: path.join(process.cwd(), 'x.hex'),
    uri: { fsPath: 'x.hex' },
    lineCount: 1,
    save: async () => true,
  };
  const panel = {
    webview: {
      options: {},
      cspSource: 'vscode-resource:',
      asWebviewUri: (u) => u,
      set html(value) { html = value; },
      get html() { return html; },
      postMessage: () => {},
      onDidReceiveMessage: () => ({ dispose() {} }),
    },
    onDidDispose: () => ({ dispose() {} }),
  };
  await provider.resolveCustomTextEditor(document, panel, { isCancellationRequested: false });
  fs.mkdirSync('tmp', { recursive: true });
  fs.writeFileSync('tmp/real.html', html, 'utf8');
  console.log('real.html:', html.length, 'байт');
  // Покажем ключевые фрагменты CSS
  for (const needle of ['.canvas-container', 'canvas {', '.main {', '.app {', 'body {']) {
    const i = html.indexOf(needle);
    if (i >= 0) console.log('---', needle, '---\n' + html.slice(i, i + 220));
  }
})().catch((e) => { console.error('ОШИБКА:', e.message); process.exit(1); });
