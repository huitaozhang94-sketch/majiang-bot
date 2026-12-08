$ErrorActionPreference = 'Stop'
$launcherRoot = $PSScriptRoot
$pythonCandidates = @(
    (Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\pythonw.exe'),
    (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\pythonw.exe'),
    'C:\Python312\pythonw.exe'
)
$pythonWindow = $pythonCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $pythonWindow) { throw 'pythonw.exe not found; install Python with numpy first' }
$launcher = Join-Path $launcherRoot 'launch_robot_v2.py'
if (-not (Test-Path -LiteralPath $launcher)) { throw 'Missing launcher' }
$desktopDirectory = [Environment]::GetFolderPath('DesktopDirectory')
$shortcutPath = Join-Path $desktopDirectory '麻将AI控制面板.lnk'
$backupDirectory = Join-Path $launcherRoot 'backups\desktop-and-entrypoints'
New-Item -ItemType Directory -Force -Path $backupDirectory | Out-Null
if (Test-Path -LiteralPath $shortcutPath) {
    $shortcutBackup = Join-Path $backupDirectory 'desktop-shortcut.lnk.bin'
    if (-not (Test-Path -LiteralPath $shortcutBackup)) {
        Copy-Item -LiteralPath $shortcutPath -Destination $shortcutBackup
    }
}
$shortcutShell = New-Object -ComObject WScript.Shell
$shortcut = $shortcutShell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $pythonWindow
$shortcut.Arguments = '"' + $launcher + '"'
$shortcut.WorkingDirectory = $launcherRoot
$shortcut.IconLocation = (Join-Path $launcherRoot 'mahjong.ico') + ',0'
$shortcut.Description = '打开或恢复麻将AI原生控制面板，自动启动本地服务'
$shortcut.WindowStyle = 1
$shortcut.Save()

$projectShortcutPath = Join-Path (Split-Path $launcherRoot -Parent) '麻将AI控制面板.lnk'
$projectShortcut = $shortcutShell.CreateShortcut($projectShortcutPath)
$projectShortcut.TargetPath = $pythonWindow
$projectShortcut.Arguments = '"' + $launcher + '"'
$projectShortcut.WorkingDirectory = $launcherRoot
$projectShortcut.IconLocation = (Join-Path $launcherRoot 'mahjong.ico') + ',0'
$projectShortcut.Description = $shortcut.Description
$projectShortcut.WindowStyle = 1
$projectShortcut.Save()

# Repair existing bot taskbar pins, including links carrying the old machine's
# absolute path. Preserve every changed link inside the project first.
$pinDirectory = Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar'
Get-ChildItem -LiteralPath $pinDirectory -Filter '*.lnk' -ErrorAction SilentlyContinue | ForEach-Object {
    $pin = $shortcutShell.CreateShortcut($_.FullName)
    if ($_.BaseName -match 'WeileMahjongBot|麻将AI控制面板' -or
        $pin.TargetPath -match 'WeileMahjongBot[^\\/]*\.exe$' -or
        $pin.Arguments -match 'launch_robot(_v2)?\.py') {
        $pinBackup = Join-Path $backupDirectory ('taskbar-' + $_.Name + '.bin')
        if (-not (Test-Path -LiteralPath $pinBackup)) {
            Copy-Item -LiteralPath $_.FullName -Destination $pinBackup
        }
        $pin.TargetPath = $pythonWindow
        $pin.Arguments = '"' + $launcher + '"'
        $pin.WorkingDirectory = $launcherRoot
        $pin.IconLocation = (Join-Path $launcherRoot 'mahjong.ico') + ',0'
        $pin.Description = '打开或恢复麻将AI原生控制面板，自动启动本地服务'
        $pin.Save()
    }
}

# Retired launcher aliases stay retired. Project, desktop and existing taskbar
# shortcuts all invoke the same v2 entry point.
[PSCustomObject]@{Shortcut=$shortcutPath; Target=$shortcut.TargetPath; Arguments=$shortcut.Arguments}
