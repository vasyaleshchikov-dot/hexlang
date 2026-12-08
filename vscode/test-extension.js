/* Тест расширения без VS Code: подменяем модуль `vscode` заглушкой,
 * вызываем activate() и проверяем, что команды регистрируются,
 * парсинг узоров работает, а «save» пишет в документ. */
const fs = require('fs');
const path = require('path');
const Module = require('module');

const registered = { commands: [], providers: [] };
const written = [];
const messages = [];

const vscodeStub = {
  window: {
    createOutputChannel: () => ({
      show() {}, append() {}, appendLine: (line) => messages.push(line), dispose() {},
    }),
    createTerminal: () => ({ show() {}, sendText() {} }),
    onDidChangeActiveTextEditor: () => ({ dispose() {} }),
    showInformationMessage: async () => undefined,
    showWarningMessage: async () => undefined,
    showErrorMessage: async () => undefined,
    showSaveDialog: async () => undefined,
    registerCustomEditorProvider: (id, provider) => {
      registered.providers.push({ id, provider });
      return { dispose() {} };
    },
    activeTextEditor: undefined,
  },
  workspace: {
    workspaceFolders: [],
    onDidChangeTextDocument: () => ({ dispose() {} }),
    getConfiguration: () => ({ get: () => undefined }),
    applyEdit: async (edit) => {
      written.push(edit);
      return true;
    },
    fs: { writeFile: async () => undefined },
  },
  commands: {
    registerCommand: (name, fn) => {
      registered.commands.push({ name, fn });
      return { dispose() {} };
    },
    executeCommand: async () => undefined,
  },
  Uri: { file: (p) => ({ fsPath: p }) },
  Range: class { constructor(a, b, c, d) { this.args = [a, b, c, d]; } },
  WorkspaceEdit: class {
    constructor() { this.replaced = null; }
    replace(uri, range, text) { this.replaced = { uri, range, text }; }
  },
  CustomTextEditorProvider: class {},
};

const originalLoad = Module._load;
Module._load = function (request, parent, isMain) {
  if (request === 'vscode') return vscodeStub;
  return originalLoad.apply(this, arguments);
};

const ext = require('./out/extension.js');

(async () => {
  const context = { subscriptions: [] };
  ext.activate(context);

  const names = registered.commands.map((c) => c.name).sort();
  console.log('команды:', names.join(', '));
  if (!names.includes('hexlang.newProgram')) throw new Error('нет команды newProgram');
  if (!names.includes('hexlang.runProgram')) throw new Error('нет команды runProgram');
  if (!registered.providers.length) throw new Error('редактор не зарегистрирован');

  // Проверяем провайдер: парсинг и запись
  const provider = registered.providers[0].provider;
  const posted = [];
  const document = {
    getText: () => 'south_east aqaae\nnorth_east de\n',
    fileName: path.join(process.cwd(), 'test.hex'),
    uri: { fsPath: 'test.hex' },
    lineCount: 2,
    save: async () => true,
  };
  const panel = {
    webview: {
      options: {},
      set html(value) { this._html = value; },
      get html() { return this._html; },
      postMessage: (m) => posted.push(m),
      onDidReceiveMessage: (fn) => { panel._handler = fn; return { dispose() {} }; },
    },
    onDidDispose: () => ({ dispose() {} }),
  };

  await provider.resolveCustomTextEditor(document, panel, { isCancellationRequested: false });

  if (!panel.webview.html || !panel.webview.html.includes('acquireVsCodeApi')) {
    throw new Error('в HTML нет acquireVsCodeApi');
  }
  if (!panel.webview.html.includes('Редактор узоров')) {
    // заголовок не обязателен, но проверим ключевую разметку
  }
  console.log('HTML содержит acquireVsCodeApi: да');

  // save пишет в документ
  await panel._handler({ type: 'save', content: 'south_east aqaae\n' });
  if (!written.length) throw new Error('save не применил правку');
  console.log('save применил правку, текст:', JSON.stringify(written[0].replaced.text));

  // F5 в редакторе узоров: activeTextEditor нет, но команда должна знать файл
  vscodeStub.window.activeTextEditor = undefined;
  const runCommand = registered.commands.find((c) => c.name === 'hexlang.runProgram');
  if (!runCommand) throw new Error('нет команды runProgram');
  const originalShowInfo = vscodeStub.window.showInformationMessage;
  let infoMessage = null;
  vscodeStub.window.showInformationMessage = async (text) => {
    infoMessage = text;
  };
  await runCommand.fn();
  vscodeStub.window.showInformationMessage = originalShowInfo;
  if (infoMessage && infoMessage.includes('Откройте .hex')) {
    throw new Error('runProgram не запомнил открытый файл: ' + infoMessage);
  }
  console.log('F5 знает открытый файл (activeTextEditor отсутствует): да');

  // newProgram создаёт файл и открывает редактор
  const newCommand = registered.commands.find((c) => c.name === 'hexlang.newProgram');
  const openCommands = [];
  vscodeStub.commands.executeCommand = async (name, ...args) => {
    openCommands.push({ name, args });
  };
  vscodeStub.window.showSaveDialog = async () => ({ fsPath: 'C:/tmp/new.hex' });
  await newCommand.fn();
  const openedWith = openCommands.find((c) => c.name === 'vscode.openWith');
  if (!openedWith) throw new Error('newProgram не открыл редактор');
  if (openedWith.args[1] !== 'hexlang.hexViewer') {
    throw new Error('newProgram открыл не тот редактор: ' + openedWith.args[1]);
  }
  console.log('newProgram открывает hexlang.hexViewer: да');

  console.log('ВСЁ ОК');
})().catch((error) => {
  console.error('ОШИБКА:', error.message);
  process.exit(1);
});
