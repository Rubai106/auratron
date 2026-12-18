# Auratron - create Desktop (+ Start Menu) shortcuts so she feels like installed software.
# Run by install.bat, or manually:  powershell -ExecutionPolicy Bypass -File create_shortcut.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$launcher = Join-Path $root 'Auratron.bat'
$icon = Join-Path $root 'auratron.ico'

function New-AuratronShortcut($folder) {
    if (-not (Test-Path $folder)) { New-Item -ItemType Directory -Path $folder -Force | Out-Null }
    $path = Join-Path $folder 'Auratron.lnk'
    $shell = New-Object -ComObject WScript.Shell
    $sc = $shell.CreateShortcut($path)
    $sc.TargetPath = $launcher
    $sc.WorkingDirectory = $root
    $sc.Description = 'Auratron - double-clap Jarvis shell'
    $sc.WindowStyle = 7  # minimized; Auratron.bat exits instantly anyway
    if (Test-Path $icon) { $sc.IconLocation = "$icon,0" }
    $sc.Save()
    Write-Host "Shortcut created: $path"
}

New-AuratronShortcut ([Environment]::GetFolderPath('Desktop'))
$startMenu = Join-Path ([Environment]::GetFolderPath('StartMenu')) 'Programs'
New-AuratronShortcut $startMenu
Write-Host 'Done. Double-click the Auratron icon on your Desktop, then double-clap.'
