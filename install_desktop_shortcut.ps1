$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$launcher = Join-Path $projectRoot "launch_weather_app.bat"
$desktop = [Environment]::GetFolderPath("Desktop")
$shortcutPath = Join-Path $desktop "WeatherMind AI.lnk"

if (-not (Test-Path -LiteralPath $launcher)) {
    throw "WeatherMind launcher was not found: $launcher"
}
if (Test-Path -LiteralPath $shortcutPath) {
    throw "A desktop shortcut already exists at '$shortcutPath'; it was not changed."
}

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $launcher
$shortcut.WorkingDirectory = $projectRoot
$shortcut.Description = "Open the WeatherMind AI weather dashboard"
$shortcut.Save()

Write-Output "Created desktop shortcut: $shortcutPath"
