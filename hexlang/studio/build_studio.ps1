# Собирает Hexlang Studio: страницу + (на Windows) exe-лаунчер и ярлык.
#
# Запуск: powershell -NoProfile -ExecutionPolicy Bypass -File studio\build_studio.ps1
# На Linux/macOS достаточно собрать страницу: python studio\build.py
# и открыть studio\index.html в браузере.

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $here

Write-Host 'building studio page...'
Push-Location $root
try {
    python studio\build.py
} finally { Pop-Location }

# exe-лаунчер — только для Windows и только если есть csc.exe.
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path $csc)) {
    $csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe'
}
if (-not (Test-Path $csc)) {
    Write-Host 'csc.exe не найден — лаунчер пропущен, страница уже собрана.'
    Write-Host "Открыть: $here\index.html"
    exit 0
}

$out = Join-Path $here 'HexlangStudio.exe'
Write-Host "compiling launcher -> $out"
& $csc /nologo /target:winexe /out:$out `
    /reference:System.dll `
    /reference:System.Windows.Forms.dll `
    /reference:System.Core.dll `
    (Join-Path $here 'launcher.cs')
if ($LASTEXITCODE -ne 0) { throw 'компиляция launcher.cs не удалась' }

$desktop = [Environment]::GetFolderPath('Desktop')
$lnk = Join-Path $desktop 'Hexlang Studio.lnk'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($lnk)
$shortcut.TargetPath = $out
$shortcut.Arguments = '"' + $root + '"'
$shortcut.WorkingDirectory = [string]$root
$shortcut.Description = 'Hexlang Studio: узоры и код, запуск одним кликом'
$icon = Join-Path $here 'icon.ico'
if (Test-Path $icon) { $shortcut.IconLocation = "$icon,0" }
$shortcut.Save()

Write-Host ''
Write-Host "exe      : $out"
Write-Host "shortcut : $lnk"
