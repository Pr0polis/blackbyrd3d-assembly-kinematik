# Kopiert die Plugin-Dateien in den Blackbyrd3D-Plugin-Ordner.
# Aufruf in PowerShell:  .\tools\install.ps1
$dst = Join-Path $env:USERPROFILE ".blackbyrd3d\plugins"
$src = Join-Path $PSScriptRoot "..\plugins"
if (-not (Test-Path $dst)) { New-Item -ItemType Directory -Path $dst | Out-Null }
Copy-Item -Path (Join-Path $src "*.py") -Destination $dst -Force
$femLibs = Join-Path $src "fem_libs"
if (Test-Path $femLibs) {
    $dstLibs = Join-Path $dst "fem_libs"
    if (-not (Test-Path $dstLibs)) { New-Item -ItemType Directory -Path $dstLibs | Out-Null }
    Copy-Item -Path (Join-Path $femLibs "*") -Destination $dstLibs -Recurse -Force
}
Write-Host "Kopiert nach $dst. Blackbyrd3D jetzt komplett neu starten."
