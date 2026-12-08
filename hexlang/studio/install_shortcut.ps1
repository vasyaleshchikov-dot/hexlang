# Создаёт ярлык «Hexlang Studio» на рабочем столе.
#
# Страница Studio — один самодостаточный HTML-файл, поэтому «приложение» —
# это браузер в режиме app: без сервера и без установки. Путь вычисляется от
# самого скрипта, так что репозиторий можно положить куда угодно.
#
# Запуск: powershell -NoProfile -ExecutionPolicy Bypass -File studio\install_shortcut.ps1

$ErrorActionPreference = 'Stop'

$studio = Split-Path -Parent $MyInvocation.MyCommand.Path
$index = Join-Path $studio 'index.html'
$icon = Join-Path $studio 'icon.ico'

if (-not (Test-Path $index)) {
    throw "Studio page not found: $index (соберите её: python studio\build.py)"
}

$candidates = @(
    (Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe'),
    (Join-Path $env:ProgramFiles 'Microsoft\Edge\Application\msedge.exe'),
    (Join-Path $env:ProgramFiles 'Google\Chrome\Application\chrome.exe'),
    (Join-Path ${env:ProgramFiles(x86)} 'Google\Chrome\Application\chrome.exe')
)
$browser = $candidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $browser) {
    throw 'Не найден Edge или Chrome — Studio открывается в них.'
}

$url = ([System.Uri]$index).AbsoluteUri
$shell = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath('Desktop')
$lnkPath = Join-Path $desktop 'Hexlang Studio.lnk'

$shortcut = $shell.CreateShortcut($lnkPath)
$shortcut.TargetPath = $browser
$shortcut.Arguments = "--app=`"$url`" --window-size=1600,980"
$shortcut.WorkingDirectory = $studio
$shortcut.IconLocation = $icon
$shortcut.Description = 'Hexlang Studio — рисование узоров и редактор кода'
$shortcut.Save()

Write-Host "Ярлык: $lnkPath"
