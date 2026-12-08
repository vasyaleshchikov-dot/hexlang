import * as vscode from 'vscode';
import * as fs from 'fs';
import * as path from 'path';
import { HexViewerProvider } from './hexViewer';

let output: vscode.OutputChannel | undefined;

function getOutput(): vscode.OutputChannel {
    if (!output) {
        output = vscode.window.createOutputChannel('Hexlang');
    }
    return output;
}

// Последний открытый .hex: нужен команде запуска, потому что в редакторе
// узоров activeTextEditor отсутствует.
let currentHexPath: string | undefined;

export function setCurrentHex(filePath: string): void {
    if (filePath.toLowerCase().endsWith('.hex')) {
        currentHexPath = filePath;
    }
}

export function getCurrentHex(): string | undefined {
    return currentHexPath;
}

export function findPython(): string {
    const configured = vscode.workspace
        .getConfiguration('hexlang')
        .get<string>('python');
    const candidates = [
        configured && configured.trim() ? configured.trim() : 'python',
        'python3',
        path.join(process.env.LOCALAPPDATA || '', 'Programs', 'Python', 'Python313', 'python.exe'),
        path.join(process.env.LOCALAPPDATA || '', 'Programs', 'Python', 'Python312', 'python.exe'),
    ];
    for (const candidate of candidates) {
        if (candidate.includes(path.sep) && !fs.existsSync(candidate)) {
            continue;
        }
        return candidate;
    }
    return 'python';
}

/** Проверить, что в папке действительно лежит наш пакет hexlang. */
function isHexlangRoot(candidate: string): boolean {
    try {
        return fs.existsSync(path.join(candidate, 'hexlang', '__init__.py'));
    } catch {
        return false;
    }
}

/**
 * Найти корень hexlang.
 *
 * Порядок: настройка → папки рабочего пространства → путь от файла вверх →
 * стандартные места на этой машине. Раньше искали только рядом с файлом,
 * поэтому .hex на рабочем столе не запускался: пакет лежит в другом месте.
 */
function findHexlangRoot(documentDir?: string): string | undefined {
    const configured = vscode.workspace
        .getConfiguration('hexlang')
        .get<string>('root');
    if (configured && configured.trim() && isHexlangRoot(configured.trim())) {
        return configured.trim();
    }

    const searchUpwards = (start: string, limit = 6): string | undefined => {
        let current = start;
        for (let depth = 0; depth < limit; depth++) {
            if (isHexlangRoot(current)) return current;
            const parent = path.dirname(current);
            if (parent === current) break;
            current = parent;
        }
        return undefined;
    };

    for (const folder of vscode.workspace.workspaceFolders || []) {
        const found = searchUpwards(folder.uri.fsPath);
        if (found) return found;
    }

    if (documentDir) {
        const found = searchUpwards(documentDir);
        if (found) return found;
    }

    // Типичные места, где может лежать клон проекта. Это спасает файлы,
    // открытые из папки вне workspace (например, с рабочего стола).
    const home = process.env.USERPROFILE || process.env.HOME || '';
    const candidates = [
        path.join(home, 'Desktop', 'claudeee'),
        path.join(home, 'Desktop'),
        path.join(home, 'Documents'),
        home,
        process.cwd(),
    ];
    for (const candidate of candidates) {
        const found = candidate ? searchUpwards(candidate, 3) : undefined;
        if (found) return found;
    }
    return undefined;
}

