# Kopiert die Plugin-Dateien in den Blackbyrd3D-Plugin-Ordner.
# Aufruf in PowerShell:  .\tools\install.ps1
$dst = Join-Path $env:USERPROFILE ".blackbyrd3d\plugins"
$src = Join-Path $PSScriptRoot "..\plugins"
if (-not (Test-Path $dst)) { New-Item -ItemType Directory -Path $dst | Out-Null }
Copy-Item -Path (Join-Path $src "*.py") -Destination $dst -Force
Write-Host "Kopiert nach $dst. Blackbyrd3D jetzt komplett neu starten."
