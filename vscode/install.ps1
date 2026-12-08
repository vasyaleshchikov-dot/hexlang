# Устанавливает расширение Hexlang для VS Code одним запуском.
# Использование:
#   powershell -NoProfile -ExecutionPolicy Bypass -File hexlang\vscode\install.ps1
#   powershell ... -File install.ps1 -Vsix "путь\hexlang-0.2.0.vsix"

param(
    [string]$Vsix = ""
)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

function Find-Code {
    $cmd = Get-Command code -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $candidates = @(
        "$env:LOCALAPPDATA\Programs\Microsoft VS Code\bin\code.cmd",
        "$env:ProgramFiles\Microsoft VS Code\bin\code.cmd",
        "${env:ProgramFiles(x86)}\Microsoft VS Code\bin\code.cmd"
    )
    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) { return $candidate }
    }
    return $null
}

$code = Find-Code
if (-not $code) {
    Write-Host 'VS Code не найден.' -ForegroundColor Red
    Write-Host 'Установите его: https://code.visualstudio.com/download'
    exit 1
}

if (-not $Vsix) {
    $Vsix = Get-ChildItem -Path $here -Filter 'hexlang-*.vsix' |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1 -ExpandProperty FullName
}
if (-not $Vsix -or -not (Test-Path $Vsix)) {
    Write-Host "Не найден .vsix-файл в $here" -ForegroundColor Red
    Write-Host 'Соберите его: npm install; npm run compile; npx vsce package'
    exit 1
}

Write-Host "Устанавливаю $Vsix"
& $code --install-extension $Vsix --force
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Установка не удалась.' -ForegroundColor Red
    exit 1
}

Write-Host ''
Write-Host 'Готово. Откройте VS Code и выполните:' -ForegroundColor Green
Write-Host '  Ctrl+Shift+P -> "Hexlang: новая программа (рисовать)"'
