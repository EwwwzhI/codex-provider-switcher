#requires -Version 5.1
param(
    [string]$Executable,
    [string]$ShortcutDirectory = [Environment]::GetFolderPath('DesktopDirectory')
)
$ErrorActionPreference = 'Stop'
if (-not $Executable) {
    $Executable = Join-Path $PSScriptRoot 'Codex Switch.exe'
    if (-not (Test-Path -LiteralPath $Executable -PathType Leaf)) {
        $Executable = Join-Path $PSScriptRoot 'dist\Codex Switch.exe'
    }
}
$resolvedExe = (Resolve-Path -LiteralPath $Executable).Path
$shortcutPath = Join-Path (Resolve-Path -LiteralPath $ShortcutDirectory).Path 'Codex Switch.lnk'
$wshell = New-Object -ComObject WScript.Shell
if (Test-Path -LiteralPath $shortcutPath) {
    $existing = $wshell.CreateShortcut($shortcutPath)
    if ($existing.TargetPath -and $existing.TargetPath -ne $resolvedExe) {
        throw "A shortcut with this name already points elsewhere: $shortcutPath"
    }
}
$shortcut = $wshell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $resolvedExe
$shortcut.WorkingDirectory = Split-Path -Parent $resolvedExe
$shortcut.IconLocation = "$resolvedExe,0"
$shortcut.Description = 'Codex Switch · 浏览会话并切换服务商'
$shortcut.Save()

# Notify Explorer after changing the icon source so it does not retain the
# cached icon associated with an older executable at the same path.
$shellRefresh = Join-Path $env:WINDIR 'System32\ie4uinit.exe'
if (Test-Path -LiteralPath $shellRefresh -PathType Leaf) {
    & $shellRefresh -show
}
Write-Host $shortcutPath