export function activate(context: vscode.ExtensionContext) {
    const provider = new HexViewerProvider(context);
    context.subscriptions.push(
        vscode.window.registerCustomEditorProvider(
            'hexlang.hexViewer',
            provider,
            {
                webviewOptions: {
                    retainContextWhenHidden: true,
                },
                supportsMultipleEditorsPerDocument: false,
            }
        )
    );

    // Открыть визуальный редактор для текущего .hex
    const openViewer = vscode.commands.registerCommand('hexlang.openViewer', async () => {
        const editor = vscode.window.activeTextEditor;
        if (editor && editor.document.fileName.toLowerCase().endsWith('.hex')) {
            setCurrentHex(editor.document.fileName);
            await vscode.commands.executeCommand(
                'vscode.openWith',
                editor.document.uri,
                'hexlang.hexViewer'
            );
            return;
        }
        // Нет активного текстового редактора (мы уже в редакторе узоров
        // или в пустом окне) — открываем последний известный файл.
        const known = getCurrentHex();
        if (known && fs.existsSync(known)) {
            await vscode.commands.executeCommand(
                'vscode.openWith',
                vscode.Uri.file(known),
                'hexlang.hexViewer'
            );
            return;
        }
        vscode.window.showInformationMessage(
            'Сначала откройте .hex-файл или создайте новый: «Hexlang: новая программа».'
        );
    });

    // Создать новый пустой .hex и сразу открыть его в редакторе узоров
    const newProgram = vscode.commands.registerCommand('hexlang.newProgram', async () => {
        const target = await vscode.window.showSaveDialog({
            filters: { 'Hexlang': ['hex'] },
            saveLabel: 'Создать программу',
        });
        if (!target) return;
        await vscode.workspace.fs.writeFile(target, Buffer.from('', 'utf8'));
        setCurrentHex(target.fsPath);
        await vscode.commands.executeCommand('vscode.openWith', target, 'hexlang.hexViewer');
    });

    // Запуск программы. В редакторе узоров нет activeTextEditor, поэтому
    // F5 просто молчал. Запоминаем последний .hex-документ (и из вебвью,
    // и из обычного редактора) и запускаем его.
    vscode.window.onDidChangeActiveTextEditor((editor) => {
        if (editor?.document.fileName.toLowerCase().endsWith('.hex')) {
            setCurrentHex(editor.document.fileName);
        }
    });

    const runProgram = vscode.commands.registerCommand(
        'hexlang.runProgram',
        async (filePathArg?: string) => {
            const target =
                (typeof filePathArg === 'string' ? filePathArg : undefined) ??
                getCurrentHex() ??
                vscode.window.activeTextEditor?.document.fileName;
            if (!target || !target.toLowerCase().endsWith('.hex')) {
                vscode.window.showInformationMessage(
                    'Откройте .hex-файл (или создайте через «Hexlang: новая программа»).'
                );
                return;
            }
            await runHexFile(target);
        }
    );

    context.subscriptions.push(openViewer, newProgram, runProgram);
}

export async function runHexFile(filePath: string): Promise<void> {
    const root = findHexlangRoot(path.dirname(filePath));
    const channel = getOutput();
    channel.appendLine('');
    channel.appendLine(`▶ ${path.basename(filePath)}`);

    if (!root) {
        channel.show(true);
        channel.appendLine(
            'Не найден корень hexlang (папка с пакетом "hexlang").\n' +
            'Укажите его в настройке hexlang.root или откройте папку проекта.'
        );
        vscode.window.showWarningMessage(
            'Не найден hexlang. Укажите hexlang.root в настройках.',
            'Открыть настройки'
        ).then((choice) => {
            if (choice) {
                vscode.commands.executeCommand('workbench.action.openSettings', 'hexlang.root');
            }
        });
        return;
    }

    // Программы могут читать ввод, а канал «Вывод» только для чтения —
    // в нём нельзя напечатать число. Поэтому запускаем в настоящем
    // терминале: там работает и вывод, и ввод (input()).
    const python = findPython();
    const terminal = vscode.window.createTerminal({
        name: 'Hexlang',
        cwd: root,
        env: {
            PYTHONUTF8: '1',
            PYTHONIOENCODING: 'utf-8',
            // Чтобы `-m hexlang` находился и без cwd: Python ищет пакет
            // в PYTHONPATH, а не только в текущей папке.
            PYTHONPATH: root,
        },
    });
    terminal.show(false);

    const quote = (value: string): string => `"${value.replace(/"/g, '\\"')}"`;
    // Кавычить надо только то, что содержит пробелы. PowerShell считает
    // "python" строковым литералом, а не командой, и падает с
    // «Непредвиденная лексема "-m"».
    const command = python.includes(' ')
        ? `${quote(python)} -m hexlang run ${quote(filePath)}`
        : `${python} -m hexlang run ${quote(filePath)}`;
    terminal.sendText(command, true);

    // Подсказываем, что делать дальше: программы с вводом ждут числа.
    channel.appendLine(`Терминал: ${command}`);
}

export function deactivate() {
    output?.dispose();
}
